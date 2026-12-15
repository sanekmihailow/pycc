# pycc — python cut column

**Русский** | [English](README.md)

Универсальный инструмент для обрезки лишних колонок и обработки табличных данных:
**cut** (оставить или удалить колонки), **filter** (динамические поля), **sort**, **uniq** (с подсчётом),
**group** (склейка значений), **convert** (csv ↔ tsv ↔ txt ↔ xlsx).
Вход — файл или stdin, выход — файл или stdout. Результат можно разложить на несколько листов XLSX.

Приоритет настроек: **CLI > YAML > ENV (.env)**.

## Установка
```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
cp .env.example .env      # необязательно
.venv/bin/pycc --help
```
Без установки: `python -m pycc.cli ...`.

## Режимы запуска

### 1. Одной командой
`--type` принимает одну стадию или несколько через запятую; стадии выполняются в указанном порядке.
```bash
pycc --type filter,cut,sort -i rules.csv -o out.xlsx \
     -f Enabled=true -c "Rule Name,Destination Ports" -s "Rule Name"
```

### Несколько входов -> табы xlsx
`-i` можно повторять. Каждый файл проходит указанные стадии и становится отдельным листом; имя листа берётся из имени файла.
```bash
pycc -t cut -c "Destination Ports,Destination Zones,Rule Name,Source Zones" -i rules.csv \
  | pycc -t uniq | pycc -t sort -s "Rule Name" -o Зоны.csv
pycc -t cut,sort -c "Rule Name,Enabled,Source Networks,Destination Networks,Destination Ports" \
  -s "Rule Name" -i rules.csv -o "Маршруты (Правила).csv"
pycc -t convert -i Зоны.csv -i "Маршруты (Правила).csv" -o rules.xlsx --del   # csv удаляются
```

### 2. Пайпами
Между стадиями передаётся CSV. Вход может идти из stdin, например прямо из API:
```bash
curl -s https://api.example/rules.csv \
  | pycc -t filter -f Enabled=true \
  | pycc -t cut -c "Rule Name,Source Zones" \
  | pycc -t uniq -u "Source Zones" --count -o zones.csv
```

### 3. YAML-pipeline
```bash
pycc run -c examples/firewall.yaml -i rules.csv
```
Типовой сценарий: входной csv раскладывается на 2 csv (зоны и правила), а затем оба пишутся табами в один xlsx.
```yaml
input: rules.csv
output: rules.xlsx               # все листы -> табы xlsx
steps:                           # общие шаги до разделения
  - filter: {fields: {Rule Name: null}}
sheets:
  Зоны:
    output: zones.csv            # необязательно: сохранить лист ещё и отдельным csv
    steps:
      - cut: {mode: keep, columns: [Destination Ports, Destination Zones, Rule Name, Source Zones]}
      - uniq
      - sort: {by: [Rule Name]}
  Маршруты (Правила):
    output: routes.csv
    steps:
      - cut: {mode: keep, columns: [Rule Name, Enabled, Source Networks, Destination Networks, Destination Ports]}
```
Результат: `zones.csv`, `routes.csv` и `rules.xlsx` с табами «Зоны» и «Маршруты (Правила)».
Лист можно записать коротко, просто списком шагов (`Зоны: [cut, uniq]`); тогда отдельный csv для него не создаётся.
Если общий `output` не задан, а у листов есть свой `output`, записываются только csv листов.
Если общий `output` — csv, каждый лист пишется в отдельный файл `<имя>_<лист>.csv`.

Шаг записывается либо одним именем, либо как `имя: {параметры}`. YAML может быть и просто списком шагов.
Неизвестные ключи и параметры вызывают ошибку ещё до начала выполнения. Ход выполнения выводится в stderr: `[i/n] шаг`.
Флаги CLI, переданные в `run`, переопределяют параметр во всех шагах, где он используется.

| Шаг | Параметры |
|---|---|
| `cut` | `mode` (keep\|drop), `columns` |
| `filter` | `fields`, `match` (exact\|regex\|contains), `ignore_case` |
| `sort` | `by`, `desc`, `numeric` |
| `uniq` | `fields`, `count`, `count_column`, `min_count` |
| `group` | `by`, `join_sep`, `count`, `count_column` |
| `convert` | — (меняется только формат вывода) |

Ключи верхнего уровня: `input`, `output`, `input_format`, `output_format`, `has_header`, `sep`, `out_sep`,
`encoding`, `sheet`, `delete_source`, `delete_intermediate`, `debug`, `steps`, `sheets`.

## Примеры (`examples/`)
| Файл | Что делает |
|---|---|
| `firewall.yaml` | выгрузка правил -> `zones.csv` + `routes.csv` -> `rules.xlsx` с табами «Зоны» и «Маршруты (Правила)» |
| `firewall.sh` | то же самое пайпами через CLI; промежуточные csv удаляются через `--del` |
| `api.yaml` | csv из API (stdin, разделитель `,`) -> статистика: правила по зонам, порты, сети правил |

```bash
pycc run -c examples/firewall.yaml -i rules.csv
./examples/firewall.sh rules.csv rules.xlsx
curl -s https://fw.example/api/rules.csv | pycc run -c examples/api.yaml -o stats.xlsx
```

## Колонки
- Если есть header, колонки выбираются по имени: `-c "Rule Name"`.
- По номеру (с 1) или диапазону: `-c 1,3-5`. Это работает и при наличии header, если такого имени нет.
- `--no-header` — данные без заголовка; колонки нумеруются `1..N`.
- `-c` можно повторять; внутри одного значения колонки перечисляются через запятую.

