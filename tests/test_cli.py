import io
import sys

import pandas as pd
import pytest

from pycc.cli import main
from pycc.runner import PipelineError, parse_pipeline


def run_cli(args, stdin: bytes = b"", monkeypatch=None):
    out = io.BytesIO()

    class _Std:
        def __init__(self, buf):
            self.buffer = buf

    monkeypatch.setattr(sys, "stdin", _Std(io.BytesIO(stdin)))
    monkeypatch.setattr(sys, "stdout", _Std(out))
    code = main(args)
    return code, out.getvalue().decode()


def test_single_command_file(rules_csv, tmp_path, monkeypatch):
    out = tmp_path / "out.csv"
    code, _ = run_cli(["--type", "filter,cut,sort", "-i", str(rules_csv), "-o", str(out),
                       "-f", "Enabled=true", "-c", "Rule Name,Destination Ports",
                       "-s", "Rule Name"], monkeypatch=monkeypatch)
    assert code == 0
    assert out.read_text() == ("Rule Name;Destination Ports\nallow-web;443\n"
                               "allow-web;443\ndeny-all;\n")


def test_stdin_stdout_uniq_count(rules_csv, monkeypatch):
    code, text = run_cli(["-t", "uniq", "-u", "Source Zones", "--count"],
                         stdin=rules_csv.read_bytes(), monkeypatch=monkeypatch)
    assert code == 0
    assert text == "Source Zones;count\nLAN;3\nWAN;1\n"


def test_headerless_txt(tmp_path, monkeypatch):
    code, text = run_cli(["-t", "cut", "--no-header", "--in-format", "txt", "-c", "3,1",
                          "--to", "txt"], stdin=b"a b c\nd e f\n", monkeypatch=monkeypatch)
    assert code == 0 and text == "c  a\nf  d\n"


def test_env_cli_priority(rules_csv, monkeypatch):
    monkeypatch.setenv("CUT__COLUMNS", '["Enabled"]')
    _, text = run_cli(["-t", "cut", "-i", str(rules_csv)], monkeypatch=monkeypatch)
    assert text.splitlines()[0] == "Enabled"
    _, text = run_cli(["-t", "cut", "-i", str(rules_csv), "-c", "Comment"],
                      monkeypatch=monkeypatch)
    assert text.splitlines()[0] == "Comment"


def test_dotenv_file(rules_csv, tmp_path, monkeypatch):
    (tmp_path / ".env").write_text('CUT__MODE=drop\nCUT__COLUMNS=["Comment","2-7"]\n')
    _, text = run_cli(["-t", "cut", "-i", str(rules_csv)], monkeypatch=monkeypatch)
    assert text.splitlines()[0] == "Rule Name"


def test_delete_source(rules_csv, tmp_path, monkeypatch):
    out = tmp_path / "o.csv"
    code, _ = run_cli(["-t", "convert", "-i", str(rules_csv), "-o", str(out), "--del"],
                      monkeypatch=monkeypatch)
    assert code == 0 and out.exists() and not rules_csv.exists()


def test_delete_never_removes_output(rules_csv, monkeypatch):
    code, _ = run_cli(["-t", "convert", "-i", str(rules_csv), "-o", str(rules_csv), "--del"],
                      monkeypatch=monkeypatch)
    assert code == 0 and rules_csv.exists()


def test_no_delete_on_error(rules_csv, monkeypatch):
    code, _ = run_cli(["-t", "cut", "-c", "missing", "-i", str(rules_csv), "--del"],
                      monkeypatch=monkeypatch)
    assert code == 2 and rules_csv.exists()


def test_yaml_sheets(rules_csv, tmp_path, monkeypatch):
    import shutil
    from pathlib import Path

    cfg = Path(__file__).parent.parent / "examples" / "firewall.yaml"
    shutil.copy(cfg, tmp_path / "firewall.yaml")
    code, _ = run_cli(["run", "-c", "firewall.yaml"], monkeypatch=monkeypatch)
    assert code == 0
    sheets = pd.read_excel(tmp_path / "rules.xlsx", sheet_name=None, dtype=str)
    assert list(sheets) == ["Зоны", "Маршруты (Правила)"]
    assert list(sheets["Зоны"].columns) == ["Destination Ports", "Destination Zones",
                                           "Rule Name", "Source Zones"]
    assert len(sheets["Зоны"]) == 3          # duplicate allow-web row collapsed
    assert list(sheets["Маршруты (Правила)"].columns) == [
        "Rule Name", "Enabled", "Source Networks", "Destination Networks", "Destination Ports"]
    assert len(sheets["Маршруты (Правила)"]) == 4
    zones = pd.read_csv(tmp_path / "zones.csv", sep=";", dtype=str, keep_default_na=False)
    assert zones.equals(sheets["Зоны"].fillna(""))
    assert (tmp_path / "routes.csv").exists()


