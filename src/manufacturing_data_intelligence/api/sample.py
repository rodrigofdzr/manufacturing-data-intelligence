"""The built-in sample Analysis, which works without a file or a database.

The package carries the Plant Snapshot of `data/sample_data.csv`, because an installed copy has no
`data/` folder. Its figures are calculated on read, like those of any other Analysis. A test
analyzes the CSV file again and fails if this snapshot no longer matches it.
"""

import json
from importlib.resources import files

from manufacturing_data_intelligence.core.snapshot import PlantSnapshot

SAMPLE_ID = "sample"


def _load_sample() -> PlantSnapshot:
    saved = files("manufacturing_data_intelligence.api").joinpath("sample_snapshot.json")
    return PlantSnapshot.from_dict(json.loads(saved.read_text(encoding="utf-8")))


# Loaded once at startup, so a package built without the file fails there and not on a request.
SAMPLE_SNAPSHOT = _load_sample()
