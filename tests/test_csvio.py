# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), u"..",
                                u"PooCoastAir.extension", u"lib"))

from stairtools import convert, csvio, params
from test_params import int_record, length_record


def sample_snapshot():
    return params.make_snapshot([
        length_record("101", u"最大踢面高度", 190.0),
        length_record("101", u"最小踏面宽度", 250.0),
        int_record("101", u"最大踏步数", 18),
    ])


class ExportTest(unittest.TestCase):
    def test_row_shape(self):
        row = csvio.record_to_row(length_record("1", u"最大踢面高度", 190.0))
        self.assertEqual(row["Parameter"], u"最大踢面高度")
        self.assertEqual(row["Value"], u"190.0")
        self.assertEqual(row["Unit"], u"mm")
        self.assertEqual(row["StorageType"], "Double")

    def test_csv_roundtrip(self):
        text = csvio.rows_to_csv_text(csvio.snapshot_to_rows(sample_snapshot()))
        rows = csvio.parse_csv_text(text)
        self.assertEqual(len(rows), 3)
        names = sorted(r["Parameter"] for r in rows)
        self.assertEqual(names, sorted([u"最大踢面高度", u"最小踏面宽度",
                                        u"最大踏步数"]))

    def test_missing_columns_raise(self):
        self.assertRaises(ValueError, csvio.parse_csv_text,
                          u"Foo,Bar\n1,2\n")

    def test_bom_tolerated(self):
        text = csvio.rows_to_csv_text(csvio.snapshot_to_rows(sample_snapshot()))
        rows = csvio.parse_csv_text(u"\ufeff" + text)
        self.assertEqual(len(rows), 3)


class ImportTest(unittest.TestCase):
    def rows_with(self, parameter, value):
        return [{
            "Category": u"楼梯", "Family": u"组装楼梯", "Type": u"类型A",
            "Parameter": parameter, "Value": value,
            "Unit": u"mm", "StorageType": "Double",
        }]

    def test_apply_matching_row(self):
        edited, applied, skipped = csvio.apply_import(
            sample_snapshot(), self.rows_with(u"最大踢面高度", u"175"))
        self.assertEqual(len(applied), 1)
        self.assertEqual(skipped, [])
        record = edited[("101", u"最大踢面高度")]
        self.assertAlmostEqual(convert.feet_to_mm(record["value"]), 175.0)

    def test_unchanged_value_not_applied(self):
        _, applied, _ = csvio.apply_import(
            sample_snapshot(), self.rows_with(u"最大踢面高度", u"190"))
        self.assertEqual(applied, [])

    def test_unknown_type_skipped(self):
        rows = self.rows_with(u"最大踢面高度", u"175")
        rows[0]["Type"] = u"不存在的类型"
        _, applied, skipped = csvio.apply_import(sample_snapshot(), rows)
        self.assertEqual(applied, [])
        self.assertEqual(len(skipped), 1)

    def test_bad_value_skipped(self):
        _, applied, skipped = csvio.apply_import(
            sample_snapshot(), self.rows_with(u"最大踢面高度", u"很高"))
        self.assertEqual(applied, [])
        self.assertEqual(len(skipped), 1)

    def test_read_only_skipped(self):
        snapshot = params.make_snapshot(
            [length_record("1", u"实际踢面高度", 175.0, read_only=True)])
        rows = self.rows_with(u"实际踢面高度", u"180")
        _, applied, skipped = csvio.apply_import(snapshot, rows)
        self.assertEqual(applied, [])
        self.assertEqual(len(skipped), 1)

    def test_import_then_diff(self):
        snapshot = sample_snapshot()
        edited, _, _ = csvio.apply_import(
            snapshot, self.rows_with(u"最小踏面宽度", u"280"))
        changes = params.diff_snapshots(snapshot, edited)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["parameter"], u"最小踏面宽度")


if __name__ == "__main__":
    unittest.main()
