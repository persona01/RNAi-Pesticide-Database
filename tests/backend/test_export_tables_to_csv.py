from __future__ import annotations

import csv
import sys
import tempfile
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from database import CompatRow  # noqa: E402
from scripts.export_tables_to_csv import _export_table  # noqa: E402


class FakeCursor:
    def __init__(self):
        self.description = [("row_id",), ("Target Pest",), ("Target Gene",)]
        self._rows = [
            CompatRow(["row_id", "Target Pest", "Target Gene"], [1, "aphid", "geneA"]),
            CompatRow(["row_id", "Target Pest", "Target Gene"], [2, "beetle", "geneB"]),
        ]
        self._offset = 0

    def fetchmany(self, size=1):
        if self._offset >= len(self._rows):
            return []
        rows = self._rows[self._offset:self._offset + size]
        self._offset += len(rows)
        return rows


class FakeConn:
    def __init__(self):
        self.cursor = FakeCursor()

    def execute(self, query):
        return self.cursor


class ExportTablesToCsvTests(unittest.TestCase):
    def test_export_writes_row_values_not_column_names(self):
        conn = FakeConn()
        with tempfile.TemporaryDirectory() as tmp:
            output_path = Path(tmp) / "sigs.csv"
            row_count = _export_table(conn, "sigs", output_path)

            self.assertEqual(2, row_count)

            with output_path.open("r", encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))

        self.assertEqual(["Target Pest", "Target Gene"], rows[0])
        self.assertEqual(["aphid", "geneA"], rows[1])
        self.assertEqual(["beetle", "geneB"], rows[2])


if __name__ == "__main__":
    unittest.main()
