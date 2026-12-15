"""Pipeline engine: steps (+ optional sheets) with priority CLI > YAML > ENV."""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field, replace
from typing import Any, Mapping

import pandas as pd
import yaml

from .cleanup import delete_inputs
from .config import Settings
from .io import IOOptions, read_table, write_table
from .i18n import _
from .log import debug, shape
from .stages import STAGES

Step = tuple[str, dict[str, Any]]

IO_KEYS = ("input_format", "output_format", "has_header", "sep", "out_sep",
           "encoding", "sheet")
TOP_KEYS = {"input", "output", "delete_source", "delete_intermediate", "debug", "steps", "sheets", *IO_KEYS}


class PipelineError(ValueError):
    pass


@dataclass
class Pipeline:
    steps: list[Step] = field(default_factory=list)
    sheets: dict[str, list[Step]] = field(default_factory=dict)
    sheet_outputs: dict[str, str] = field(default_factory=dict)  # sheet -> its own file
    options: dict[str, Any] = field(default_factory=dict)   # input/output/io/delete_*/debug


def env_defaults(settings: Settings, name: str) -> dict[str, Any]:
    section = getattr(settings, name, None)
    return section.model_dump() if section is not None and name in STAGES else {}


def effective_params(name: str, settings: Settings, yaml_params: Mapping[str, Any] | None,
                     cli: Mapping[str, Mapping[str, Any]] | None) -> dict[str, Any]:
    """ENV defaults <- YAML step params <- CLI overrides (non-None values)."""
    params = env_defaults(settings, name)
    params.update(yaml_params or {})
    params.update({k: v for k, v in (cli or {}).get(name, {}).items() if v is not None})
    allowed = STAGES[name][1]
    return {k: v for k, v in params.items() if k in allowed}


def parse_step(raw: Any) -> Step:
    if isinstance(raw, str):
        name, params = raw.strip(), {}
    elif isinstance(raw, Mapping) and len(raw) == 1:
        name, params = next(iter(raw.items()))
        params = params or {}
        if not isinstance(params, Mapping):
            raise PipelineError(_("step %(name)r: parameters must be a mapping") % {"name": name})
    else:
        raise PipelineError(_("invalid step: %(raw)r (expected 'name' or {name: {...}})")
                            % {"raw": raw})
    if name not in STAGES:
        raise PipelineError(_("unknown step %(name)r; available: %(steps)s")
                            % {"name": name, "steps": sorted(STAGES)})
    unknown = set(params) - STAGES[name][1]
    if unknown:
        raise PipelineError(_("step %(name)r: unknown parameters %(unknown)s; allowed: "
                              "%(allowed)s") % {"name": name, "unknown": sorted(unknown),
                                                "allowed": sorted(STAGES[name][1])})
    return name, dict(params)


def parse_pipeline(data: Any) -> Pipeline:
    if data is None:
        data = {}
    if isinstance(data, list):
        data = {"steps": data}
    if not isinstance(data, Mapping):
        raise PipelineError(_("pipeline must be a mapping or a list of steps"))
    unknown = set(data) - TOP_KEYS
    if unknown:
        raise PipelineError(_("unknown pipeline keys %(unknown)s; allowed: %(allowed)s")
                            % {"unknown": sorted(unknown), "allowed": sorted(TOP_KEYS)})
    steps = [parse_step(s) for s in data.get("steps") or []]
    sheets: dict[str, list[Step]] = {}
    sheet_outputs: dict[str, str] = {}
    raw_sheets = data.get("sheets") or {}
    if isinstance(raw_sheets, list):
        items = []
        for item in raw_sheets:
            if not isinstance(item, Mapping) or "name" not in item:
                raise PipelineError(_("sheets list items need 'name' and 'steps'"))
            items.append((item["name"], {k: v for k, v in item.items() if k != "name"}))
    elif isinstance(raw_sheets, Mapping):
        items = list(raw_sheets.items())
    else:
        raise PipelineError(_("'sheets' must be a mapping or a list"))
    for name, spec in items:
        name = str(name)
        if isinstance(spec, Mapping):           # {output: file.csv, steps: [...]}
            unknown = set(spec) - {"steps", "output"}
            if unknown:
                raise PipelineError(_("sheet %(name)r: unknown keys %(unknown)s; allowed: "
                                      "['output', 'steps']")
                                    % {"name": name, "unknown": sorted(unknown)})
            if spec.get("output"):
                sheet_outputs[name] = str(spec["output"])
            spec = spec.get("steps")
        sheets[name] = [parse_step(s) for s in spec or []]
    options = {k: v for k, v in data.items() if k not in ("steps", "sheets")}
    return Pipeline(steps, sheets, sheet_outputs, options)


