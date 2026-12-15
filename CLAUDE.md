# CLAUDE.md

## Проект
**pycc** (python cut column) — универсальный CLI-инструмент для обрезки лишних колонок и фильтрации табличных данных (CSV, TSV, plaintext, XLSX).

## Возможности (требования)
- Режимы `keep` (оставить колонки) и `drop` (удалить колонки). Колонки задаются по имени из header; если header нет (`--no-header`), то по номеру колонки (с 1, допускаются диапазоны `1-3`).
- Динамические фильтрующие поля: `-f Field=value`, `-f Field` (поле не пустое), `-f Field~regex`, `-f Field!=value`. По умолчанию точное совпадение.
- Сортировка, уникальность (с подсчётом строк по полю: `--count`, `--min-count`), группировка (остальные колонки склеиваются уникальными значениями через разделитель).
- Конвертация csv ↔ xlsx ↔ plaintext.
- Вход из файла (`-i`) или из stdin; выход в файл (`-o`) или в stdout.
- `--del`: удаление исходного файла и промежуточных файлов, только после успешной записи. stdin и выходной файл не удаляются никогда.
- Мульти-листовой XLSX: из одного входного файла за один запуск создаётся несколько листов (секция `sheets:` в YAML).

## Режимы запуска
1. Одна команда CLI: `pycc --type cut --mode keep -c "Rule Name" -i in.csv -o out.csv`
2. Пайпы: `cat in.csv | pycc --type filter -f Enabled=true | pycc --type uniq --count`. Между стадиями всегда передаётся CSV.
3. YAML-pipeline: `pycc run -c pipeline.yaml -o out.xlsx` (пример: `examples/firewall.yaml`).

**Приоритет настроек: CLI > YAML > ENV (.env)**. Неизвестные параметры шагов в YAML вызывают ошибку валидации до начала выполнения. Ход выполнения пишется в stderr в виде `[i/n] step`.

## Архитектура
```
pycc/
  cli.py       # argparse: --type {cut,filter,sort,uniq,group,convert} и подкоманда `run`
  config.py    # Settings (pydantic-settings), .env, env_nested_delimiter="__"
  io.py        # read_table / write_table: форматы, stdin/stdout, header, sep, encoding
  columns.py   # разбор спецификации колонок (имя | номер | диапазон)
  stages/      # cut, filter, sort, uniq, group, convert: чистые функции DataFrame -> DataFrame
  runner.py    # YAML-pipeline: steps + sheets, слияние приоритетов
  cleanup.py   # логика --del
  i18n.py      # gettext: --lang > LANGUAGE/LC_ALL/LC_MESSAGES/LANG > English; переводит и argparse
  locale/ru/LC_MESSAGES/pycc.mo   # скомпилированный каталог (коммитится)
po/            # ru.po (перевод), pycc.pot (шаблон)
tools/         # extract.py (сбор строк _()), msgfmt.py (.po -> .mo, чистый Python)
tests/         # pytest
```
- Стадии — чистые функции `(df, **params) -> df`, без операций ввода-вывода. Весь ввод-вывод находится в `io.py`.
- Данные читаются как строки: `dtype=str, keep_default_na=False`. Значения нельзя менять незаметно.
- Один `SEP` для csv и txt, на чтение и на запись. Если он не задан, у каждого формата своё значение по умолчанию: csv — `;`, txt — пробелы. Необязательный `OUT_SEP` переопределяет только запись.
- ENV-переменные с вложенностью через `__`, например `CUT__MODE`, `FILTER__FIELDS`, `UNIQ__COUNT`. Списки и словари задаются в JSON. Все переменные документируются в `.env.example`.

## Стек
Python 3.10+, pandas, openpyxl, pydantic-settings, PyYAML, pytest.

## Команды
```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest -q
.venv/bin/pycc --help
make pot && make mo   # после изменения сообщений
```

## Соглашения
- Документация в двух языках, как в pyResolv: `README.md` (English) и `README.ru.md` (русский), в начале каждого — строка переключения языка. При изменениях обновлять оба. Код и комментарии — на английском.
- Все сообщения пользователю, ошибки и тексты `--help` оборачиваются в `_()` из `pycc.i18n`; форматирование через `%(name)s`, не f-строки. После изменений: перевод в `po/ru.po`, затем `make pot` и `make mo`; тесты проверяют полноту перевода, совпадение плейсхолдеров и актуальность `.mo`. Вывод `--debug` не переводится.
- Для каждой стадии и для приоритета CLI > YAML > ENV нужны тесты.
- `*.csv`, `.env` и `.md/` находятся в `.gitignore`. Тестовые данные генерируются в тестах (`tmp_path`), реальные выгрузки не коммитятся.
