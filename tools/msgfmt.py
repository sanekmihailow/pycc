"""Compile a gettext .po file into a binary .mo catalog (pure Python, no gettext tools).

    python tools/msgfmt.py po/ru.po pycc/locale/ru/LC_MESSAGES/pycc.mo

Supports what pycc's catalogs use: comments, msgid/msgstr, multi-line strings,
msgctxt, plural forms (msgid_plural/msgstr[N]). Untranslated (empty) entries
are skipped, as GNU msgfmt does.
"""
from __future__ import annotations

import ast
import struct
import sys
from pathlib import Path


def _unquote(line: str) -> str:
    return ast.literal_eval(line)


def parse_po(text: str) -> dict[bytes, bytes]:
    """Return {msgid: msgstr} as the .mo format stores them (encoded utf-8)."""
    catalog: dict[bytes, bytes] = {}
    entry: dict[str, list[str]] = {}
    key: str | None = None

    def flush() -> None:
        if "msgid" not in entry:
            return
        ctx = "".join(entry.get("msgctxt", []))
        msgid = "".join(entry["msgid"])
        if "msgid_plural" in entry:
            msgid += "\0" + "".join(entry["msgid_plural"])
            forms = sorted(k for k in entry if k.startswith("msgstr["))
            msgstr = "\0".join("".join(entry[k]) for k in forms)
        else:
            msgstr = "".join(entry.get("msgstr", []))
        if msgstr.replace("\0", "") or msgid == "":
            full_id = f"{ctx}\x04{msgid}" if ctx else msgid
            catalog[full_id.encode("utf-8")] = msgstr.encode("utf-8")

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            if not line and entry:
                flush()
                entry, key = {}, None
            continue
        if line.startswith('"'):
            if key is None:
                raise ValueError(f"string without keyword: {raw!r}")
            entry[key].append(_unquote(line))
            continue
        keyword, _, rest = line.partition(" ")
        if keyword in ("msgctxt", "msgid") and key and key.startswith("msgstr"):
            flush()
            entry = {}
        key = keyword
        entry[key] = [_unquote(rest.strip())]
    flush()
    return catalog


def make_mo(catalog: dict[bytes, bytes]) -> bytes:
    keys = sorted(catalog)
    ids = strs = b""
    offsets = []
    for k in keys:
        offsets.append((len(ids), len(k), len(strs), len(catalog[k])))
        ids += k + b"\0"
        strs += catalog[k] + b"\0"
    n = len(keys)
    keystart = 7 * 4 + 16 * n          # header + two tables
    valuestart = keystart + len(ids)
    koffsets: list[int] = []
    voffsets: list[int] = []
    for o1, l1, o2, l2 in offsets:
        koffsets += [l1, o1 + keystart]
        voffsets += [l2, o2 + valuestart]
    header = struct.pack("Iiiiiii", 0x950412DE, 0, n, 7 * 4, 7 * 4 + n * 8, 0, 0)
    return (header + struct.pack(f"{2 * n}i", *koffsets)
            + struct.pack(f"{2 * n}i", *voffsets) + ids + strs)


def compile_po(src: Path, dst: Path) -> int:
    catalog = parse_po(src.read_text(encoding="utf-8"))
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(make_mo(catalog))
    return len(catalog) - (1 if b"" in catalog else 0)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python tools/msgfmt.py INPUT.po OUTPUT.mo")
    count = compile_po(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"{sys.argv[2]}: {count} messages")
