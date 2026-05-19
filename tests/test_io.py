import csv
import json

from vrcmtg_collector.io import write_rows
from vrcmtg_collector.models import PROFILE_COLUMNS


def test_write_rows_writes_csv_and_json(tmp_path):
    rows = [
        {
            "circle_name": "A",
            "space_no": "B",
            "source_profile_url": "https://x.com/a",
            "platform": "x",
            "account_id": "a",
            "notes": "",
        }
    ]
    csv_path = tmp_path / "profiles.csv"
    json_path = tmp_path / "profiles.json"

    write_rows(rows, PROFILE_COLUMNS, csv_path, json_path)

    with csv_path.open(newline="", encoding="utf-8") as handle:
        assert list(csv.DictReader(handle)) == rows
    assert json.loads(json_path.read_text(encoding="utf-8")) == rows
