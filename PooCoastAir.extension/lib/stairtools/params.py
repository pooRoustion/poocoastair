# -*- coding: utf-8 -*-
"""Parameter snapshot, diff and validation logic for the stair panel.

A *snapshot* is a plain dict keyed by ``(type_key, parameter_name)`` where
``type_key`` identifies one family type (the panel uses the ElementId as a
string, tests can use anything hashable) and the value is a record dict::

    {
        "category":   u"楼梯",
        "family":     u"组装楼梯",
        "type_name":  u"190mm 最大踢面 280mm 踏板",
        "storage":    "Double",          # Revit StorageType name
        "read_only":  False,
        "is_length":  True,              # Double that is a length (mm display)
        "value":      0.6233...,         # raw internal value (feet for lengths)
    }

The panel takes a snapshot when it loads, stages user edits into a second
snapshot, and ``diff_snapshots`` produces exactly the list of changes the
single apply-transaction has to write.
"""

from stairtools import convert

# Parameters a stair designer reaches for first. Matched against both the
# Chinese UI name and the English API name; anything not listed here still
# shows up in the panel, just sorted after the common ones.
COMMON_PARAMETERS = [
    u"最大踢面高度", "Maximum Riser Height",
    u"最小踏面宽度", "Minimum Tread Depth",
    u"实际踢面高度", "Actual Riser Height",
    u"实际踏面深度", "Actual Tread Depth",
    u"梯段最小宽度", "Minimum Width",
    u"实际梯段宽度", "Actual Run Width",
    u"最大踏步数", "Maximum Steps per Run",
    u"最小踏步数", "Minimum Steps per Run",
    u"所需踏步数", "Desired Number of Risers",
    u"平台深度", "Landing Depth",
    u"字符串高度", "Stringer Height",
    u"扶手高度", "Handrail Height",
]

# StorageTypes the panel never lets the user edit.
LOCKED_STORAGE_TYPES = ("ElementId", "None")

# Comfort rule of thumb (Blondel): 2h + b should sit in 600-630 mm for
# comfortable stairs. This is guidance, not a code hard limit, so it only
# ever produces a *warning*, never blocks an apply.
COMFORT_MIN_MM = 600.0
COMFORT_MAX_MM = 630.0

RISER_PARAM_NAMES = (u"最大踢面高度", "Maximum Riser Height",
                     u"实际踢面高度", "Actual Riser Height")
TREAD_PARAM_NAMES = (u"最小踏面宽度", "Minimum Tread Depth",
                     u"实际踏面深度", "Actual Tread Depth")


def is_editable(record):
    """A cell is editable unless the parameter is read-only in Revit or
    its storage type cannot be typed into a grid (ElementId / None)."""
    if record is None:
        return False
    if record.get("read_only"):
        return False
    if record.get("storage") in LOCKED_STORAGE_TYPES:
        return False
    return True


def sort_parameter_names(names):
    """Common stair parameters first (in COMMON_PARAMETERS order), the
    rest alphabetically. Stable and case-insensitive for English names."""
    def key(name):
        for index, common in enumerate(COMMON_PARAMETERS):
            if name == common:
                return (0, index, u"")
        return (1, 0, name.lower())
    return sorted(names, key=key)


def union_parameter_names(records):
    """Ordered union of parameter names across a list of records."""
    seen = []
    for record in records:
        name = record.get("parameter")
        if name and name not in seen:
            seen.append(name)
    return sort_parameter_names(seen)


def make_snapshot(records):
    """Build a snapshot dict from an iterable of record dicts.

    Each record must carry ``type_key`` and ``parameter`` plus the fields
    described in the module docstring. Values are copied, so later edits
    to the source records do not mutate the snapshot.
    """
    snapshot = {}
    for record in records:
        key = (record["type_key"], record["parameter"])
        snapshot[key] = dict(record)
    return snapshot


def display_value(record):
    """Render a record's raw value the way the grid shows it."""
    value = record.get("value")
    if value is None:
        return u""
    storage = record.get("storage")
    if storage == "Double" and record.get("is_length"):
        return convert.format_mm(value)
    if storage == "Double":
        return u"{0:g}".format(value)
    if storage == "Integer":
        return u"{0:d}".format(value)
    if storage == "ElementId":
        return u"<{0}>".format(value)
    return u"{0}".format(value)


def parse_cell(record, text):
    """Convert edited cell text back to a raw internal value.

    Length doubles go mm -> feet, plain doubles and integers are parsed
    numerically, strings pass through. Raises ValueError on bad input.
    """
    storage = record.get("storage")
    if storage == "Double":
        if record.get("is_length"):
            return convert.mm_to_feet(convert.parse_length(text))
        return convert.parse_double(text)
    if storage == "Integer":
        return convert.parse_integer(text)
    if storage == "String":
        return text if text is not None else u""
    raise ValueError("storage type is not editable: {0}".format(storage))


