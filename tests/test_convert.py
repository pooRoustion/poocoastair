# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), u"..",
                                u"PooCoastAir.extension", u"lib"))

from stairtools import convert


class FeetMmTest(unittest.TestCase):
    def test_one_foot_is_304_8_mm(self):
        self.assertAlmostEqual(convert.feet_to_mm(1.0), 304.8)

    def test_mm_to_feet_roundtrip(self):
        self.assertAlmostEqual(convert.mm_to_feet(304.8), 1.0)
        self.assertAlmostEqual(
            convert.feet_to_mm(convert.mm_to_feet(165.0)), 165.0)

    def test_none_passes_through(self):
        self.assertIsNone(convert.feet_to_mm(None))
        self.assertIsNone(convert.mm_to_feet(None))

    def test_format_mm(self):
        self.assertEqual(convert.format_mm(convert.mm_to_feet(165.0)), u"165.0")
        self.assertEqual(convert.format_mm(None), u"")


class ParseLengthTest(unittest.TestCase):
    def test_plain_number(self):
        self.assertEqual(convert.parse_length(u"280"), 280.0)

    def test_with_unit_suffix(self):
        self.assertEqual(convert.parse_length(u"280mm"), 280.0)
        self.assertEqual(convert.parse_length(u" 280 MM "), 280.0)

    def test_numeric_input(self):
        self.assertEqual(convert.parse_length(175), 175.0)

    def test_garbage_raises(self):
        self.assertRaises(ValueError, convert.parse_length, u"abc")
        self.assertRaises(ValueError, convert.parse_length, u"")
        self.assertRaises(ValueError, convert.parse_length, None)


class ParseIntegerTest(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(convert.parse_integer(u"12"), 12)

    def test_float_spelling(self):
        self.assertEqual(convert.parse_integer(u"12.0"), 12)

    def test_fraction_rejected(self):
        self.assertRaises(ValueError, convert.parse_integer, u"12.5")


class ValuesEqualTest(unittest.TestCase):
    def test_float_tolerance(self):
        self.assertTrue(convert.values_equal(1.0, 1.0 + 1e-12))
        self.assertFalse(convert.values_equal(1.0, 1.1))

    def test_none(self):
        self.assertTrue(convert.values_equal(None, None))
        self.assertFalse(convert.values_equal(None, 1.0))


if __name__ == "__main__":
    unittest.main()
