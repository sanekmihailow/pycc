from __future__ import annotations

import pandas as pd

from ..columns import resolve_columns


def sort(df: pd.DataFrame, by: list[str] | None = None, desc: bool = False,
         numeric: bool = False) -> pd.DataFrame:
    """Stable sort by columns; `numeric` compares numbers (non-numbers go last)."""
    if not by or df.empty:
        return df
    cols = resolve_columns(df, by)
    key = (lambda s: pd.to_numeric(s, errors="coerce")) if numeric else None
    return df.sort_values(cols, ascending=not desc, kind="stable", key=key,
                          na_position="last").reset_index(drop=True)
