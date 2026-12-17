"""gateway_api.py is loaded BY FILE PATH from another app (XPAirportBuilder,
docs/SceneryMapKit.md): it must stay stdlib-only at import time (``requests``
only inside ``_http_fetch``), carry no package-relative import, and keep the
public names that app calls.  No network.
"""
from __future__ import annotations

import ast
import importlib.util
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(os.path.dirname(HERE), "src", "auto_patch", "gateway_api.py")

#: the names a host app calls; renaming one breaks it silently
PUBLIC = ("airport", "recommended_id", "scenery", "pack_files",
          "GatewayError", "TIMEOUT_S")


def _tree() -> ast.Module:
    with open(PATH, encoding="utf-8") as handle:
        return ast.parse(handle.read(), PATH)


def test_no_relative_import():
    for node in ast.walk(_tree()):
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"relative import at line {node.lineno}"


def test_module_level_imports_are_stdlib():
    stdlib = set(sys.stdlib_module_names) | {"__future__"}
    for node in _tree().body:
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        else:
            continue
        for name in names:
            assert name.split(".")[0] in stdlib, f"{name} is not stdlib"


def test_only_http_fetch_imports_requests():
    for func in ast.walk(_tree()):
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for node in ast.walk(func):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                         else [node.module or ""])
                stdlib = set(sys.stdlib_module_names)
                for name in names:
                    root = name.split(".")[0]
                    if root not in stdlib:
                        assert (func.name, root) == ("_http_fetch", "requests"), \
                            f"{func.name} imports {name}"


def test_public_names_by_file_path():
    spec = importlib.util.spec_from_file_location("host_gateway_api", PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in PUBLIC:
        assert hasattr(module, name), name
    for name in ("airport", "recommended_id", "scenery", "pack_files"):
        assert callable(getattr(module, name)), name
    assert issubclass(module.GatewayError, Exception)
    assert isinstance(module.TIMEOUT_S, (int, float))


def test_loads_alone_in_a_clean_interpreter():
    """No ``src`` on sys.path, no site packages: the file still imports."""
    code = ("import importlib.util as u, sys; "
            f"s = u.spec_from_file_location('g', {PATH!r}); "
            "m = u.module_from_spec(s); s.loader.exec_module(m); "
            "assert 'requests' not in sys.modules; "
            f"print(all(hasattr(m, n) for n in {PUBLIC!r}))")
    out = subprocess.run([sys.executable, "-I", "-S", "-c", code],
                         capture_output=True, text=True, check=True,
                         cwd=os.path.dirname(PATH))
    assert out.stdout.strip() == "True"
