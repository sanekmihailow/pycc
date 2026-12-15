"""Row filtering by dynamic fields.

Fields come either as a mapping {field: value | [values] | None} or as a list of
expressions:
    "F"        field is not empty       "!F"       field is empty
    "F=v"      equals (or per `match`)   "F!=v"     not equals
    "F~re"     regex search              "F!~re"    regex does not match
Positive conditions on the same field are OR-ed, everything else is AND-ed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

import pandas as pd

from ..columns import resolve_columns

_EXPR = re.compile(r"^(?P<field>.+?)(?P<op>!=|!~|=|~)(?P<value>.*)$", re.S)


@dataclass(frozen=True)
class Condition:
    field: str
    op: str            # eq | re | contains | notempty | empty
    value: str = ""
    negate: bool = False


def parse_expr(expr: str, match: str = "exact") -> Condition:
    m = _EXPR.match(expr)
    if not m:
        name = expr.strip()
        if name.startswith("!") and len(name) > 1:
            return Condition(name[1:].strip(), "empty")
        return Condition(name, "notempty")
    field, op, value = m.group("field").strip(), m.group("op"), m.group("value")
    if op in ("~", "!~"):
        return Condition(field, "re", value, negate=op == "!~")
    return Condition(field, _match_op(match), value, negate=op == "!=")


def _match_op(match: str) -> str:
    return {"exact": "eq", "regex": "re", "contains": "contains"}[match]


def build_conditions(fields: Mapping[str, Any] | Iterable[str] | None,
                     match: str = "exact") -> list[Condition]:
    if not fields:
        return []
    if isinstance(fields, Mapping):
        out: list[Condition] = []
        for field, value in fields.items():
            if value is None or value == "":
                out.append(Condition(str(field), "notempty"))
            elif isinstance(value, (list, tuple)):
                out.extend(Condition(str(field), _match_op(match), _s(v)) for v in value)
            else:
                out.append(Condition(str(field), _match_op(match), _s(value)))
        return out
    return [parse_expr(str(e), match) for e in fields]


def _s(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def _mask(series: pd.Series, c: Condition, ignore_case: bool) -> pd.Series:
    s = series.astype(str)
    if c.op == "notempty":
        return s.str.strip() != ""
    if c.op == "empty":
        return s.str.strip() == ""
    if c.op == "eq":
        m = s.str.casefold() == c.value.casefold() if ignore_case else s == c.value
    elif c.op == "contains":
        m = s.str.contains(c.value, case=not ignore_case, regex=False)
    else:  # re
        m = s.str.contains(c.value, case=not ignore_case, regex=True)
    return ~m if c.negate else m


def filter_rows(df: pd.DataFrame, fields=None, match: str = "exact",
                ignore_case: bool = False) -> pd.DataFrame:
    conds = build_conditions(fields, match)
    if not conds or df.empty and not len(df.columns):
        return df
    names = [resolve_columns(df, [c.field])[0] for c in conds]  # 1:1, duplicates allowed
    total = pd.Series(True, index=df.index)
    positive: dict[str, pd.Series] = {}
    for c, col in zip(conds, names):
        m = _mask(df[col], c, ignore_case)
        if c.op in ("eq", "re", "contains") and not c.negate:
            positive[col] = positive[col] | m if col in positive else m
        else:
            total &= m
    for m in positive.values():
        total &= m
    return df.loc[total].reset_index(drop=True)
