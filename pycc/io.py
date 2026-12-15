"""Reading and writing tables: csv, tsv, txt (plaintext), xlsx; files or stdin/stdout."""
from __future__ import annotations

import csv
import io
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import pandas as pd

from .log import debug, shape
from .i18n import _

FORMATS = ("csv", "tsv", "txt", "xlsx")
DEFAULT_SEP = ";"   # csv default when SEP is not set; plaintext default is whitespace
_EXT = {".csv": "csv", ".tsv": "tsv", ".tab": "tsv", ".xlsx": "xlsx", ".xlsm": "xlsx", ".txt": "txt"}
_BAD_SHEET = re.compile(r"[\[\]:*?/\\]")


@dataclass
class IOOptions:
    input_format: str | None = None
    output_format: str | None = None
    has_header: bool = True
    sep: str | None = None          # separator for csv/txt, input and output ("auto" = sniff csv)
    out_sep: str | None = None      # output separator (default: same as sep)
    encoding: str = "utf-8"
    sheet: str | None = None        # input xlsx sheet (name or 1-based number)


def is_stdio(path: str | None) -> bool:
    return path in (None, "", "-")


def detect_format(path: str | None, explicit: str | None, default: str = "csv") -> str:
    if explicit:
        fmt = explicit.lower()
        if fmt == "plaintext":
            fmt = "txt"
        if fmt not in FORMATS:
            raise ValueError(_("unknown format %(fmt)r; expected one of %(formats)s")
                             % {"fmt": explicit, "formats": FORMATS})
        return fmt
    if not is_stdio(path):
        suffix = Path(path).suffix.lower()
        if suffix in _EXT:
            return _EXT[suffix]
        return "txt" if suffix else default  # .log/.out/... -> plaintext
    return default