def load_pipeline(path: str) -> Pipeline:
    with open(path, encoding="utf-8") as fh:
        try:
            data = yaml.safe_load(fh)
        except yaml.YAMLError as e:
            raise PipelineError(_("%(path)s: not a valid YAML pipeline: %(error)s. "
                                  "Data files go to -i, the YAML config to -c")
                                % {"path": path, "error": e}) from None
    if data is not None and not isinstance(data, (list, Mapping)):
        raise PipelineError(_("%(path)s: not a YAML pipeline (got %(type)s, expected a "
                              "mapping or a list of steps). Looks like a data file? Pass "
                              "data with -i: pycc run -c pipeline.yaml -i %(path)s")
                            % {"path": path, "type": type(data).__name__})
    return parse_pipeline(data)


def apply_steps(df: pd.DataFrame, steps: list[Step], settings: Settings,
                cli: Mapping[str, Mapping[str, Any]] | None = None,
                label: str = "", log: bool = True) -> pd.DataFrame:
    n = len(steps)
    for i, (name, yaml_params) in enumerate(steps, start=1):
        if log:
            print(f"[{i}/{n}] {label}{name}", file=sys.stderr)
        func = STAGES[name][0]
        params = effective_params(name, settings, yaml_params, cli)
        before, t0 = shape(df), time.perf_counter()
        df = func(df, **params)
        debug(f"{label}{name} {params}: {before} -> {shape(df)} "
              f"({(time.perf_counter() - t0) * 1000:.1f} ms)")
    return df


def resolve_option(key: str, cli: Mapping[str, Any], pipe: Pipeline | None,
                   settings: Settings) -> Any:
    if cli.get(key) is not None:
        return cli[key]
    if pipe is not None and pipe.options.get(key) is not None:
        return pipe.options[key]
    return getattr(settings, key, None)


def io_options(cli: Mapping[str, Any], pipe: Pipeline | None, settings: Settings) -> IOOptions:
    return IOOptions(**{k: resolve_option(k, cli, pipe, settings) for k in IO_KEYS})


def run_pipeline(pipe: Pipeline, settings: Settings, cli_io: Mapping[str, Any] | None = None,
                 cli_stages: Mapping[str, Mapping[str, Any]] | None = None,
                 log: bool = True) -> pd.DataFrame | dict[str, pd.DataFrame]:
    cli_io = dict(cli_io or {})
    opts = io_options(cli_io, pipe, settings)
    src = cli_io.get("input") or pipe.options.get("input")
    dst = cli_io.get("output") or pipe.options.get("output")
    delete = bool(resolve_option("delete_source", cli_io, pipe, settings))
    delete_tmp = bool(resolve_option("delete_intermediate", cli_io, pipe, settings))
    if isinstance(src, (list, tuple)):
        if len(src) > 1:
            raise PipelineError(_("run takes one input; several -i are for 'pycc -t ...'"))
        src = src[0] if src else None

    debug(f"pipeline: input={src or 'stdin'} output={dst or 'stdout'} {opts}")
    df = read_table(src, opts)
    df = apply_steps(df, pipe.steps, settings, cli_stages, log=log)
    result: pd.DataFrame | dict[str, pd.DataFrame]
    if pipe.sheets:
        result = {name: apply_steps(df.copy(), steps, settings, cli_stages,
                                    label=f"{name}: ", log=log)
                  for name, steps in pipe.sheets.items()}
        sheet_opts = replace(opts, output_format=None)   # format by the file extension
        for name, path in pipe.sheet_outputs.items():
            write_table(result[name], path, sheet_opts)
            if log:
                print(f"pycc: {name} -> {path}", file=sys.stderr)
    else:
        result = df
    if dst or not pipe.sheet_outputs:   # sheets saved to own files: stdout only if asked
        write_table(result, dst, opts)
    if delete:
        delete_inputs([src], [dst, *pipe.sheet_outputs.values()])
    if delete_tmp and pipe.sheet_outputs:
        if dst:
            delete_inputs(pipe.sheet_outputs.values(), [dst, src])
        else:
            print(_("pycc: warning: delete_intermediate ignored: no 'output', the sheet "
                    "files are the result"), file=sys.stderr)
    return result
