from __future__ import annotations

import csv
import io
import json
from typing import Any


class ExportService:
    """Generates CSV (UTF-8 BOM) and JSON exports from read-only query results."""

    @staticmethod
    def to_csv_bytes(columns: list[str], rows: list[dict[str, Any]]) -> bytes:
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_MINIMAL)
        if columns:
            writer.writerow(columns)
            for row in rows:
                writer.writerow([ExportService._format_cell(row.get(c)) for c in columns])
        # UTF-8 BOM for clean Excel opening with accents
        return ("\ufeff" + buf.getvalue()).encode("utf-8")

    @staticmethod
    def to_json_bytes(columns: list[str], rows: list[dict[str, Any]]) -> bytes:
        payload = {
            "columns": columns,
            "row_count": len(rows),
            "rows": rows,
        }
        return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")

    @staticmethod
    def _format_cell(val: Any) -> str:
        if val is None:
            return ""
        if isinstance(val, (dict, list)):
            return json.dumps(val, ensure_ascii=False)
        return str(val)
