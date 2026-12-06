# -*- coding: utf-8 -*-
"""Unit conversion and value parsing for stair parameters.

Revit stores all length values internally in decimal feet, while Chinese
design practice (and this panel) works in millimetres. 1 ft = 304.8 mm
exactly (international foot), which is the same factor Revit's own
UnitUtils uses for the millimetre display unit.
"""

MM_PER_FOOT = 304.8
FEET_PER_MM = 1.0 / 304.8

# Display precision for lengths in the panel, in mm.
MM_DECIMALS = 1


def feet_to_mm(feet):
    """Convert an internal Revit length (feet) to millimetres."""
    if feet is None:
        return None
    return float(feet) * MM_PER_FOOT


def mm_to_feet(mm):
    """Convert millimetres to the internal Revit length unit (feet)."""
    if mm is None:
        return None
    return float(mm) * FEET_PER_MM


def round_mm(mm, decimals=MM_DECIMALS):
    """Round a millimetre value for display / write-back.

    Revit recalculates many stair values (actual riser height etc.), so
    writing back an unrounded float produces endless tiny diffs against
    the snapshot. Rounding to 0.1 mm keeps the panel diff stable.
    """
    if mm is None:
        return None
    return round(float(mm), decimals)


def format_mm(feet):
    """Format an internal feet value as a panel display string, e.g. '165.0'."""
    mm = feet_to_mm(feet)
    if mm is None:
        return u""
    return u"{0:.1f}".format(round_mm(mm))


def parse_length(text):
    """Parse user input for a length cell back into millimetres.

    Accepts '165', '165.0', '165mm', '165 mm', ' 165 MM '. Returns a float
    in mm. Raises ValueError for anything else so the panel can mark the
    cell invalid instead of writing garbage into the model.
    """
    if text is None:
        raise ValueError("empty length value")
    if isinstance(text, (int, float)):
        return float(text)
    cleaned = text.strip().lower()
    if cleaned.endswith(u"mm"):
        cleaned = cleaned[:-2].strip()
    elif cleaned.endswith(u"毫米"):
        cleaned = cleaned[:-2].strip()
    if not cleaned:
        raise ValueError("empty length value")
    try:
        return float(cleaned)
    except (TypeError, ValueError):
        raise ValueError("not a number: {0!r}".format(text))


def parse_double(text):
    """Parse a plain (unitless) double cell. Raises ValueError on bad input."""
    if isinstance(text, (int, float)):
        return float(text)
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("empty value")
    try:
        return float(cleaned)
    except (TypeError, ValueError):
        raise ValueError("not a number: {0!r}".format(text))


def parse_integer(text):
    """Parse an integer cell. Accepts '12' and '12.0', rejects '12.5'."""
    if isinstance(text, bool):
        raise ValueError("not an integer: {0!r}".format(text))
    if isinstance(text, int):
        return text
    if isinstance(text, float):
        if text == int(text):
            return int(text)
        raise ValueError("not an integer: {0!r}".format(text))
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("empty value")
    try:
        return int(cleaned)
    except (TypeError, ValueError):
        pass
    value = float(cleaned)  # may raise ValueError, which is what we want
    if value == int(value):
        return int(value)
    raise ValueError("not an integer: {0!r}".format(text))


def values_equal(old, new, tolerance=1e-9):
    """Float-aware equality used by the diff logic."""
    if old is None or new is None:
        return old is new
    if isinstance(old, float) or isinstance(new, float):
        try:
            return abs(float(old) - float(new)) <= tolerance
        except (TypeError, ValueError):
            return False
    return old == new
