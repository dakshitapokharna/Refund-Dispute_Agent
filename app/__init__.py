"""Refund dispute agent. Loads .env (if present) without overriding real env vars."""

import os
from pathlib import Path

_env = Path(__file__).resolve().parent.parent / ".env"
if _env.exists():
    for _line in _env.read_text(encoding="utf-8-sig").splitlines():
        _key, sep, _value = _line.partition("=")
        if sep and not _line.lstrip().startswith("#"):
            os.environ.setdefault(_key.strip(), _value.strip().strip('"').strip("'"))
