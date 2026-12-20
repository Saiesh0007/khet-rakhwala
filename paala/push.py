"""The evening alert: a phone notification when frost is likely, without opening the app.

Uses standard Web Push. The signing key is made on this computer, so no account is needed.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import threading
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid
from pywebpush import WebPushException, webpush

from . import agent, profiles, weather

log = logging.getLogger("paala")
KEY = Path(os.environ.get("PAALA_VAPID", Path(__file__).parent.parent / "vapid.pem"))
# Early enough to irrigate before dark.
SEND_FROM, SEND_UNTIL = 16, 20
# The server posts to the address the browser supplies, so only real push services are accepted.
PUSH_HOSTS = ("fcm.googleapis.com", ".notify.windows.com", ".push.services.mozilla.com", ".push.apple.com")
_key_lock = threading.Lock()


def _vapid() -> Vapid:
    with _key_lock:
        if not KEY.exists():
            key = Vapid()
            key.generate_keys()
            key.save_key(str(KEY))
        return Vapid.from_file(str(KEY))


def public_key() -> str:
    raw = _vapid().public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def allowed(endpoint: str) -> bool:
    url = urlsplit(endpoint)
    host = url.hostname or ""
    return url.scheme == "https" and any(host == h or (h[0] == "." and host.endswith(h)) for h in PUSH_HOSTS)


def send(farmer_id: str, subscription: dict, title: str, body: str) -> bool:
    try:
        webpush(
            subscription,
            json.dumps({"title": title, "body": body}, ensure_ascii=False),
            vapid_private_key=_vapid(),
            vapid_claims={"sub": "mailto:khet-rakhwala@example.com"},
            ttl=4 * 3600,
            timeout=15,
        )
        return True
    except WebPushException as exc:
        log.warning("notification failed: %s", exc)
        if exc.response is not None and exc.response.status_code in (404, 410):
            profiles.update(farmer_id, push=None)  # the farmer turned it off in the browser
        return False


def alert_text(farmer_id: str, demo: bool = False) -> tuple[str, str, str]:
    """Level, title and body for tonight."""
    result = agent.tonight(farmer_id, demo)
    level = result["nights"][0]["level"]
    title = {"high": "आज रात पाले का खतरा", "low": "आज रात पाले का थोड़ा खतरा", "none": "आज रात पाला नहीं"}[level]
    if demo:
        title = "डेमो: " + title
    return level, title, f"{result['profile']['place']}, {result['profile']['crop_hindi']}: {result['action']}"


def evening_round(now) -> int:
    """Check every subscribed farmer once this evening. Quiet when there is no frost risk."""
    if not SEND_FROM <= now.hour < SEND_UNTIL:
        return 0
    sent, today = 0, now.date().isoformat()
    for farmer_id, profile in profiles.everyone().items():
        if not profile.get("confirmed") or not profile.get("push") or profile.get("last_round") == today:
            continue
        try:
            level, title, body = alert_text(farmer_id)
            if level != "none":
                if not send(farmer_id, profile["push"], title, body):
                    continue  # try again next minute
                sent += 1
            profiles.update(farmer_id, last_round=today)
        except Exception:  # one farmer's failure must not stop everyone else's alert
            log.exception("evening check failed for one farmer, will retry")
    return sent


def watch(stop: threading.Event) -> None:
    while not stop.wait(60):
        evening_round(weather.now_ist())
