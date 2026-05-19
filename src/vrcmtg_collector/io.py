from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable


def write_rows(rows: Iterable[dict[str, str]], columns: list[str], csv_path: Path, json_path: Path) -> None:
    materialized = list(rows)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)

    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(materialized)

    json_path.write_text(
        json.dumps(materialized, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
