"""Extract gettext msgids (`_("...")` calls) from the pycc sources into po/pycc.pot.

Pure Python (ast), no Babel needed:
    python tools/extract.py            # writes po/pycc.pot
Also used by the tests to check that po/ru.po translates every msgid.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# argparse's own messages shown to users; translated through pycc's catalog
# (pycc.i18n routes argparse's `_` to it).
ARGPARSE_MSGIDS = [
    "usage: ",
    "options",
    "positional arguments",
    "show this help message and exit",
    "%(prog)s: error: %(message)s\n",
    "the following arguments are required: %s",
    "unrecognized arguments: %s",
    "invalid choice: %(value)r (choose from %(choices)s)",
    "argument %(argument_name)s: %(message)s",
    "expected one argument",
    "invalid %(type)s value: %(value)r",
    "ambiguous option: %(option)s could match %(matches)s",
    " (default: %(default)s)",
]


def extract(paths: list[Path]) -> list[tuple[str, str]]:
    """Return (msgid, 'file:line') in order of first appearance."""
    seen: dict[str, str] = {}
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "_" and node.args
                    and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)):
                ref = f"{path.relative_to(ROOT)}:{node.lineno}"
                seen.setdefault(node.args[0].value, ref)
    return sorted(seen.items(), key=lambda kv: kv[1])


def all_msgids() -> list[tuple[str, str]]:
    files = sorted((ROOT / "pycc").rglob("*.py"))
    found = extract(files)
    known = {m for m, _ in found}
    return found + [(m, "argparse") for m in ARGPARSE_MSGIDS if m not in known]


def _quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def write_pot(out: Path) -> None:
    lines = ['msgid ""', 'msgstr ""',
             '"Content-Type: text/plain; charset=UTF-8\\n"',
             '"Content-Transfer-Encoding: 8bit\\n"', ""]
    for msgid, ref in all_msgids():
        lines += [f"#: {ref}", f"msgid {_quote(msgid)}", 'msgstr ""', ""]
    out.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "po" / "pycc.pot"
    write_pot(target)
    print(f"{target}: {len(all_msgids())} messages")
