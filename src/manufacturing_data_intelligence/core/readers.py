"""Turn source files into raw rows, before anything is known about their values."""

import csv
from collections.abc import Iterator
from pathlib import Path
from typing import Any


def read_csv(path: Path) -> Iterator[dict[str, Any]]:
    """Yield one row at a time, so memory doesn't grow with the file."""
    with path.open(encoding="utf-8", newline="") as file:
        yield from csv.DictReader(file)
