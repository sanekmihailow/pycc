import pandas as pd

from pycc.io import IOOptions, detect_format, read_table, write_table


def test_detect_format():
    assert detect_format("a.csv", None) == "csv"
    assert detect_format("a.XLSX", None) == "xlsx"
    assert detect_format("a.log", None) == "txt"
    assert detect_format(None, None) == "csv"
    assert detect_format("a.csv", "plaintext") == "txt"


def test_csv_keeps_strings(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("id;zip;empty\n001;0123;\n")
    df = read_table(str(p), IOOptions())
    assert df.to_dict("records") == [{"id": "001", "zip": "0123", "empty": ""}]


def test_sniff_comma(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("a,b\n1,2\n")
    assert list(read_table(str(p), IOOptions(sep="auto")).columns) == ["a", "b"]


def test_plaintext_headerless(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("x  1  foo bar\ny 2\n")
    df = read_table(str(p), IOOptions(has_header=False))
    assert list(df.columns) == ["1", "2", "3", "4"]
    assert df.iloc[1].tolist() == ["y", "2", "", ""]


def test_plaintext_write_aligned(tmp_path):
    df = pd.DataFrame({"a": ["x", "yyy"], "b": ["1", "2"]})
    p = tmp_path / "o.txt"
    write_table(df, str(p), IOOptions())
    assert p.read_text() == "a    b\nx    1\nyyy  2\n"


def test_xlsx_multi_sheet_roundtrip(tmp_path):
    a = pd.DataFrame({"x": ["1"]})
    b = pd.DataFrame({"y": ["2"], "z": ["3"]})
    p = tmp_path / "o.xlsx"
    write_table({"Зоны": a, "Маршруты (Правила)": b}, str(p), IOOptions())
    sheets = pd.read_excel(p, sheet_name=None, dtype=str)
    assert list(sheets) == ["Зоны", "Маршруты (Правила)"]
    back = read_table(str(p), IOOptions(sheet="2"))
    assert back.to_dict("records") == [{"y": "2", "z": "3"}]


def test_multi_table_csv_split(tmp_path):
    p = tmp_path / "o.csv"
    written = write_table({"A b": pd.DataFrame({"x": ["1"]}),
                           "C": pd.DataFrame({"y": ["2"]})}, str(p), IOOptions())
    assert [w.rsplit("/", 1)[1] for w in written] == ["o_A_b.csv", "o_C.csv"]


def test_warns_on_wrong_sep(tmp_path, capsys):
    p = tmp_path / "a.csv"
    p.write_text("a,b,c\n1,2,3\n")
    df = read_table(str(p), IOOptions())
    assert len(df.columns) == 1
    err = capsys.readouterr().err
    assert "warning" in err and "--sep ','" in err


def test_no_warning_for_real_single_column(tmp_path, capsys):
    p = tmp_path / "a.csv"
    p.write_text("name\nx\ny\n")
    read_table(str(p), IOOptions())
    assert capsys.readouterr().err == ""
