#!/usr/bin/env python3
"""capture_remap.py -- a replay capture's pack paths moved to renamed
Custom Scenery folders (the owner's pack rename of 2026-12-14), so an older
``v2_solve_replay --capture`` pickle replays on the renamed install.

    venv/bin/python tools/capture_remap.py IN.pkl OUT.pkl [--map RENAME.tsv]

``RENAME.tsv``: ``old folder<TAB>new folder`` per line (default: the
2026-12-14 map beside Custom Scenery).  Every string holding
``/Custom Scenery/<old>`` is rewritten, deep, through tuples, lists, sets,
dicts, numpy object arrays, dataclasses and engine objects; an object is
visited ONCE and its remapped copy kept beside it (the memo holds the
original alive, so a freed object's id is never reused -- the bug that
corrupted lane lstation2's first remap).  Promoted from lane lpads2's
scratch on its third use (lane lpadsA)."""
from __future__ import annotations

import argparse
import dataclasses
import os
import pickle
import sys

import numpy as np

# The console is UTF-8 before anything prints (#171, #125): ONE derivation
# site, ``src/O4_Console_Encoding.py``.  Twin: ``tests/test_console_encoding.py``.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import O4_Console_Encoding as _o4console  # noqa: E402, I001

_o4console.configure_console_streams()

DEFAULT_MAP = os.path.expanduser("~/X-Plane 12/Custom Scenery rename map 2026-12-14.tsv")
ROOT = "/Custom Scenery/"


class Remapper:
    """Rewrites ``/Custom Scenery/<old>`` to ``<new>`` in every string it
    reaches; ``hits`` counts the strings changed."""

    def __init__(self, rename: dict[str, str]) -> None:
        self.rename = rename
        self.hits = 0
        self.memo: dict[int, tuple] = {}

    def text(self, s: str) -> str:
        i = s.find(ROOT)
        if i < 0:
            return s
        j = i + len(ROOT)
        k = s.find("/", j)
        new = self.rename.get(s[j:k if k >= 0 else len(s)])
        if new is None:
            return s
        self.hits += 1
        return s[:j] + new + (s[k:] if k >= 0 else "")

    def __call__(self, o):
        if isinstance(o, str):
            return self.text(o)
        if o is None or isinstance(o, (int, float, bool, bytes, complex)):
            return o
        got = self.memo.get(id(o))
        if got is not None:
            return got[1]
        self.memo[id(o)] = (o, o)
        out = self._inside(o)
        self.memo[id(o)] = (o, out)
        return out

    def _inside(self, o):
        if isinstance(o, np.ndarray):
            if o.dtype == object:
                for k, v in enumerate(o.flat):
                    o.flat[k] = self(v)
            return o
        if isinstance(o, tuple):
            new = [self(v) for v in o]
            if all(a is b for a, b in zip(new, o, strict=True)):
                return o
            return type(o)(*new) if hasattr(o, "_fields") else tuple(new)
        if isinstance(o, list):
            o[:] = [self(v) for v in o]
            return o
        if isinstance(o, (set, frozenset)):
            return type(o)(self(v) for v in o)
        if isinstance(o, dict):
            items = [(self(k), self(v)) for k, v in o.items()]
            o.clear()
            o.update(items)
            return o
        if dataclasses.is_dataclass(o) and not isinstance(o, type):
            for f in dataclasses.fields(o):
                self._set(o, f.name)
        d = getattr(o, "__dict__", None)
        if isinstance(d, dict) and not isinstance(o, type) and (
                dataclasses.is_dataclass(o) or type(o).__module__.split(".")[0]
                in ("auto_patch_v2", "auto_patch", "__main__")):
            for k in list(d):
                self._set(o, k)
        return o

    def _set(self, o, name: str) -> None:
        try:
            v = getattr(o, name)
        except AttributeError:
            return
        nv = self(v)
        if nv is not v:
            object.__setattr__(o, name, nv)


def read_map(path: str) -> dict[str, str]:
    """``old -> new`` from a TSV of folder names."""
    with open(path, encoding="utf-8") as fh:
        return dict(ln.rstrip("\n").split("\t")[:2] for ln in fh if "\t" in ln)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--map", default=DEFAULT_MAP)
    a = ap.parse_args(argv)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                    "src"))
    sys.setrecursionlimit(100000)
    r = Remapper(read_map(a.map))
    with open(a.src, "rb") as fh:
        d = r(pickle.load(fh))
    print(f"remapped {r.hits} strings")
    with open(a.dst, "wb") as fh:
        pickle.dump(d, fh, protocol=pickle.HIGHEST_PROTOCOL)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
