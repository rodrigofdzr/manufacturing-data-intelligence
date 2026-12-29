"""The core must stay free of third-party packages and of the adapters around it."""

from pathlib import Path

import pytest

import manufacturing_data_intelligence.core
from import_check import forbidden_imports

CORE = Path(manufacturing_data_intelligence.core.__file__).parent


def test_core_imports_only_the_standard_library() -> None:
    assert list(CORE.rglob("*.py")), "no core files found to check"
    assert forbidden_imports(CORE) == []


@pytest.mark.parametrize(
    "statement",
    [
        "import requests",
        "import requests.adapters as adapters",
        "from fastapi import FastAPI",
        "import manufacturing_data_intelligence.api",
        "from manufacturing_data_intelligence import cli",
        "from .. import cli",
        "from ..api import app",
        "def load():\n    import requests",
    ],
)
def test_check_reports_a_forbidden_import(tmp_path: Path, statement: str) -> None:
    (tmp_path / "module.py").write_text(statement, encoding="utf-8")

    assert len(forbidden_imports(tmp_path)) == 1


@pytest.mark.parametrize(
    "statement",
    [
        "import json",
        "from collections.abc import Iterator",
        "from manufacturing_data_intelligence.core.validation import CycleEvent",
        "from .records import CycleEvent",
    ],
)
def test_check_allows_the_standard_library_and_the_core_itself(
    tmp_path: Path, statement: str
) -> None:
    (tmp_path / "module.py").write_text(statement, encoding="utf-8")

    assert forbidden_imports(tmp_path) == []


def test_check_looks_inside_subfolders(tmp_path: Path) -> None:
    folder = tmp_path / "nested"
    folder.mkdir()
    (folder / "module.py").write_text("from ..records import A\nfrom ...api import app\n")

    assert forbidden_imports(tmp_path) == ["nested/module.py:2 imports ...api"]
