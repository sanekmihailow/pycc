"""Command line interface.

    pycc --type cut,filter,sort [options] [-i IN] [-o OUT]     # one command / pipes
    pycc run -c pipeline.yaml [overrides] [-i IN] [-o OUT]     # YAML pipeline
"""
from __future__ import annotations

import argparse
import sys
import traceback
from pathlib import Path
from typing import Any

from . import __version__
from .cleanup import delete_inputs
from .columns import ColumnError, split_specs
from .config import load_settings
from .i18n import LANGS, _, setup
from .io import FORMATS, read_table, write_table
from .log import debug, enabled, set_debug
from .runner import Pipeline, PipelineError, io_options, load_pipeline, run_pipeline, apply_steps
from .stages import STAGES

TYPES = [t for t in STAGES]


def _add_io(p: argparse.ArgumentParser) -> None:
    p.add_argument("--env", metavar="PATH",
                   help=_("settings file to use instead of ./.env"))
    p.add_argument("--lang", choices=LANGS,
                   help=_("message language (default: from LANGUAGE/LC_ALL/LC_MESSAGES/LANG, "
                          "else English)"))
    g = p.add_argument_group(_("input/output"))
    g.add_argument("-i", "--input", action="append",
                   help=_("input file (default: stdin); repeat to process several files, "
                          "each becomes its own xlsx sheet named after the file"))
    g.add_argument("-o", "--output", help=_("output file (default: stdout)"))
    fmts = [*FORMATS, "plaintext"]
    g.add_argument("--in-format", dest="input_format", choices=fmts,
                   help=_("input format (default: by extension, stdin = csv)"))
    g.add_argument("--out-format", "--to", dest="output_format", choices=fmts,
                   help=_("output format (default: by extension, stdout = csv)"))
    g.add_argument("--header", dest="has_header", action=argparse.BooleanOptionalAction,
                   default=None, help=_("input has a header row (default: yes); "
                                         "--no-header selects columns by number"))
    g.add_argument("--sep", help=_("separator for csv and txt, input and output (unset: "
                                     "csv ';', txt whitespace; 'auto' sniffs , ; tab | in csv "
                                     "input)"))
    g.add_argument("--out-sep", help=_("output separator (default: same as --sep)"))
    g.add_argument("--encoding", help=_("text encoding (default utf-8)"))
    g.add_argument("--sheet", help=_("input xlsx sheet name or number"))
    g.add_argument("--debug", action="store_true", default=None,
                   help=_("verbose diagnostics to stderr (params, row counts, timings, "
                          "traceback)"))
    g.add_argument("--del", "--delete", dest="delete_source", action="store_true", default=None,
                   help=_("delete the input file after a successful write"))


def _add_stage_opts(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("cut")
    g.add_argument("--mode", choices=["keep", "drop"], help=_("keep or drop the listed columns"))
    g.add_argument("--columns", "--col", dest="columns", action="append", metavar="COL",
                   help=_("column name or number/range (repeatable, comma-separated)"))
    g = p.add_argument_group("filter")
    g.add_argument("-f", "--filter", dest="filters", action="append", metavar="EXPR",
                   help=_("'F' (not empty), '!F' (empty), 'F=v', 'F!=v', 'F~re', 'F!~re'"))
    g.add_argument("--match", choices=["exact", "regex", "contains"],
                   help=_("how '=' compares values (default exact)"))
    g.add_argument("--ignore-case", action="store_true", default=None,
                   help=_("ignore letter case"))
    g = p.add_argument_group("sort")
    g.add_argument("-s", "--sort-by", action="append", metavar="COL",
                   help=_("sort by these columns"))
    g.add_argument("--desc", action="store_true", default=None,
                   help=_("sort in descending order"))
    g.add_argument("--numeric", action="store_true", default=None, help=_("numeric sort"))
    g = p.add_argument_group("uniq")
    g.add_argument("-u", "--uniq-by", action="append", metavar="COL",
                   help=_("key columns for uniq (default: all)"))
    g.add_argument("--count", action="store_true", default=None,
                   help=_("uniq/group: add a row count column"))
    g.add_argument("--count-column", help=_("name of the count column (default 'count')"))
    g.add_argument("--min-count", type=int, help=_("uniq --count: drop rows with smaller count"))
    g = p.add_argument_group("group")
    g.add_argument("-g", "--group-by", action="append", metavar="COL",
                   help=_("group by these columns"))
    g.add_argument("--join-sep", help=_("separator for joined values (default ', ')"))


def stage_overrides(a: argparse.Namespace) -> dict[str, dict[str, Any]]:
    def specs(v):
        return split_specs(v) if v else None

    return {
        "cut": {"mode": a.mode, "columns": specs(a.columns)},
        "filter": {"fields": a.filters, "match": a.match, "ignore_case": a.ignore_case},
        "sort": {"by": specs(a.sort_by), "desc": a.desc, "numeric": a.numeric},
        "uniq": {"fields": specs(a.uniq_by), "count": a.count,
                 "count_column": a.count_column, "min_count": a.min_count},
        "group": {"by": specs(a.group_by), "join_sep": a.join_sep, "count": a.count,
                  "count_column": a.count_column},
    }


def io_overrides(a: argparse.Namespace) -> dict[str, Any]:
    keys = ("input", "output", "input_format", "output_format", "has_header", "sep",
            "out_sep", "encoding", "sheet", "delete_source", "delete_intermediate")
    return {k: getattr(a, k, None) for k in keys}


def build_main_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pycc",
        description=_("pycc (python cut column): cut, filter, sort, uniq, group, convert "
                      "tables. Priority: CLI > YAML > ENV(.env). YAML pipeline: "
                      "'pycc run -c FILE'."))
    p.add_argument("-t", "--type", required=True,
                   help=_("stage(s), comma-separated, run in order: %(types)s")
                   % {"types": ",".join(TYPES)})
    p.add_argument("-c", dest="columns_short", action="append", metavar="COL",
                   help=_("same as --columns"))
    p.add_argument("--version", action="version", version=f"pycc {__version__}",
                   help=_("show program's version number and exit"))
    _add_io(p)
    _add_stage_opts(p)
    return p


