PY ?= .venv/bin/python

.PHONY: help pot mo test

help:
	@echo "make pot   - extract messages from the code into po/pycc.pot"
	@echo "make mo    - compile po/ru.po into pycc/locale/ru/LC_MESSAGES/pycc.mo"
	@echo "make test  - run the test suite"

pot:
	$(PY) tools/extract.py po/pycc.pot

mo:
	$(PY) tools/msgfmt.py po/ru.po pycc/locale/ru/LC_MESSAGES/pycc.mo

test:
	$(PY) -m pytest -q
