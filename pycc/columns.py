"""Column spec resolution: by header name, or by 1-based number / range."""
from __future__ import annotations

import re
from typing import Iterable

import pandas as pd

from .i18n import _

_RANGE = re.compile(r"^\s*(\d+)\s*-\s*(\d+)\s*$")


class ColumnError(ValueError):
    pass


def resolve_columns(df: pd.DataFrame, specs: Iterable[str]) -> list[str]:
    """Map specs to actual column labels, preserving spec order, without duplicates.

    A spec is first matched as an exact column name; otherwise, if it is a number
    ("3") or range ("2-4"), it selects columns by 1-based position.
    """
    cols = [str(c) for c in df.columns]
    result: list[str] = []
    for raw in specs:
        spec = str(raw)
        if spec in cols:
            picked = [spec]
        elif spec.strip().isdigit():
            picked = [_by_pos(cols, int(spec))]
        elif m := _RANGE.match(spec):
            a, b = int(m.group(1)), int(m.group(2))
            step = 1 if a <= b else -1
            picked = [_by_pos(cols, i) for i in range(a, b + step, step)]
        else:
            raise ColumnError(_("column not found: %(spec)r; available: %(cols)s")
                             % {"spec": spec, "cols": cols})
        for c in picked:
            if c not in result:
                result.append(c)
    return result


def _by_pos(cols: list[str], pos: int) -> str:
    if not 1 <= pos <= len(cols):
        raise ColumnError(_("column number %(pos)s out of range 1..%(n)s")
                          % {"pos": pos, "n": len(cols)})
    return cols[pos - 1]


def split_specs(values: Iterable[str] | None) -> list[str]:
    """CLI helper: each value may hold several comma-separated specs."""
    out: list[str] = []
    for v in values or []:
        out.extend(p.strip() for p in str(v).split(",") if p.strip())
    return out
