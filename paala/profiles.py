"""Farmer profiles in one local JSON file."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

PATH = Path(os.environ.get("PAALA_PROFILES", Path(__file__).parent.parent / "profiles.json"))
_lock = threading.Lock()


def _read() -> dict:
    return json.loads(PATH.read_text(encoding="utf-8")) if PATH.exists() else {}


def load(farmer_id: str) -> dict | None:
    with _lock:
        return _read().get(farmer_id)


def everyone() -> dict:
    with _lock:
        return _read()


def _write(profiles: dict) -> None:
    # Write beside the file and swap, so a crash cannot leave half a file.
    temporary = PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(PATH)


def save(farmer_id: str, profile: dict) -> dict:
    """Replace the field details. The evening alert setting survives a change of crop."""
    with _lock:
        profiles = _read()
        kept = {k: v for k, v in profiles.get(farmer_id, {}).items() if k in ("push", "last_round")}
        profiles[farmer_id] = {**kept, **profile}
        _write(profiles)
    return profile


def update(farmer_id: str, **changes) -> None:
    with _lock:
        profiles = _read()
        if farmer_id in profiles:
            profiles[farmer_id].update(changes)
            _write(profiles)
