import io
import re
import sys
from pathlib import Path

import pytest

from pycc.cli import main

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from extract import all_msgids  # noqa: E402
from msgfmt import make_mo, parse_po  # noqa: E402

PLACEHOLDER = re.compile(r"%(?:\(\w+\))?[sdr]")


def run_cli(args, monkeypatch):
    out, err = io.BytesIO(), io.StringIO()

    class _Std:
        def __init__(self, buf):
            self.buffer = buf

    monkeypatch.setattr(sys, "stdin", _Std(io.BytesIO(b"")))
    monkeypatch.setattr(sys, "stdout", _Std(out))
    monkeypatch.setattr(sys, "stderr", err)
    try:
        code = main(args)
    except SystemExit as e:          # argparse errors / --help
        code = e.code
    return code, out.getvalue().decode(), err.getvalue()


def catalog():
    return {k.decode(): v.decode()
            for k, v in parse_po((ROOT / "po" / "ru.po").read_text(encoding="utf-8")).items()}


def test_ru_po_translates_every_message():
    ru = catalog()
    missing = [m for m, _ in all_msgids() if not ru.get(m)]
    assert not missing


def test_placeholders_match():
    for msgid, msgstr in catalog().items():
        if msgid:
            assert sorted(PLACEHOLDER.findall(msgid)) == sorted(PLACEHOLDER.findall(msgstr)), msgid


def test_compiled_mo_is_up_to_date():
    mo = ROOT / "pycc" / "locale" / "ru" / "LC_MESSAGES" / "pycc.mo"
    expected = make_mo(parse_po((ROOT / "po" / "ru.po").read_text(encoding="utf-8")))
    assert mo.read_bytes() == expected, "run: make mo"


def test_lang_flag_ru(rules_csv, monkeypatch):
    code, _, err = run_cli(["--lang", "ru", "-t", "cut", "-c", "nope", "-i", str(rules_csv)],
                           monkeypatch)
    assert code == 2 and "pycc: ошибка: колонка не найдена: 'nope'" in err


def test_lang_from_environment_and_flag_wins(rules_csv, monkeypatch):
    monkeypatch.setenv("LANG", "ru_RU.UTF-8")
    _, _, err = run_cli(["-t", "cut", "-c", "nope", "-i", str(rules_csv)], monkeypatch)
    assert "колонка не найдена" in err                             # LANG
    _, _, err = run_cli(["--lang", "en", "-t", "cut", "-c", "nope", "-i", str(rules_csv)],
                        monkeypatch)
    assert "pycc: error: column not found" in err                  # --lang > LANG


def test_default_is_english(rules_csv, monkeypatch):
    _, _, err = run_cli(["-t", "cut", "-c", "nope", "-i", str(rules_csv)], monkeypatch)
    assert "pycc: error: column not found" in err


def test_argparse_messages_translated(monkeypatch):
    code, _, err = run_cli(["--lang", "ru", "-i", "x.csv"], monkeypatch)
    assert code == 2
    assert err.startswith("использование: pycc")
    assert "обязательные аргументы не указаны: -t/--type" in err


def test_help_translated(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["pycc"])
    with pytest.raises(SystemExit):
        main(["--lang", "ru", "--help"])
    text = capsys.readouterr().out
    assert "параметры:" in text and "ввод/вывод:" in text and "--lang {en,ru}" in text


def test_run_messages_translated(rules_csv, monkeypatch):
    code, _, err = run_cli(["run", "--lang", "ru", "-c", str(rules_csv)], monkeypatch)
    assert code == 2 and "это не YAML-pipeline" in err