def test_priority_cli_over_yaml_over_env(rules_csv, tmp_path, monkeypatch):
    monkeypatch.setenv("CUT__COLUMNS", '["Enabled"]')
    (tmp_path / "p.yaml").write_text("input: rules.csv\nsteps:\n  - cut: {columns: [Comment]}\n")
    _, text = run_cli(["run", "-c", "p.yaml"], monkeypatch=monkeypatch)
    assert text.splitlines()[0] == "Comment"                       # YAML > ENV
    _, text = run_cli(["run", "-c", "p.yaml", "--columns", "Rule Name"], monkeypatch=monkeypatch)
    assert text.splitlines()[0] == "Rule Name"                     # CLI > YAML
    (tmp_path / "e.yaml").write_text("input: rules.csv\nsteps: [cut]\n")
    _, text = run_cli(["run", "-c", "e.yaml"], monkeypatch=monkeypatch)
    assert text.splitlines()[0] == "Enabled"                       # ENV as fallback


def test_yaml_validation():
    with pytest.raises(PipelineError):
        parse_pipeline({"steps": [{"cut": {"colums": ["a"]}}]})
    with pytest.raises(PipelineError):
        parse_pipeline({"steps": ["nope"]})
    with pytest.raises(PipelineError):
        parse_pipeline({"stepz": []})
    assert parse_pipeline(["uniq", {"sort": {"by": ["a"]}}]).steps == \
        [("uniq", {}), ("sort", {"by": ["a"]})]


def test_sep_default_env_cli(monkeypatch):
    data = b"a;b\n1;2\n"
    _, text = run_cli(["-t", "convert"], stdin=data, monkeypatch=monkeypatch)
    assert text == "a;b\n1;2\n"                                   # default ';'
    monkeypatch.setenv("SEP", ",")
    _, text = run_cli(["-t", "convert"], stdin=b"a,b\n1,2\n", monkeypatch=monkeypatch)
    assert text == "a,b\n1,2\n"                                   # ENV
    _, text = run_cli(["-t", "convert", "--out-sep", "|"], stdin=b"a,b\n1,2\n",
                      monkeypatch=monkeypatch)
    assert text == "a|b\n1|2\n"                                   # OUT_SEP
    _, text = run_cli(["-t", "convert", "--sep", "\t"], stdin=b"a\tb\n1\t2\n",
                      monkeypatch=monkeypatch)
    assert text == "a\tb\n1\t2\n"                                 # CLI > ENV


def test_sep_auto_writes_default(monkeypatch):
    _, text = run_cli(["-t", "convert", "--sep", "auto"], stdin=b"a,b\n1,2\n",
                      monkeypatch=monkeypatch)
    assert text == "a;b\n1;2\n"


def test_txt_default_whitespace_and_sep(monkeypatch):
    _, text = run_cli(["-t", "cut", "--in-format", "txt", "-c", "b"], stdin=b"a b\n1 2\n",
                      monkeypatch=monkeypatch)
    assert text == "b\n2\n"                                     # default csv out: ';'
    _, text = run_cli(["-t", "convert", "--in-format", "txt", "--sep", ":", "--to", "txt"],
                      stdin=b"a:b c\n1:2\n", monkeypatch=monkeypatch)
    assert text == "a:b c\n1:2\n"                                # SEP applies to txt too
    monkeypatch.setenv("SEP", "|")
    _, text = run_cli(["-t", "convert", "--in-format", "txt", "--to", "txt", "--out-sep", ";"],
                      stdin=b"a|b\n1|2\n", monkeypatch=monkeypatch)
    assert text == "a;b\n1;2\n"                                  # ENV SEP + OUT_SEP


