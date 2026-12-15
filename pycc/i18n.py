"""pycc localization via gettext (same scheme as pyResolv).

Strings in the code are English (that IS the msgid). The Russian translation
lives in the compiled catalog `pycc/locale/ru/LC_MESSAGES/pycc.mo`
(the human-readable source is `po/ru.po`; compile with `make mo`).

The language is chosen in priority order:
    1. the `lang` argument (the `--lang` flag);
    2. the environment — LANGUAGE / LC_ALL / LC_MESSAGES / LANG (read by gettext);
    3. English — via `fallback=True` the msgid is returned as-is.

Usage in modules:
    from pycc.i18n import _
    raise ColumnError(_("column not found: %(spec)r") % {"spec": spec})

`_` reads the current translation from a module global, so calling `setup(lang)`
once at the very start of `main()` is enough — every later call (including
argparse help and argparse's own messages) sees the chosen language.
"""
from __future__ import annotations

import argparse
import gettext as _gettext
from pathlib import Path
from typing import Optional

DOMAIN = "pycc"
LOCALEDIR = Path(__file__).parent / "locale"
LANGS = ("en", "ru")

# Default: an identity "translation" — the msgid is returned as-is (English).
_translation: _gettext.NullTranslations = _gettext.NullTranslations()


def setup(lang: Optional[str] = None) -> _gettext.NullTranslations:
    """Select the language and activate the translation (also for argparse).

    lang given (the --lang flag) -> that language; otherwise languages=None and
    gettext reads the environment. fallback=True: no catalog -> English msgid.
    """
    global _translation
    languages = [lang] if lang else None
    _translation = _gettext.translation(
        DOMAIN, localedir=str(LOCALEDIR), languages=languages, fallback=True
    )
    # argparse looks up its module-level `_` / `ngettext` at call time:
    # route "usage:", "options", "error: ..." etc. through our catalog.
    argparse._ = _          # type: ignore[attr-defined]
    argparse.ngettext = ngettext  # type: ignore[attr-defined]
    return _translation


def _(message: str) -> str:
    return _translation.gettext(message)


def ngettext(singular: str, plural: str, n: int) -> str:
    return _translation.ngettext(singular, plural, n)
