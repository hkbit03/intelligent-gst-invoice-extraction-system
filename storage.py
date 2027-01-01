"""Correction log and exports."""
import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path

LOG = Path("discrepancies.jsonl")


def log(**entry) -> None:
    entry["timestamp"] = datetime.now(timezone.utc).isoformat()
    with LOG.open("a", encoding="utf-8") as file:
        file.write(json.dumps(entry) + "\n")


def to_json(record: dict) -> str:
    return json.dumps(record, indent=2)


def to_csv(record: dict) -> str:
    row = {}
    for key, value in record.items():
        value = "; ".join(value) if isinstance(value, list) else value
        # Stop spreadsheet apps running invoice text as a formula
        if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
            value = "'" + value
        row[key] = value
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=row)
    writer.writeheader()
    writer.writerow(row)
    return out.getvalue()
