"""Pure stages: DataFrame -> DataFrame. No I/O here."""
from __future__ import annotations

from .cut import cut
from .filter import filter_rows
from .group import group
from .sort import sort
from .uniq import uniq

# step name -> (function, allowed params)
STAGES = {
    "cut": (cut, {"mode", "columns"}),
    "filter": (filter_rows, {"fields", "match", "ignore_case"}),
    "sort": (sort, {"by", "desc", "numeric"}),
    "uniq": (uniq, {"fields", "count", "count_column", "min_count"}),
    "group": (group, {"by", "join_sep", "count", "count_column"}),
    "convert": (lambda df: df, set()),
}

__all__ = ["STAGES", "cut", "filter_rows", "group", "sort", "uniq"]