## Фильтры (динамические поля)
| Выражение | Смысл |
|---|---|
| `-f Field` | поле не пустое |
| `-f '!Field'` | поле пустое |
| `-f Field=v` | равно (или regex/contains по `--match`) |
| `-f Field!=v` | не равно |
| `-f 'Field~re'` / `-f 'Field!~re'` | regex совпадает / не совпадает |

Позитивные условия на одно и то же поле объединяются через ИЛИ, все остальные условия — через И.
В YAML/ENV условия можно задать словарём: `{Enabled: "true", Comment: null, Port: ["53","443"]}`.
Значения вроде `"Yes"`/`"No"` в YAML пишите в кавычках, иначе они прочитаются как логические true/false.

## uniq / group
- `uniq -u F` — оставляет первую строку для каждого уникального ключа (по умолчанию ключ — все колонки).
- `uniq -u F --count [--min-count N]` — выводит ключ и `count`; самые частые значения идут первыми.
- `group -g F [--join-sep ", "] [--count]` — остальные колонки склеиваются из уникальных непустых значений.

## Форматы
`csv`, `tsv`, `txt` (plaintext), `xlsx`. Формат определяется по расширению;
для stdin/stdout используется csv. Явно задать формат можно через `--in-format` / `--to`.

Разделители (CLI > YAML > ENV):
| ENV | CLI | По умолчанию | Назначение |
|---|---|---|---|
| `SEP` | `--sep` | csv: `;`, txt: пробелы | чтение и запись csv и txt; `auto` — угадать при чтении csv (`, ; tab \|`) |
| `OUT_SEP` | `--out-sep` | = `SEP` | только запись (например, читать `,`, писать `;`) |

`tsv` всегда использует табуляцию. Если `SEP` не задан, plaintext читается по пробелам, а записывается колонками, выровненными пробелами.
Если csv прочитался в одну колонку, а в данных явно другой разделитель, pycc выведет предупреждение с подсказкой, как это исправить.
Для чтения конкретного листа XLSX используйте `--sheet name|N`.
Все значения читаются как строки, поэтому `001` остаётся `001`.

## Удаление файлов
Файлы удаляются только после успешной записи итогового результата. stdin и выходные файлы не удаляются никогда.

| | исходный файл | промежуточные файлы |
|---|---|---|
| Что удаляет | `input` / `-i` | csv листов (`sheets.*.output`) в `pycc run` |
| ENV | `DELETE_SOURCE=true` | `DELETE_INTERMEDIATE=true` |
| YAML | `delete_source: true` | `delete_intermediate: true` |
| CLI | `--del` | `--del-intermediate` (только `pycc run`) |

`delete_intermediate` работает только если задан общий `output`; без него csv листов и есть результат, и они остаются.

В цепочке отдельных команд промежуточные файлы — это входы следующей команды, поэтому для них используется `--del`:
```bash
pycc -t filter -f Enabled=true -i export.csv -o step1.csv
pycc -t cut -c "Rule Name,Enabled" --del -i step1.csv -o result.xlsx    # step1.csv удалён
```

## ENV
По умолчанию настройки читаются из `.env` в текущей папке. Другой файл можно указать через `--env PATH`,
например, чтобы держать отдельные настройки под каждую выгрузку:
```bash
pycc run -c ngfw.yaml --env envs/ngfw.env
pycc -t cut -i export.csv --env envs/ngfw.env
```
Если указанного файла нет, pycc завершится с ошибкой. Переменные окружения shell имеют приоритет над значениями из файла.
Полный список переменных — в `.env.example`. Вложенные настройки задаются через `__`, списки и словари — в JSON:
`CUT__MODE=drop`, `CUT__COLUMNS=["Comment"]`, `FILTER__FIELDS={"Enabled":"true"}`, `UNIQ__COUNT=true`.

## Отладка
`--debug` (или `DEBUG=true` в ENV, или `debug: true` в YAML) выводит в stderr:
что прочитано (формат, разделитель, колонки, размер таблицы); для каждого шага итоговые параметры
после слияния CLI > YAML > ENV, сколько было и стало строк и колонок, время выполнения; что записано.
При ошибке выводится полный traceback. stdout не затрагивается, поэтому `--debug` можно ставить в любом месте пайпа.
```
$ pycc -t filter,cut -f Enabled=true -c "Rule Name,Enabled" -i rules.csv --debug
pycc[debug]: read rules.csv: format=csv header=True encoding=utf-8 -> 5 rows x 8 cols; columns=[...]
pycc[debug]: filter {'fields': ['Enabled=true'], 'match': 'exact', 'ignore_case': False}: 5 rows x 8 cols -> 4 rows x 8 cols (1.8 ms)
pycc[debug]: cut {'mode': 'keep', 'columns': ['Rule Name', 'Enabled']}: 4 rows x 8 cols -> 4 rows x 2 cols (0.8 ms)
pycc[debug]: write stdout: format=csv sep=';' header=True table='Sheet1' 4 rows x 2 cols
```

## Язык
Сообщения, ошибки и `--help` выводятся на английском или русском. Язык выбирается в таком порядке (как в pyResolv):
1. флаг `--lang {en,ru}`;
2. окружение: `LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG`;
3. английский.
```bash
pycc --lang ru --help
LANG=ru_RU.UTF-8 pycc -t cut -c nope -i rules.csv    # pycc: ошибка: колонка не найдена: 'nope' ...
```
Вывод `--debug` остаётся на английском. Переводы лежат в `po/ru.po` и компилируются в
`pycc/locale/ru/LC_MESSAGES/pycc.mo`:
```bash
make pot   # собрать строки из кода в po/pycc.pot
make mo    # скомпилировать po/ru.po (чистый Python, tools/msgfmt.py)
```

## Тесты
```bash
.venv/bin/pytest -q
```
