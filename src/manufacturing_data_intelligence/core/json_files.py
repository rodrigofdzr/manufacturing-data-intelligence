"""Write JSON files that are either complete or not there at all."""

import json
import os
from pathlib import Path
from typing import Any
from uuid import uuid4


def write_json(target: Path, content: dict[str, Any]) -> None:
    """Write next to the target, then swap, so readers never see a partial file."""
    # The same folder is needed because a swap is only atomic within one file system.
    temporary = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("w", encoding="utf-8") as file:
            json.dump(content, file, indent=2, ensure_ascii=False)
            file.write("\n")
        os.replace(temporary, target)
    finally:
        # After a successful swap there is nothing left to remove.
        temporary.unlink(missing_ok=True)