def test_several_inputs_become_xlsx_tabs(tmp_path, monkeypatch):
    (tmp_path / "Зоны.csv").write_text("Zone;Port\nDMZ;443\n")
    (tmp_path / "Правила.csv").write_text("Rule;On\nr1;true\nr2;false\n")
    code, _ = run_cli(["-t", "convert", "-i", "Зоны.csv", "-i", "Правила.csv",
                       "-o", "out.xlsx", "--del"], monkeypatch=monkeypatch)
    assert code == 0
    sheets = pd.read_excel(tmp_path / "out.xlsx", sheet_name=None, dtype=str)
    assert list(sheets) == ["Зоны", "Правила"]
    assert sheets["Правила"]["Rule"].tolist() == ["r1", "r2"]
    assert not (tmp_path / "Зоны.csv").exists() and not (tmp_path / "Правила.csv").exists()


def test_several_inputs_apply_stages_to_each(tmp_path, monkeypatch):
    (tmp_path / "a.csv").write_text("x;y\n1;2\n")
    (tmp_path / "b.csv").write_text("x;z\n3;4\n")
    code, _ = run_cli(["-t", "cut", "-c", "x", "-i", "a.csv", "-i", "b.csv", "-o", "o.xlsx"],
                      monkeypatch=monkeypatch)
    assert code == 0
    sheets = pd.read_excel(tmp_path / "o.xlsx", sheet_name=None, dtype=str)
    assert {n: list(d.columns) for n, d in sheets.items()} == {"a": ["x"], "b": ["x"]}


def test_sheet_outputs_without_main_output(rules_csv, tmp_path, monkeypatch):
    (tmp_path / "p.yaml").write_text(
        "input: rules.csv\nsheets:\n  A: {output: a.csv, steps: [{cut: {columns: [Enabled]}}]}\n")
    code, text = run_cli(["run", "-c", "p.yaml"], monkeypatch=monkeypatch)
    assert code == 0 and text == ""
    assert (tmp_path / "a.csv").read_text().splitlines()[0] == "Enabled"


def test_sheet_spec_validation():
    with pytest.raises(PipelineError):
        parse_pipeline({"sheets": {"A": {"outptu": "a.csv", "steps": []}}})


def test_examples_are_valid():
    from pathlib import Path

    from pycc.runner import load_pipeline

    files = sorted((Path(__file__).parent.parent / "examples").glob("*.yaml"))
    assert files
    for f in files:
        load_pipeline(str(f))


def test_debug_goes_to_stderr_only(rules_csv, monkeypatch, capsys):
    _, plain = run_cli(["-t", "cut", "-c", "Enabled", "-i", str(rules_csv)],
                       monkeypatch=monkeypatch)
    capsys.readouterr()
    _, text = run_cli(["-t", "filter,cut", "-f", "Enabled=true", "-c", "Enabled",
                       "-i", str(rules_csv), "--debug"], monkeypatch=monkeypatch)
    err = capsys.readouterr().err
    assert text == "Enabled\ntrue\ntrue\ntrue\n"                   # stdout untouched
    assert "pycc[debug]: read" in err and "sep=';'" in err
    assert "filter {" in err and "4 rows x 8 cols -> 3 rows x 8 cols" in err
    assert "pycc[debug]: write stdout" in err


def test_debug_traceback_and_env(rules_csv, monkeypatch, capsys):
    run_cli(["-t", "cut", "-c", "nope", "-i", str(rules_csv)], monkeypatch=monkeypatch)
    assert "Traceback" not in capsys.readouterr().err
    monkeypatch.setenv("DEBUG", "true")
    run_cli(["-t", "cut", "-c", "nope", "-i", str(rules_csv)], monkeypatch=monkeypatch)
    err = capsys.readouterr().err
    assert "Traceback" in err and "pycc: error: column not found" in err


def test_debug_in_yaml(rules_csv, tmp_path, monkeypatch, capsys):
    (tmp_path / "p.yaml").write_text("input: rules.csv\ndebug: true\nsteps: [uniq]\n")
    run_cli(["run", "-c", "p.yaml"], monkeypatch=monkeypatch)
    assert "pycc[debug]: uniq" in capsys.readouterr().err


