"""--debug output to stderr (stdout stays clean for pipes)."""
from __future__ import annotations

import sys

_enabled = False


def set_debug(on: bool) -> None:
    global _enabled
    _enabled = bool(on)


def enabled() -> bool:
    return _enabled


def debug(msg: str) -> None:
    if _enabled:
        print(f"pycc[debug]: {msg}", file=sys.stderr)


def shape(df) -> str:
    return f"{len(df)} rows x {len(df.columns)} cols"