def _numbered(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [str(i) for i in range(1, len(df.columns) + 1)]
    return df


def read_table(path: str | None, opts: IOOptions) -> pd.DataFrame:
    fmt = detect_format(path, opts.input_format)
    df = _read_table(path, fmt, opts)
    debug(f"read {path or 'stdin'}: format={fmt} header={opts.has_header} "
          f"encoding={opts.encoding} -> {shape(df)}; columns={list(df.columns)}")
    return df


def _read_table(path: str | None, fmt: str, opts: IOOptions) -> pd.DataFrame:
    header = 0 if opts.has_header else None

    if fmt == "xlsx":
        src = io.BytesIO(sys.stdin.buffer.read()) if is_stdio(path) else path
        sheet: str | int = 0
        if opts.sheet:
            sheet = int(opts.sheet) - 1 if str(opts.sheet).isdigit() else opts.sheet
        df = pd.read_excel(src, sheet_name=sheet, dtype=str, header=header,
                           keep_default_na=False, engine="openpyxl")
        df = df.fillna("")
        if not opts.has_header:
            return _numbered(df)
        df.columns = [str(c) for c in df.columns]
        return df

    text = _read_text(path, opts.encoding)
    if fmt == "txt":
        debug(f"txt input sep={_explicit(opts.sep) or 'whitespace'!r}")
        return _parse_plain(text, _explicit(opts.sep), opts.has_header)

    sep = "\t" if fmt == "tsv" else (opts.sep or DEFAULT_SEP)
    if sep == "auto":
        sep = _sniff(text)
        debug(f"sep auto-detected: {sep!r}")
    debug(f"csv input sep={sep!r}")
    if not text.strip():
        return pd.DataFrame()
    df = pd.read_csv(io.StringIO(text), sep=sep, dtype=str, header=header,
                     keep_default_na=False, engine="python" if len(sep) > 1 else "c")
    if len(df.columns) == 1:
        _warn_wrong_sep(text, sep)
    if not opts.has_header:
        return _numbered(df)
    df.columns = [str(c) for c in df.columns]
    return df


def _warn_wrong_sep(text: str, sep: str) -> None:
    """One column read, but the first line clearly uses another separator: say how to fix."""
    first = text.split("\n", 1)[0]
    guess = _sniff(text)
    if guess != sep and first.count(guess) >= 1:
        shown = "\\t" if guess == "\t" else guess
        print(_("pycc: warning: read 1 column with sep=%(sep)r, but the data looks "
                "%(guess)r-separated. Set it: --sep '%(guess)s' | SEP=%(guess)s in .env | "
                "sep: \"%(guess)s\" in YAML (or --sep auto)") % {"sep": sep, "guess": shown},
              file=sys.stderr)


def _read_text(path: str | None, encoding: str) -> str:
    if is_stdio(path):
        return io.TextIOWrapper(sys.stdin.buffer, encoding=encoding, newline="").read()
    with open(path, encoding=encoding, newline="") as fh:
        return fh.read()


def _sniff(text: str) -> str:
    try:
        return csv.Sniffer().sniff(text[:64 * 1024], delimiters=",;\t|").delimiter
    except csv.Error:
        return ","


def _explicit(sep: str | None) -> str | None:
    """Separator given by the user, or None (then the format's own default applies)."""
    return sep if sep and sep != "auto" else None


def _parse_plain(text: str, sep: str | None, has_header: bool) -> pd.DataFrame:
    """Plaintext: split by `sep`, or by runs of whitespace when it is not set."""
    if sep:
        rows = [[c.strip() for c in line.split(sep)] for line in text.splitlines() if line.strip()]
    else:
        rows = [line.split() for line in text.splitlines() if line.strip()]
    if not rows:
        return pd.DataFrame()
    if has_header:
        head, body = rows[0], rows[1:]
        width = max([len(head)] + [len(r) for r in body])
        head = head + [str(i) for i in range(len(head) + 1, width + 1)]
        body = [_fit(r, width) for r in body]
        return pd.DataFrame(body, columns=head, dtype=str)
    width = max(len(r) for r in rows)
    return _numbered(pd.DataFrame([_fit(r, width) for r in rows], dtype=str))


def _fit(row: list[str], width: int) -> list[str]:
    if len(row) > width:  # glue overflow into the last column
        return row[: width - 1] + [" ".join(row[width - 1:])]
    return row + [""] * (width - len(row))


def sheet_name(name: str, used: set[str]) -> str:
    base = _BAD_SHEET.sub("_", str(name)).strip("'")[:31] or "Sheet"
    candidate, n = base, 1
    while candidate.lower() in used:
        n += 1
        suffix = f"_{n}"
        candidate = base[: 31 - len(suffix)] + suffix
    used.add(candidate.lower())
    return candidate


def write_table(data: pd.DataFrame | Mapping[str, pd.DataFrame], path: str | None,
                opts: IOOptions, header: bool | None = None) -> list[str]:
    """Write one table or several named tables. Returns list of written file paths.

    Several tables go to sheets of one xlsx; for text formats each table is written
    to `<stem>_<name><ext>` (or concatenated with blank lines on stdout).
    """
    fmt = detect_format(path, opts.output_format)
    header = opts.has_header if header is None else header
    tables = {"Sheet1": data} if isinstance(data, pd.DataFrame) else dict(data)
    if fmt in ("csv", "tsv"):
        sep_info = f" sep={'\t' if fmt == 'tsv' else (out_sep(opts) or DEFAULT_SEP)!r}"
    elif fmt == "txt":
        sep_info = f" sep={out_sep(opts) or 'aligned'!r}"
    else:
        sep_info = ""
    for name, df in tables.items():
        debug(f"write {path or 'stdout'}: format={fmt}{sep_info} header={header} "
              f"table={name!r} {shape(df)}")

    if fmt == "xlsx":
        buf = io.BytesIO() if is_stdio(path) else path
        used: set[str] = set()
        with pd.ExcelWriter(buf, engine="openpyxl") as xw:
            for name, df in tables.items():
                sn = sheet_name(name, used)
                df.to_excel(xw, sheet_name=sn, index=False, header=header)
                _autowidth(xw.sheets[sn], df, header)
        if is_stdio(path):
            sys.stdout.buffer.write(buf.getvalue())
            sys.stdout.buffer.flush()
            return []
        return [path]

    single = isinstance(data, pd.DataFrame) or len(tables) == 1
    written: list[str] = []
    if is_stdio(path):
        out = io.TextIOWrapper(sys.stdout.buffer, encoding=opts.encoding, newline="",
                               write_through=True)
        try:
            for i, df in enumerate(tables.values()):
                if i:
                    out.write("\n")
                out.write(_to_text(df, fmt, opts, header))
            out.flush()
        finally:
            out.detach()
        return written
    p = Path(path)
    for name, df in tables.items():
        target = p if single else p.with_name(f"{p.stem}_{_safe_file(name)}{p.suffix}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding=opts.encoding, newline="") as fh:
            fh.write(_to_text(df, fmt, opts, header))
        written.append(str(target))
    return written


def out_sep(opts: IOOptions) -> str | None:
    """Output separator: OUT_SEP, else SEP (unless 'auto'), else None (format default)."""
    return opts.out_sep or _explicit(opts.sep)


def _safe_file(name: str) -> str:
    return re.sub(r"[^\w.-]+", "_", str(name), flags=re.UNICODE).strip("_") or "sheet"


def _to_text(df: pd.DataFrame, fmt: str, opts: IOOptions, header: bool) -> str:
    if fmt in ("csv", "tsv"):
        sep = "\t" if fmt == "tsv" else (out_sep(opts) or DEFAULT_SEP)
        return df.to_csv(sep=sep, index=False, header=header, lineterminator="\n")
    # plaintext
    rows = df.astype(str).values.tolist()
    if header:
        rows = [[str(c) for c in df.columns]] + rows
    if not rows:
        return ""
    if sep := out_sep(opts):
        return "".join(sep.join(r) + "\n" for r in rows)
    if len(df.columns) == 1:
        return "".join(r[0] + "\n" for r in rows)
    widths = [max(len(r[i]) for r in rows) for i in range(len(df.columns))]
    return "".join(
        "  ".join(v.ljust(w) for v, w in zip(r, widths)).rstrip() + "\n" for r in rows
    )


def _autowidth(ws, df: pd.DataFrame, header: bool) -> None:
    from openpyxl.utils import get_column_letter

    for i, col in enumerate(df.columns, start=1):
        values = df[col].astype(str).tolist()[:1000]
        if header:
            values.append(str(col))
        longest = max((max((len(s) for s in v.split("\n")), default=0) for v in values), default=0)
        ws.column_dimensions[get_column_letter(i)].width = min(max(10, longest + 2), 80)
    if header and len(df.columns):
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
