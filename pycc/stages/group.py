from __future__ import annotations

import pandas as pd

from ..columns import resolve_columns
from ..i18n import _


def _join(values: pd.Series, sep: str) -> str:
    seen: dict[str, None] = {}
    for v in values.astype(str):
        if v.strip():
            seen.setdefault(v, None)
    return sep.join(seen)


def group(df: pd.DataFrame, by: list[str] | None = None, join_sep: str = ", ",
          count: bool = False, count_column: str = "count") -> pd.DataFrame:
    """Group rows by `by`; other columns become unique non-empty values joined by `join_sep`."""
    if not by:
        raise ValueError(_("group: 'by' is required"))
    keys = resolve_columns(df, by)
    rest = [c for c in df.columns if c not in keys]
    if df.empty:
        return pd.DataFrame(columns=keys + rest + ([count_column] if count else []))
    g = df.groupby(keys, sort=False, dropna=False)
    out = g[rest].agg(lambda s: _join(s, join_sep)).reset_index() if rest \
        else g.size().reset_index()[keys]
    if count:
        out[count_column] = g.size().values
    return out[[*df.columns.intersection(keys + rest, sort=False)] +
               ([count_column] if count else [])].reset_index(drop=True)
