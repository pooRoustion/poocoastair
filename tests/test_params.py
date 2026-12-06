# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), u"..",
                                u"PooCoastAir.extension", u"lib"))

from stairtools import convert, params


def length_record(type_key, name, mm, read_only=False):
    return {
        "type_key": type_key,
        "parameter": name,
        "category": u"楼梯",
        "family": u"组装楼梯",
        "type_name": u"类型A",
        "storage": "Double",
        "read_only": read_only,
        "is_length": True,
        "value": convert.mm_to_feet(mm),
    }


def int_record(type_key, name, value, read_only=False):
    return {
        "type_key": type_key,
        "parameter": name,
        "category": u"楼梯",
        "family": u"组装楼梯",
        "type_name": u"类型A",
        "storage": "Integer",
        "read_only": read_only,
        "is_length": False,
        "value": value,
    }


class EditableTest(unittest.TestCase):
    def test_read_only_locked(self):
        self.assertFalse(params.is_editable(
            length_record("1", u"实际踢面高度", 175.0, read_only=True)))

    def test_element_id_locked(self):
        record = int_record("1", u"类型 ID", 123)
        record["storage"] = "ElementId"
        self.assertFalse(params.is_editable(record))

    def test_normal_editable(self):
        self.assertTrue(params.is_editable(
            length_record("1", u"最大踢面高度", 190.0)))


class SortTest(unittest.TestCase):
    def test_common_first(self):
        names = [u"扶手高度", u"zzz 自定义", u"最大踢面高度", u"最小踏面宽度"]
        ordered = params.sort_parameter_names(names)
        self.assertEqual(ordered[0], u"最大踢面高度")
        self.assertEqual(ordered[1], u"最小踏面宽度")
        self.assertEqual(ordered[-1], u"zzz 自定义")


class SnapshotDiffTest(unittest.TestCase):
    def setUp(self):
        records = [
            length_record("101", u"最大踢面高度", 190.0),
            length_record("101", u"最小踏面宽度", 250.0),
            int_record("101", u"最大踏步数", 18),
            length_record("102", u"最大踢面高度", 185.0),
        ]
        self.original = params.make_snapshot(records)

    def edited_copy(self):
        return dict((k, dict(v)) for k, v in self.original.items())

    def test_no_changes(self):
        self.assertEqual(
            params.diff_snapshots(self.original, self.edited_copy()), [])

    def test_detects_length_change(self):
        edited = self.edited_copy()
        edited[("101", u"最大踢面高度")]["value"] = convert.mm_to_feet(175.0)
        changes = params.diff_snapshots(self.original, edited)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["parameter"], u"最大踢面高度")
        self.assertAlmostEqual(
            convert.feet_to_mm(changes[0]["new_value"]), 175.0)

    def test_same_mm_retype_is_not_a_change(self):
        edited = self.edited_copy()
        edited[("101", u"最大踢面高度")]["value"] = convert.mm_to_feet(190.04)
        self.assertEqual(params.diff_snapshots(self.original, edited), [])

    def test_read_only_change_ignored(self):
        original = params.make_snapshot(
            [length_record("1", u"实际踢面高度", 175.0, read_only=True)])
        edited = dict((k, dict(v)) for k, v in original.items())
        edited[("1", u"实际踢面高度")]["value"] = convert.mm_to_feet(180.0)
        self.assertEqual(params.diff_snapshots(original, edited), [])

    def test_integer_change(self):
        edited = self.edited_copy()
        edited[("101", u"最大踏步数")]["value"] = 20
        changes = params.diff_snapshots(self.original, edited)
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["new_value"], 20)


class ParseCellTest(unittest.TestCase):
    def test_length_cell_mm_to_feet(self):
        record = length_record("1", u"最大踢面高度", 190.0)
        self.assertAlmostEqual(
            convert.feet_to_mm(params.parse_cell(record, u"175")), 175.0)

    def test_integer_cell(self):
        record = int_record("1", u"最大踏步数", 18)
        self.assertEqual(params.parse_cell(record, u"20"), 20)

    def test_bad_length_raises(self):
        record = length_record("1", u"最大踢面高度", 190.0)
        self.assertRaises(ValueError, params.parse_cell, record, u"高")


class ValidateTest(unittest.TestCase):
    def change(self, record, new_value):
        return {"type_key": record["type_key"],
                "parameter": record["parameter"],
                "old": record, "new_value": new_value}

    def test_negative_length_is_error(self):
        record = length_record("1", u"最大踢面高度", 190.0)
        errors, _ = params.validate_change(
            self.change(record, convert.mm_to_feet(-5.0)))
        self.assertTrue(errors)

    def test_positive_length_ok(self):
        record = length_record("1", u"最大踢面高度", 190.0)
        errors, _ = params.validate_change(
            self.change(record, convert.mm_to_feet(175.0)))
        self.assertEqual(errors, [])

    def test_negative_integer_is_error(self):
        record = int_record("1", u"最大踏步数", 18)
        errors, _ = params.validate_change(self.change(record, -1))
        self.assertTrue(errors)


class ComfortTest(unittest.TestCase):
    def test_inside_band_no_warning(self):
        # 2*175 + 280 = 630, the top edge of the band.
        self.assertIsNone(params.comfort_warning(175.0, 280.0))
        self.assertIsNone(params.comfort_warning(165.0, 280.0))

    def test_outside_band_warns(self):
        self.assertIsNotNone(params.comfort_warning(190.0, 280.0))
        self.assertIsNotNone(params.comfort_warning(150.0, 260.0))

    def test_missing_input_no_warning(self):
        self.assertIsNone(params.comfort_warning(None, 280.0))


if __name__ == "__main__":
    unittest.main()
