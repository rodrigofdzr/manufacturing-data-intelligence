"""Measure how much memory an analysis adds, with rows read one at a time and all loaded first.

Writes `web/memory.json`, which the project page shows. The rows are made up, and are the same in
every run. Each measurement is a new process, because a process never reports less than its peak.
"""

import csv
import json
import platform
import random
import resource
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, BinaryIO
from unittest.mock import patch

from manufacturing_data_intelligence.core import ingestion
from manufacturing_data_intelligence.core.readers import read_rows
from manufacturing_data_intelligence.core.validation import EVENT_FIELD_BY_COLUMN

RECORDS = 1_000_000
MACHINES = 8
PRODUCTS = 5
RESULT = Path(__file__).resolve().parents[1] / "web" / "memory.json"


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "records.csv"
        _write_records(source)
        ways = ["reading_only", "one_at_a_time", "all_loaded"]
        with ThreadPoolExecutor() as pool:
            megabytes = list(pool.map(_measure, ways, [source] * len(ways)))
        result = {
            "records": RECORDS,
            "file_mb": round(source.stat().st_size / 1_000_000),
            **{f"{way}_mb": size for way, size in zip(ways, megabytes, strict=True)},
            "python": platform.python_version(),
            "system": f"{platform.system()} {platform.machine()}",
        }
    RESULT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(RESULT.read_text(encoding="utf-8"))


def _write_records(target: Path) -> None:
    numbers = random.Random(1)
    start = datetime(2026, 1, 1)
    with target.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(EVENT_FIELD_BY_COLUMN)
        for record in range(RECORDS):
            writer.writerow(
                [
                    start + timedelta(minutes=record // MACHINES),
                    f"MC-{record % MACHINES + 1:03}",
                    f"PRD-{numbers.randint(1, PRODUCTS):03}",
                    round(numbers.uniform(40, 80), 2),
                    "Completed",
                    0,
                    round(numbers.uniform(20, 60), 1),
                ]
            )


def _measure(way: str, source: Path) -> int:
    command = [sys.executable, __file__, way, str(source)]
    return int(subprocess.run(command, check=True, capture_output=True, text=True).stdout)


def _analyze(way: str, source: Path) -> None:
    before = _peak_mb()
    with source.open("rb") as file:
        if way == "reading_only":
            for _ in read_rows(file, source.name):
                pass
        else:
            reader = _load_all_rows if way == "all_loaded" else read_rows
            with patch.object(ingestion, "read_rows", reader):
                ingestion.analyze_file(file, source.name, datetime.now(UTC))
    print(round(_peak_mb() - before))


def _load_all_rows(file: BinaryIO, file_name: str) -> list[dict[str, Any]]:
    return list(read_rows(file, file_name))


def _peak_mb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS reports bytes, and Linux reports kilobytes.
    return peak / 1_000_000 if sys.platform == "darwin" else peak / 1_000


if __name__ == "__main__":
    if len(sys.argv) == 3:
        _analyze(sys.argv[1], Path(sys.argv[2]))
    else:
        main()
