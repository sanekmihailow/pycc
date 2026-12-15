# pycc — python cut column

[Русский](README.ru.md) | **English**

A general-purpose tool for trimming unneeded columns and processing tabular data:
**cut** (keep or drop columns), **filter** (dynamic fields), **sort**, **uniq** (with counts),
**group** (join values), **convert** (csv ↔ tsv ↔ txt ↔ xlsx).
Input comes from a file or stdin, output goes to a file or stdout. The result can be split into several XLSX sheets.

Settings priority: **CLI > YAML > ENV (.env)**.

## Installation
```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
cp .env.example .env      # optional
.venv/bin/pycc --help
```
Without installing: `python -m pycc.cli ...`.

## Ways to run

### 1. One command
`--type` takes one stage or several comma-separated stages; they run in the given order.
```bash
pycc --type filter,cut,sort -i rules.csv -o out.xlsx \
     -f Enabled=true -c "Rule Name,Destination Ports" -s "Rule Name"
```

### Several inputs -> xlsx tabs
`-i` can be repeated. Each file goes through the given stages and becomes its own sheet, named after the file.
```bash
pycc -t cut -c "Destination Ports,Destination Zones,Rule Name,Source Zones" -i rules.csv \
  | pycc -t uniq | pycc -t sort -s "Rule Name" -o Зоны.csv
pycc -t cut,sort -c "Rule Name,Enabled,Source Networks,Destination Networks,Destination Ports" \
  -s "Rule Name" -i rules.csv -o "Маршруты (Правила).csv"
pycc -t convert -i Зоны.csv -i "Маршруты (Правила).csv" -o rules.xlsx --del   # csv files are removed
```

### 2. Pipes
Stages pass CSV to each other. Input can come from stdin, e.g. straight from an API:
```bash
curl -s https://api.example/rules.csv \
  | pycc -t filter -f Enabled=true \
  | pycc -t cut -c "Rule Name,Source Zones" \
  | pycc -t uniq -u "Source Zones" --count -o zones.csv
```

### 3. YAML pipeline
```bash
pycc run -c examples/firewall.yaml -i rules.csv
```
Typical case: the input csv is split into 2 csv files (zones and rules), and both are then written as tabs of one xlsx.
```yaml
input: rules.csv
output: rules.xlsx               # all sheets -> xlsx tabs
steps:                           # shared steps before splitting
  - filter: {fields: {Rule Name: null}}
sheets:
  Зоны:
    output: zones.csv            # optional: also save this sheet as its own csv
    steps:
      - cut: {mode: keep, columns: [Destination Ports, Destination Zones, Rule Name, Source Zones]}
      - uniq
      - sort: {by: [Rule Name]}
  Маршруты (Правила):
    output: routes.csv
    steps:
      - cut: {mode: keep, columns: [Rule Name, Enabled, Source Networks, Destination Networks, Destination Ports]}
```
Result: `zones.csv`, `routes.csv` and `rules.xlsx` with the tabs «Зоны» and «Маршруты (Правила)».
A sheet can also be written as a plain list of steps (`Зоны: [cut, uniq]`); then no separate csv is created for it.
If there is no top-level `output` but sheets have their own `output`, only the sheet csv files are written.
If the top-level `output` is csv, each sheet goes to its own file `<name>_<sheet>.csv`.

A step is either a bare name or `name: {params}`. The YAML can also be just a list of steps.
Unknown keys and parameters fail validation before anything runs. Progress goes to stderr as `[i/n] step`.
CLI flags passed to `run` override that parameter in every step that uses it.

| Step | Parameters |
|---|---|
| `cut` | `mode` (keep\|drop), `columns` |
| `filter` | `fields`, `match` (exact\|regex\|contains), `ignore_case` |
| `sort` | `by`, `desc`, `numeric` |
| `uniq` | `fields`, `count`, `count_column`, `min_count` |
| `group` | `by`, `join_sep`, `count`, `count_column` |
| `convert` | — (only the output format changes) |

Top-level keys: `input`, `output`, `input_format`, `output_format`, `has_header`, `sep`, `out_sep`,
`encoding`, `sheet`, `delete_source`, `delete_intermediate`, `debug`, `steps`, `sheets`.

## Examples (`examples/`)
| File | What it does |
|---|---|
| `firewall.yaml` | rules export -> `zones.csv` + `routes.csv` -> `rules.xlsx` with tabs «Зоны» and «Маршруты (Правила)» |
| `firewall.sh` | the same with CLI pipes; intermediate csv files are removed with `--del` |
| `api.yaml` | csv from an API (stdin, `,` separator) -> statistics: rules per zone, ports, rule networks |

```bash
pycc run -c examples/firewall.yaml -i rules.csv
./examples/firewall.sh rules.csv rules.xlsx
curl -s https://fw.example/api/rules.csv | pycc run -c examples/api.yaml -o stats.xlsx
```

## Columns
- With a header, columns are selected by name: `-c "Rule Name"`.
- By number (1-based) or range: `-c 1,3-5`. This also works with a header when no column has that name.
- `--no-header` — data without a header row; columns are numbered `1..N`.
- `-c` can be repeated; one value may list several columns separated by commas.

