from __future__ import annotations

import pandas as pd

from ..columns import resolve_columns


def uniq(df: pd.DataFrame, fields: list[str] | None = None, count: bool = False,
         count_column: str = "count", min_count: int = 1) -> pd.DataFrame:
    """Distinct rows by `fields` (all columns when empty).

    Without `count`: keeps the first full row of each distinct key.
    With `count`: returns key columns + count column, most frequent first;
    rows with count < min_count are dropped.
    """
    cols = resolve_columns(df, fields) if fields else list(df.columns)
    if not count:
        return df.drop_duplicates(subset=cols, keep="first").reset_index(drop=True)
    if df.empty:
        return pd.DataFrame(columns=cols + [count_column])
    out = df.groupby(cols, sort=False, dropna=False).size().reset_index(name=count_column)
    out = out[out[count_column] >= min_count]
    return out.sort_values(count_column, ascending=False, kind="stable").reset_index(drop=True)