def diff_snapshots(original, edited):
    """Return the staged changes between two snapshots.

    Result: list of dicts with type_key, parameter, old record and new raw
    value, sorted by type then parameter for a deterministic apply order.
    Length doubles are compared in rounded mm so a cell the user merely
    re-typed with the same value does not count as a change.
    """
    changes = []
    for key in sorted(edited.keys(), key=lambda k: (u"{0}".format(k[0]), k[1])):
        new_record = edited[key]
        old_record = original.get(key)
        if old_record is None:
            continue  # parameter appeared after load; panel reloads instead
        if not is_editable(old_record):
            continue
        old_value = old_record.get("value")
        new_value = new_record.get("value")
        if old_record.get("storage") == "Double" and old_record.get("is_length"):
            same = convert.values_equal(
                convert.round_mm(convert.feet_to_mm(old_value)),
                convert.round_mm(convert.feet_to_mm(new_value)))
        else:
            same = convert.values_equal(old_value, new_value)
        if not same:
            changes.append({
                "type_key": key[0],
                "parameter": key[1],
                "old": old_record,
                "new_value": new_value,
            })
    return changes


def comfort_warning(riser_mm, tread_mm):
    """Soft warning when 2h + b leaves the 600-630 mm comfort band.

    Returns a message string, or None when inside the band (or when one
    of the inputs is missing). Never an error: plenty of existing stairs
    legitimately sit outside the band.
    """
    if riser_mm is None or tread_mm is None:
        return None
    total = 2.0 * float(riser_mm) + float(tread_mm)
    if total < COMFORT_MIN_MM or total > COMFORT_MAX_MM:
        return (u"舒适度提示: 2h+b = {0:.0f}mm, 不在常用舒适范围 "
                u"600-630mm 内 (h={1:.0f}, b={2:.0f})").format(
                    total, float(riser_mm), float(tread_mm))
    return None


def validate_change(change):
    """Validate one staged change.

    Returns ``(errors, warnings)`` - two lists of strings. An empty errors
    list means the change may be applied. Checks are intentionally generic
    (driven by storage type and whether the value is a length) plus the
    riser/tread comfort pairing when both values are known for the type.
    """
    errors = []
    warnings = []
    record = change["old"]
    new_value = change["new_value"]
    name = change["parameter"]
    if not is_editable(record):
        errors.append(u"{0}: 参数只读或类型不可编辑".format(name))
        return errors, warnings
    if record.get("storage") == "Double" and record.get("is_length"):
        mm = convert.feet_to_mm(new_value)
        if mm is None or mm <= 0:
            errors.append(u"{0}: 长度必须为正数 (当前 {1})".format(name, mm))
        elif mm < 10.0:
            warnings.append(u"{0}: {1:.1f}mm 异常小, 请确认单位".format(name, mm))
        elif mm > 10000.0:
            warnings.append(u"{0}: {1:.1f}mm 异常大, 请确认单位".format(name, mm))
    elif record.get("storage") == "Double":
        if new_value is not None and new_value < 0:
            warnings.append(u"{0}: 负数 {1:g}, 请确认".format(name, new_value))
    elif record.get("storage") == "Integer":
        if new_value is not None and new_value < 0:
            errors.append(u"{0}: 不能为负数".format(name))
    return errors, warnings


def validate_type_changes(changes_for_one_type, snapshot):
    """Cross-parameter checks for all staged changes of a single type.

    Currently: when both a riser height and a tread depth are staged (or
    one is staged and the other is read from the snapshot), run the
    2h+b comfort check. Returns a list of warning strings.
    """
    warnings = []
    staged = {}
    for change in changes_for_one_type:
        staged[change["parameter"]] = change["new_value"]

    def effective_mm(names):
        for name in names:
            if name in staged:
                record = None
                for change in changes_for_one_type:
                    if change["parameter"] == name:
                        record = change["old"]
                if record is not None and record.get("is_length"):
                    return convert.feet_to_mm(staged[name])
                return staged[name]
        for name in names:
            for key, record in snapshot.items():
                if key[1] == name and record.get("is_length"):
                    return convert.feet_to_mm(record.get("value"))
        return None

    riser = effective_mm(RISER_PARAM_NAMES)
    tread = effective_mm(TREAD_PARAM_NAMES)
    warning = comfort_warning(riser, tread)
    if warning:
        warnings.append(warning)
    return warnings
