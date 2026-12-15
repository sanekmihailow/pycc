# Changelog

## [0.2.0] - 2026-12-15
### Добавлено
- `--env PATH`: указать файл настроек вместо `./.env`.
- `--lang {en,ru}`: язык сообщений, ошибок и `--help` (как в pyResolv: флаг > `LANGUAGE`/`LC_ALL`/`LC_MESSAGES`/`LANG` > English). Перевод в `po/ru.po`, `make pot` / `make mo`.
- README на двух языках: `README.md` (English) и `README.ru.md` (русский), как в pyResolv.

## [0.1.0] - 2026-12-14

Первая версия.

### Возможности
- Стадии: `cut` (keep/drop), `filter` (динамические поля), `sort`, `uniq` (с подсчётом и `min_count`), `group` (склейка значений), `convert`.
- Колонки выбираются по имени из header или по номеру и диапазону (`1,3-5`); `--no-header` для данных без заголовка.
- Фильтры: `F`, `!F`, `F=v`, `F!=v`, `F~re`, `F!~re`; режимы сравнения `exact`, `regex`, `contains`, `ignore_case`.
- Форматы: csv, tsv, txt (plaintext), xlsx; вход из файла или stdin, выход в файл или stdout.
- Разделители: `SEP` (по умолчанию csv `;`, txt — пробелы, `auto` угадывает) и необязательный `OUT_SEP`.
- Три способа запуска: одна команда (`-t a,b,c`), пайпы, YAML-pipeline (`pycc run -c`).
- Приоритет настроек: CLI > YAML > ENV (`.env`).
- Мульти-листовой xlsx: `sheets` в YAML, свой `output` у листа, несколько `-i` в CLI становятся табами.
- Удаление файлов: `--del` / `DELETE_SOURCE` для исходного, `--del-intermediate` / `DELETE_INTERMEDIATE` для промежуточных.
- `--debug` / `DEBUG`: параметры шагов, размеры таблиц, время, traceback (в stderr).
- Подсказки при ошибках: неверный разделитель csv, файл данных вместо YAML в `-c`.
- Примеры: `examples/firewall.yaml`, `examples/firewall.sh`, `examples/api.yaml`.
