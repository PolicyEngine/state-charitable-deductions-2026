"""Check that the hand-edited law tables still parse as their headers say."""

import csv
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent


def rows(path):
    with open(ROOT / path, encoding="utf-8", newline="") as f:
        return list(csv.reader(f, strict=True))


class LawTables(unittest.TestCase):
    def test_every_row_has_the_header_s_columns(self):
        for path in (
            "results/law-2026.csv",
            "results/law-cases.csv",
            "sources/sources.csv",
        ):
            header, *body = rows(path)
            self.assertTrue(body, path)
            for number, row in enumerate(body, 2):
                with self.subTest(path=path, row=number, unit=row[0]):
                    self.assertEqual(len(row), len(header))

    def test_each_summary_row_names_its_page_and_counts_its_questions(self):
        header, *body = rows("results/law-2026.csv")
        for row in body:
            row = dict(zip(header, row))
            with self.subTest(state=row["state"]):
                self.assertTrue(row["open_questions"].isdigit())
                self.assertTrue((ROOT / row["page_file"]).is_file())

    def test_no_page_lists_a_source_twice(self):
        _, *body = rows("sources/sources.csv")
        keys = [tuple(row[:2]) for row in body]
        self.assertEqual(len(keys), len(set(keys)))


if __name__ == "__main__":
    unittest.main()
