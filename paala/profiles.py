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


def save(farmer_id: str, profile: dict) -> dict:
    with _lock:
        everyone = _read()
        everyone[farmer_id] = profile
        # Write beside the file and swap, so a crash cannot leave half a file.
        temporary = PATH.with_suffix(".tmp")
        temporary.write_text(json.dumps(everyone, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(PATH)
    return profile
