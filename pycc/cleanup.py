"""--del: remove source/intermediate files after a successful write."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Iterable

from .io import is_stdio
from .i18n import _


def delete_inputs(inputs: Iterable[str | None], outputs: Iterable[str | None]) -> list[str]:
    """Delete input files. Never touches stdin ("-"/None) or any of the outputs."""
    protected = {Path(o).resolve() for o in outputs if not is_stdio(o)}
    removed: list[str] = []
    for path in inputs:
        if is_stdio(path):
            continue
        p = Path(path)
        if p.resolve() in protected:
            print(_("pycc: skip delete of %(path)s (it is an output)") % {"path": p},
                  file=sys.stderr)
            continue
        if p.is_file():
            p.unlink()
            removed.append(str(p))
            print(_("pycc: deleted %(path)s") % {"path": p}, file=sys.stderr)
    return removed