def build_run_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pycc run",
                                description=_("Run a YAML pipeline. CLI flags override "
                                              "YAML for every step that uses them."))
    p.add_argument("-c", "--config", required=True, help=_("pipeline YAML file"))
    p.add_argument("--del-intermediate", dest="delete_intermediate", action="store_true",
                   default=None, help=_("delete per-sheet files (sheets.*.output) after "
                                        "the main output is written"))
    _add_io(p)
    _add_stage_opts(p)
    return p


def _parse_types(value: str) -> list[str]:
    types = [t.strip() for t in value.split(",") if t.strip()]
    bad = [t for t in types if t not in STAGES]
    if not types or bad:
        raise PipelineError(_("unknown --type %(bad)s; available: %(types)s")
                            % {"bad": repr(bad or value), "types": ",".join(TYPES)})
    return types


def _table_name(path: str | None) -> str:
    return "stdin" if path in (None, "", "-") else Path(path).stem


def _unique(name: str, taken: dict) -> str:
    candidate, n = name, 1
    while candidate in taken:
        n += 1
        candidate = f"{name}_{n}"
    return candidate


def _pre_args(argv: list[str]) -> argparse.Namespace:
    """--env and --lang are needed before full parsing: settings are the lowest
    priority layer, and the language must be set before help texts are built."""
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--env")
    pre.add_argument("--lang")
    return pre.parse_known_args(argv)[0]


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    pre = _pre_args(argv)
    setup(pre.lang if pre.lang in LANGS else None)
    try:
        env_path = pre.env
        settings = load_settings(env_path)
        set_debug(settings.debug or "--debug" in argv)   # early: covers config loading
        debug(f"env file: {env_path or ('.env' if Path('.env').is_file() else 'none')}")
        if argv and argv[0] == "run":
            a = build_run_parser().parse_args(argv[1:])
            pipe = load_pipeline(a.config)
            set_debug(a.debug if a.debug is not None
                      else bool(pipe.options.get("debug", settings.debug)))
            debug(f"config {a.config}: steps={pipe.steps} sheets={list(pipe.sheets)}")
            run_pipeline(pipe, settings, io_overrides(a), stage_overrides(a))
            return 0

        a = build_main_parser().parse_args(argv)
        if a.columns_short:
            a.columns = (a.columns or []) + a.columns_short
        types = _parse_types(a.type)
        debug(f"stages={types} inputs={a.input or ['stdin']} output={a.output or 'stdout'}")
        cli_io = io_overrides(a)
        opts = io_options(cli_io, None, settings)
        steps = [(t, {}) for t in types]
        inputs = a.input or [None]
        if len(inputs) == 1:
            df = read_table(inputs[0], opts)
            result = apply_steps(df, steps, settings, stage_overrides(a), log=False)
        else:   # several inputs -> one table (sheet) per input
            result = {}
            for path in inputs:
                df = apply_steps(read_table(path, opts), steps, settings, stage_overrides(a),
                                 log=False)
                result[_unique(_table_name(path), result)] = df
        write_table(result, a.output, opts)
        delete = a.delete_source if a.delete_source is not None else settings.delete_source
        if delete:
            delete_inputs(inputs, [a.output])
        return 0
    except BrokenPipeError:
        try:
            sys.stdout = None  # type: ignore[assignment]
        finally:
            return 0
    except (PipelineError, ColumnError, ValueError, FileNotFoundError, OSError) as e:
        if enabled():
            traceback.print_exc()
        print(_("pycc: error: %(error)s") % {"error": e}, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
