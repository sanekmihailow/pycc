import pandas as pd
import pytest

from pycc.columns import ColumnError, resolve_columns, split_specs
from pycc.stages import cut, filter_rows, group, sort, uniq
from pycc.stages.filter import Condition, parse_expr


def test_resolve_by_name_number_range(rules_df):
    assert resolve_columns(rules_df, ["Enabled", "1", "3-4"]) == \
        ["Enabled", "Rule Name", "Source Zones", "Destination Zones"]
    with pytest.raises(ColumnError):
        resolve_columns(rules_df, ["nope"])
    with pytest.raises(ColumnError):
        resolve_columns(rules_df, ["99"])


def test_split_specs():
    assert split_specs(["a,b", " c "]) == ["a", "b", "c"]


def test_cut_keep_preserves_order(rules_df):
    out = cut(rules_df, ["Source Zones", "Rule Name"], "keep")
    assert list(out.columns) == ["Source Zones", "Rule Name"]


def test_cut_drop(rules_df):
    out = cut(rules_df, ["Comment", "2"], "drop")
    assert "Comment" not in out.columns and "Enabled" not in out.columns
    assert len(out.columns) == 6


def test_parse_expr():
    assert parse_expr("A=1") == Condition("A", "eq", "1")
    assert parse_expr("A!=1") == Condition("A", "eq", "1", negate=True)
    assert parse_expr("A~^x") == Condition("A", "re", "^x")
    assert parse_expr("A!~x") == Condition("A", "re", "x", negate=True)
    assert parse_expr("A") == Condition("A", "notempty")
    assert parse_expr("!A") == Condition("A", "empty")
    assert parse_expr("A=x", "contains") == Condition("A", "contains", "x")


def test_filter_dict_and_exprs(rules_df):
    assert len(filter_rows(rules_df, {"Enabled": "true"})) == 3
    assert len(filter_rows(rules_df, {"Enabled": True})) == 3
    assert len(filter_rows(rules_df, {"Comment": None})) == 2          # not empty
    assert len(filter_rows(rules_df, ["!Comment"])) == 2
    # same-field positives are OR-ed, different fields AND-ed
    out = filter_rows(rules_df, ["Destination Ports=443", "Destination Ports=53", "Enabled=true"])
    assert len(out) == 2
    assert len(filter_rows(rules_df, ["Rule Name~^allow", "Rule Name!=allow-dns"])) == 2
    assert len(filter_rows(rules_df, {"Rule Name": "ALLOW"}, match="contains",
                           ignore_case=True)) == 3
    assert len(filter_rows(rules_df, {"Destination Ports": ["443", "53"]})) == 3


def test_sort(rules_df):
    out = sort(rules_df, ["Destination Ports"], numeric=True)
    assert out["Destination Ports"].tolist() == ["53", "443", "443", ""]
    out = sort(rules_df, ["Rule Name"], desc=True)
    assert out["Rule Name"].iloc[0] == "deny-all"


def test_uniq_and_count(rules_df):
    assert len(uniq(rules_df, ["Rule Name"])) == 3
    assert len(uniq(rules_df)) == 4
    out = uniq(rules_df, ["Source Zones"], count=True)
    assert out.to_dict("records") == [{"Source Zones": "LAN", "count": 3},
                                      {"Source Zones": "WAN", "count": 1}]
    assert len(uniq(rules_df, ["Source Zones"], count=True, min_count=2)) == 1


def test_group_joins_values(rules_df):
    out = group(cut(rules_df, ["Rule Name", "Source Networks", "Comment"]), ["Rule Name"],
                count=True)
    row = out[out["Rule Name"] == "allow-web"].iloc[0]
    assert row["Source Networks"] == "10.0.0.0/24, 10.0.1.0/24"
    assert row["Comment"] == "x"
    assert row["count"] == 2
    assert list(out.columns) == ["Rule Name", "Source Networks", "Comment", "count"]


def test_headerless_by_number():
    df = pd.DataFrame([["a", "b", "c"]], columns=["1", "2", "3"])
    assert cut(df, ["3", "1"]).values.tolist() == [["c", "a"]]
