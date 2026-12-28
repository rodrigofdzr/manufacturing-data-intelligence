"""Finds imports the core is not allowed to make.

It reads the source instead of importing it, so imports hidden inside functions are found too.
"""

import ast
import sys
from pathlib import Path

CORE_PACKAGE = "manufacturing_data_intelligence.core"


def forbidden_imports(core_folder: Path) -> list[str]:
    """Describe every import that is neither the standard library nor the core itself."""
    problems = []
    for path in sorted(core_folder.rglob("*.py")):
        location = path.relative_to(core_folder)
        folders_below_core = len(location.parts) - 1
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Import | ast.ImportFrom):
                continue
            for module in _forbidden_modules(node, folders_below_core):
                problems.append(f"{location.as_posix()}:{node.lineno} imports {module}")
    return problems


def _forbidden_modules(node: ast.Import | ast.ImportFrom, folders_below_core: int) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names if not _is_allowed(alias.name)]
    module = node.module or ""
    if node.level == 0:
        return [] if _is_allowed(module) else [module]
    # One dot is the file's own folder; each extra dot goes up one more.
    leaves_core = node.level - 1 > folders_below_core
    return ["." * node.level + module] if leaves_core else []


def _is_allowed(module: str) -> bool:
    if module == CORE_PACKAGE or module.startswith(f"{CORE_PACKAGE}."):
        return True
    return module.split(".")[0] in sys.stdlib_module_names
