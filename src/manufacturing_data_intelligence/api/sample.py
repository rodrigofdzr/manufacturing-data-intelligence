"""The built-in sample Analysis, which works without a file or a database."""

import json
from pathlib import Path

from manufacturing_data_intelligence.core.snapshot import PlantSnapshot

SAMPLE_ID = "sample"
# The project's own saved results, so that the API and the web page show the same sample.
SAMPLE_FILE = Path(__file__).parents[3] / "output" / "snapshot.json"

# Loaded once at startup, so a missing file is noticed there and not on a request.
SAMPLE_SNAPSHOT = PlantSnapshot.from_dict(json.loads(SAMPLE_FILE.read_text(encoding="utf-8")))