def test_run_with_data_file_as_config_gives_hint(rules_csv, monkeypatch, capsys):
    code, _ = run_cli(["run", "-c", str(rules_csv)], monkeypatch=monkeypatch)
    err = capsys.readouterr().err
    assert code == 2 and "not a YAML pipeline" in err and "-i" in err


SHEETS_YAML = ("input: rules.csv\noutput: out.xlsx\n"
               "sheets:\n  A: {output: a.csv, steps: [{cut: {columns: [Enabled]}}]}\n"
               "  B: {output: b.csv, steps: [{cut: {columns: [Comment]}}]}\n")


def test_delete_intermediate_yaml_keeps_source(rules_csv, tmp_path, monkeypatch):
    (tmp_path / "p.yaml").write_text(SHEETS_YAML + "delete_intermediate: true\n")
    code, _ = run_cli(["run", "-c", "p.yaml"], monkeypatch=monkeypatch)
    assert code == 0 and (tmp_path / "out.xlsx").exists() and rules_csv.exists()
    assert not (tmp_path / "a.csv").exists() and not (tmp_path / "b.csv").exists()


def test_delete_intermediate_cli_env_and_both(rules_csv, tmp_path, monkeypatch):
    (tmp_path / "p.yaml").write_text(SHEETS_YAML)
    run_cli(["run", "-c", "p.yaml"], monkeypatch=monkeypatch)
    assert (tmp_path / "a.csv").exists()                             # default: keep
    run_cli(["run", "-c", "p.yaml", "--del-intermediate"], monkeypatch=monkeypatch)
    assert not (tmp_path / "a.csv").exists() and rules_csv.exists()   # CLI
    monkeypatch.setenv("DELETE_INTERMEDIATE", "true")
    run_cli(["run", "-c", "p.yaml", "--del"], monkeypatch=monkeypatch)
    assert not (tmp_path / "a.csv").exists() and not rules_csv.exists()   # ENV + source
    assert (tmp_path / "out.xlsx").exists()


def test_delete_intermediate_without_output_keeps_files(rules_csv, tmp_path, monkeypatch,
                                                        capsys):
    (tmp_path / "p.yaml").write_text(SHEETS_YAML.replace("output: out.xlsx\n", "")
                                     + "delete_intermediate: true\n")
    code, _ = run_cli(["run", "-c", "p.yaml"], monkeypatch=monkeypatch)
    assert code == 0 and (tmp_path / "a.csv").exists()
    assert "delete_intermediate ignored" in capsys.readouterr().err


def test_env_file_option(rules_csv, tmp_path, monkeypatch, capsys):
    (tmp_path / ".env").write_text('CUT__COLUMNS=["Comment"]\n')
    (tmp_path / "ngfw.env").write_text('CUT__COLUMNS=["Enabled"]\n')
    _, text = run_cli(["-t", "cut", "-i", str(rules_csv)], monkeypatch=monkeypatch)
    assert text.splitlines()[0] == "Comment"                             # default ./.env
    _, text = run_cli(["-t", "cut", "-i", str(rules_csv), "--env", "ngfw.env"],
                      monkeypatch=monkeypatch)
    assert text.splitlines()[0] == "Enabled"                             # --env PATH
    _, text = run_cli(["-t", "cut", "-i", str(rules_csv), "--env=ngfw.env", "-c", "Comment"],
                      monkeypatch=monkeypatch)
    assert text.splitlines()[0] == "Comment"                             # CLI > env file


def test_env_file_in_run_and_missing(rules_csv, tmp_path, monkeypatch, capsys):
    (tmp_path / "e.env").write_text("SEP=,\n")
    rules_csv.write_text(rules_csv.read_text().replace(";", ","))
    (tmp_path / "p.yaml").write_text("input: rules.csv\nsteps: [{cut: {columns: [Enabled]}}]\n")
    code, text = run_cli(["run", "-c", "p.yaml", "--env", "e.env"], monkeypatch=monkeypatch)
    assert code == 0 and text.splitlines()[:2] == ["Enabled", "true"]
    code, _ = run_cli(["-t", "convert", "-i", str(rules_csv), "--env", "nope.env"],
                      monkeypatch=monkeypatch)
    assert code == 2 and "env file not found: nope.env" in capsys.readouterr().err