## Filters (dynamic fields)
| Expression | Meaning |
|---|---|
| `-f Field` | field is not empty |
| `-f '!Field'` | field is empty |
| `-f Field=v` | equals (or regex/contains, per `--match`) |
| `-f Field!=v` | not equal |
| `-f 'Field~re'` / `-f 'Field!~re'` | regex matches / does not match |

Positive conditions on the same field are combined with OR, all other conditions with AND.
In YAML/ENV conditions can be a mapping: `{Enabled: "true", Comment: null, Port: ["53","443"]}`.
Quote values like `"Yes"`/`"No"` in YAML, otherwise they are read as booleans.

## uniq / group
- `uniq -u F` — keeps the first row for each distinct key (the key is all columns by default).
- `uniq -u F --count [--min-count N]` — outputs the key and `count`; the most frequent values come first.
- `group -g F [--join-sep ", "] [--count]` — the other columns are joined from their unique non-empty values.

## Formats
`csv`, `tsv`, `txt` (plaintext), `xlsx`. The format is taken from the file extension;
stdin/stdout use csv. Set it explicitly with `--in-format` / `--to`.

Separators (CLI > YAML > ENV):
| ENV | CLI | Default | Purpose |
|---|---|---|---|
| `SEP` | `--sep` | csv: `;`, txt: whitespace | reading and writing csv and txt; `auto` sniffs it on csv input (`, ; tab \|`) |
| `OUT_SEP` | `--out-sep` | = `SEP` | writing only (e.g. read `,`, write `;`) |

`tsv` always uses tabs. Without `SEP`, plaintext is split on whitespace and written as space-aligned columns.
If a csv is read as a single column while the data clearly uses another separator, pycc prints a warning with the fix.
Read a specific XLSX sheet with `--sheet name|N`.
All values are read as strings, so `001` stays `001`.

## Deleting files
Files are deleted only after the final result has been written successfully. stdin and output files are never deleted.

| | source file | intermediate files |
|---|---|---|
| What is deleted | `input` / `-i` | sheet csv files (`sheets.*.output`) in `pycc run` |
| ENV | `DELETE_SOURCE=true` | `DELETE_INTERMEDIATE=true` |
| YAML | `delete_source: true` | `delete_intermediate: true` |
| CLI | `--del` | `--del-intermediate` (`pycc run` only) |

`delete_intermediate` works only when the top-level `output` is set; without it the sheet csv files are the result and are kept.

In a chain of separate commands, intermediate files are the inputs of the next command, so use `--del` for them:
```bash
pycc -t filter -f Enabled=true -i export.csv -o step1.csv
pycc -t cut -c "Rule Name,Enabled" --del -i step1.csv -o result.xlsx    # step1.csv is removed
```

## ENV
Settings are read from `.env` in the current directory by default. Use `--env PATH` to pick another file,
e.g. to keep separate settings for each kind of export:
```bash
pycc run -c ngfw.yaml --env envs/ngfw.env
pycc -t cut -i export.csv --env envs/ngfw.env
```
If the given file does not exist, pycc exits with an error. Shell environment variables take priority over values from the file.
All variables are listed in `.env.example`. Nested settings use `__`, lists and mappings are JSON:
`CUT__MODE=drop`, `CUT__COLUMNS=["Comment"]`, `FILTER__FIELDS={"Enabled":"true"}`, `UNIQ__COUNT=true`.

## Debugging
`--debug` (or `DEBUG=true` in ENV, or `debug: true` in YAML) prints to stderr:
what was read (format, separator, columns, table size); for each step, the final parameters
after merging CLI > YAML > ENV, rows and columns before and after, and the run time; what was written.
On error the full traceback is shown. stdout is untouched, so `--debug` can be used anywhere in a pipe.
```
$ pycc -t filter,cut -f Enabled=true -c "Rule Name,Enabled" -i rules.csv --debug
pycc[debug]: read rules.csv: format=csv header=True encoding=utf-8 -> 5 rows x 8 cols; columns=[...]
pycc[debug]: filter {'fields': ['Enabled=true'], 'match': 'exact', 'ignore_case': False}: 5 rows x 8 cols -> 4 rows x 8 cols (1.8 ms)
pycc[debug]: cut {'mode': 'keep', 'columns': ['Rule Name', 'Enabled']}: 4 rows x 8 cols -> 4 rows x 2 cols (0.8 ms)
pycc[debug]: write stdout: format=csv sep=';' header=True table='Sheet1' 4 rows x 2 cols
```

## Language
Messages, errors and `--help` are in English or Russian, chosen in this order (same as pyResolv):
1. the `--lang {en,ru}` flag;
2. the environment: `LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG`;
3. English.
```bash
pycc --lang ru --help
LANG=ru_RU.UTF-8 pycc -t cut -c nope -i rules.csv    # pycc: ошибка: колонка не найдена: 'nope' ...
```
`--debug` output stays in English. Translations live in `po/ru.po`, compiled into
`pycc/locale/ru/LC_MESSAGES/pycc.mo`:
```bash
make pot   # extract messages from the code into po/pycc.pot
make mo    # compile po/ru.po (pure Python, tools/msgfmt.py)
```

## Tests
```bash
.venv/bin/pytest -q
```
