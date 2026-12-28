"""Turn source files into raw rows, before anything is known about their values."""

import csv
from collections.abc import Iterator
from pathlib import Path
from typing import Any

# The key for values that come after the last column of the header.
SURPLUS_VALUES = "(surplus values)"


def read_csv(path: Path) -> Iterator[dict[str, Any]]:
    """Yield one row at a time, so memory doesn't grow with the file.

    Values that a short row lacks are None. A long row keeps the extra ones as a list.
    """
    with path.open(encoding="utf-8", newline="") as file:
        yield from csv.DictReader(file, restkey=SURPLUS_VALUES)
