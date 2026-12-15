from __future__ import annotations

import pandas as pd

from ..columns import resolve_columns
from ..i18n import _


def cut(df: pd.DataFrame, columns: list[str] | None = None, mode: str = "keep") -> pd.DataFrame:
    """keep: leave only `columns` (in the given order); drop: remove `columns`."""
    if not columns:
        return df
    cols = resolve_columns(df, columns)
    if mode == "keep":
        return df.loc[:, cols]
    if mode == "drop":
        return df.drop(columns=cols)
    raise ValueError(_("unknown cut mode %(mode)r; expected keep|drop") % {"mode": mode})
