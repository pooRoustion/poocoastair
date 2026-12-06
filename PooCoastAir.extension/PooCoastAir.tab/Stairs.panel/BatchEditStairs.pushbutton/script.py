# -*- coding: utf-8 -*-
"""楼梯族参数批量编辑面板.

Collects every stair-related family/system type in the active document
(楼梯 / 梯段 / 平台 / 梯梁支撑) and shows all of their parameters in one
editable grid, so a dozen stair types can be reviewed and edited in a
single pass instead of opening each family in the Family Editor or
hunting through Type Properties one type at a time.

Edits are staged in memory. Nothing touches the model until 应用 is
pressed, and then every staged change is written inside ONE transaction
named 「批量修改楼梯族参数」 - a single Ctrl+Z undoes the whole batch.
"""

__title__ = "楼梯参数\n批量编辑"
__author__ = "glad"
__doc__ = "在一个面板里批量查看 / 修改项目中全部楼梯族类型的参数"

import os
import sys

# pyRevit adds the extension's lib folder to sys.path automatically, but be
# explicit so the button also works when the extension is loaded from a
# network share with a custom lib path.
LIB_DIR = os.path.join(os.path.dirname(__file__), u"..", u"..", u"..", u"lib")
LIB_DIR = os.path.normpath(LIB_DIR)
if LIB_DIR not in sys.path:
    sys.path.append(LIB_DIR)

from Autodesk.Revit.DB import (  # noqa: E402
    BuiltInCategory,
    ElementId,
    FilteredElementCollector,
    StorageType,
    Transaction,
)

from pyrevit import forms, revit, script  # noqa: E402

from stairtools import convert, csvio, params  # noqa: E402

logger = script.get_logger()
output = script.get_output()
doc = revit.doc

TRANSACTION_NAME = u"批量修改楼梯族参数"

# Category availability differs between Revit versions (some stair
# sub-categories only exist from 2022+), so every lookup is guarded and a
# missing category is skipped, never fatal.
STAIR_CATEGORY_NAMES = [
    "OST_Stairs",          # 楼梯 (system family types)
    "OST_StairsRuns",      # 梯段
    "OST_StairsLandings",  # 平台
    "OST_StairsSupports",  # 支撑 / 梯梁
]


def collect_stair_types(document):
    """Return all ElementTypes in the stair categories of the document."""
    types_by_id = {}
    for name in STAIR_CATEGORY_NAMES:
        try:
            category = getattr(BuiltInCategory, name)
        except Exception:
            logger.debug("category not available in this Revit: %s", name)
            continue
        try:
            collector = (FilteredElementCollector(document)
                         .OfCategory(category)
                         .WhereElementIsElementType())
            for element_type in collector:
                types_by_id[element_type.Id.IntegerValue] = element_type
        except Exception:
            logger.exception("failed collecting category %s", name)
    return [types_by_id[key] for key in sorted(types_by_id.keys())]


def _is_length_parameter(parameter):
    """True when a Double parameter is a length (shown / edited in mm)."""
    if parameter.StorageType != StorageType.Double:
        return False
    try:
        # ParameterType.Length exists on Definition in 2021-2025; guard it
        # because newer API builds moved to Forge type ids.
        return u"{0}".format(parameter.Definition.ParameterType) == "Length"
    except Exception:
        return False


def _raw_value(parameter):
    storage = parameter.StorageType
    if storage == StorageType.Double:
        return parameter.AsDouble()
    if storage == StorageType.Integer:
        return parameter.AsInteger()
    if storage == StorageType.String:
        return parameter.AsString() or u""
    if storage == StorageType.ElementId:
        value = parameter.AsElementId()
        return value.IntegerValue if value else ElementId.InvalidElementId.IntegerValue
    return None


def build_records(document):
    """Snapshot records for every parameter of every stair type."""
    records = []
    for element_type in collect_stair_types(document):
        family_name = u""
        try:
            family_name = element_type.FamilyName or u""
        except Exception:
            pass
        category_name = u""
        if element_type.Category:
            category_name = element_type.Category.Name or u""
        for parameter in element_type.Parameters:
            records.append({
                "type_key": u"{0}".format(element_type.Id.IntegerValue),
                "parameter": parameter.Definition.Name,
                "category": category_name,
                "family": family_name,
                "type_name": element_type.Name or u"",
                "storage": u"{0}".format(parameter.StorageType),
                "read_only": bool(parameter.IsReadOnly),
                "is_length": _is_length_parameter(parameter),
                "value": _raw_value(parameter),
            })
    return records


class GridRow(object):
    """One grid row: a single parameter of a single type."""

    def __init__(self, key, record):
        self.key = key                      # (type_key, parameter name)
        self.Category = record.get("category") or u""
        self.Family = record.get("family") or u""
        self.TypeName = record.get("type_name") or u""
        self.Parameter = record.get("parameter") or u""
        self.Unit = u"mm" if record.get("is_length") else u""
        self.Value = params.display_value(record)
        self.OriginalValue = self.Value
        self.State = u"" if params.is_editable(record) else u"只读"

    @property
    def changed(self):
        return self.Value != self.OriginalValue

    def refresh_state(self):
        if self.State == u"只读":
            return
        self.State = u"已修改" if self.changed else u""


class StairPanel(forms.WPFWindow):
    def __init__(self, records):
        forms.WPFWindow.__init__(self, script.get_bundle_file("panel.xaml"))
        self.original = params.make_snapshot(records)
        self.rows = [GridRow(key, self.original[key])
                     for key in sorted(self.original.keys(),
                                       key=lambda k: (self.original[k].get("category") or u"",
                                                      self.original[k].get("family") or u"",
                                                      self.original[k].get("type_name") or u"",
                                                      k[1]))]
        self._wire_events()
        self._fill_category_filter()
        self._refresh_grid()
        self._update_status()

    # -- wiring ---------------------------------------------------------
    def _wire_events(self):
        self.search_box.TextChanged += self._on_filter_changed
        self.category_filter.SelectionChanged += self._on_filter_changed
        self.only_changed.Checked += self._on_filter_changed
        self.only_changed.Unchecked += self._on_filter_changed
        self.grid.CellEditEnding += self._on_cell_edit_ending
        self.refresh_btn.Click += self._on_refresh
        self.export_btn.Click += self._on_export
        self.import_btn.Click += self._on_import
        self.reset_btn.Click += self._on_reset
        self.apply_btn.Click += self._on_apply
        self.close_btn.Click += lambda s, e: self.Close()

    def _fill_category_filter(self):
        categories = sorted(set(r.Category for r in self.rows if r.Category))
        self.category_filter.Items.Add(u"全部类别")
        for category in categories:
            self.category_filter.Items.Add(category)
        self.category_filter.SelectedIndex = 0

    # -- filtering / status ----------------------------------------------
    def _visible_rows(self):
        needle = (self.search_box.Text or u"").strip().lower()
        category = self.category_filter.SelectedItem
        only_changed = bool(self.only_changed.IsChecked)
        visible = []
        for row in self.rows:
            if only_changed and not row.changed:
                continue
            if category and category != u"全部类别" and row.Category != category:
                continue
            if needle:
                haystack = u" ".join([row.Category, row.Family, row.TypeName,
                                      row.Parameter]).lower()
                if needle not in haystack:
                    continue
            visible.append(row)
        return visible

    def _refresh_grid(self):
        self.grid.ItemsSource = self._visible_rows()
        type_count = len(set(r.key[0] for r in self.rows))
        self.summary_text.Text = u"共 {0} 个类型 / {1} 个参数".format(
            type_count, len(self.rows))

    def _changed_rows(self):
        return [r for r in self.rows if r.changed]

    def _update_status(self):
        changed = self._changed_rows()
        self.status_text.Text = u"已修改 {0} 项".format(len(changed))
        warnings = []
        by_type = {}
        for row in changed:
            by_type.setdefault(row.key[0], []).append(row)
        for type_key, type_rows in by_type.items():
            staged = []
            for row in type_rows:
                record = self.original[row.key]
                try:
                    value = params.parse_cell(record, row.Value)
                except ValueError:
                    continue
                staged.append({"type_key": type_key,
                               "parameter": row.Parameter,
                               "old": record, "new_value": value})
            warnings.extend(params.validate_type_changes(staged, self.original))
        if warnings:
            self.warning_box.Text = u"\n".join(warnings)
        else:
            self.warning_box.Text = (u"提示: 长度按 mm 显示与输入; "
                                     u"灰色/只读参数不能修改。")

    def _on_filter_changed(self, sender, args):
        self._refresh_grid()

    def _on_cell_edit_ending(self, sender, args):
        # The binding updates Value after this event; defer the refresh.
        try:
            self.Dispatcher.BeginInvoke(lambda: self._after_edit())
        except Exception:
            self._after_edit()

    def _after_edit(self):
        for row in self.rows:
            row.refresh_state()
        self._update_status()
        if self.only_changed.IsChecked:
            self._refresh_grid()

    # -- snapshot helpers --------------------------------------------------
    def _edited_snapshot(self):
        """Apply staged cell texts onto a copy of the original snapshot.

        Returns (edited_snapshot, parse_errors)."""
        edited = dict((k, dict(v)) for k, v in self.original.items())
        errors = []
        for row in self._changed_rows():
            record = edited[row.key]
            try:
                record["value"] = params.parse_cell(record, row.Value)
            except ValueError as error:
                errors.append(u"{0} / {1}: {2}".format(
                    row.TypeName, row.Parameter, error))
        return edited, errors

    # -- actions -----------------------------------------------------------
    def _on_refresh(self, sender, args):
        if self._changed_rows() and not forms.alert(
                u"刷新将放弃当前未应用的修改, 继续?", yes=True, no=True):
            return
        records = build_records(doc)
        self.original = params.make_snapshot(records)
        self.rows = [GridRow(key, self.original[key])
                     for key in self.original.keys()]
        self._refresh_grid()
        self._update_status()

    def _on_reset(self, sender, args):
        for row in self.rows:
            row.Value = row.OriginalValue
            row.refresh_state()
        self._refresh_grid()
        self._update_status()

    def _on_export(self, sender, args):
        path = forms.save_file(file_ext="csv",
                               default_name=u"stair-parameters.csv")
        if not path:
            return
        edited, errors = self._edited_snapshot()
        if errors:
            forms.alert(u"有单元格无法解析, 已按原值导出:\n\n" + u"\n".join(errors[:10]))
            edited = self.original
        csvio.write_csv_file(edited, path)
        self.status_text.Text = u"已导出: {0}".format(path)

    def _on_import(self, sender, args):
        path = forms.pick_file(file_ext="csv", multi_file=False,
                               title=u"选择要导入的 CSV")
        if not path:
            return
        try:
            rows = csvio.read_csv_file(path)
        except Exception as error:
            forms.alert(u"CSV 读取失败:\n{0}".format(error), exitscript=False)
            return
        edited, applied, skipped = csvio.apply_import(self.original, rows)
        applied_keys = set(csvio.match_key(dict(
            [("family", a[0]), ("type_name", a[1]), ("parameter", a[2])]))
            for a in applied)
        for row in self.rows:
            record = self.original[row.key]
            mkey = (record.get("family") or u"",
                    record.get("type_name") or u"",
                    record.get("parameter") or u"")
            if mkey in applied_keys:
                row.Value = params.display_value(edited[row.key])
                row.refresh_state()
        self._refresh_grid()
        self._update_status()
        message = u"导入完成: 回写 {0} 项到面板 (尚未应用到模型)".format(len(applied))
        if skipped:
            message += u"\n跳过 {0} 行, 例如: {1}".format(
                len(skipped), skipped[0][1])
        self.status_text.Text = message

    def _on_apply(self, sender, args):
        edited, errors = self._edited_snapshot()
        if errors:
            forms.alert(u"以下单元格无法解析, 未修改模型:\n\n"
                        + u"\n".join(errors[:15]), exitscript=False)
            return
        changes = params.diff_snapshots(self.original, edited)
        if not changes:
            forms.alert(u"没有需要应用的修改。", exitscript=False)
            return
        all_errors = []
        all_warnings = []
        for change in changes:
            errs, warns = params.validate_change(change)
            all_errors.extend(errs)
            all_warnings.extend(warns)
        if all_errors:
            forms.alert(u"校验未通过, 未修改模型:\n\n"
                        + u"\n".join(all_errors[:15]), exitscript=False)
            return
        if all_warnings and not forms.alert(
                u"\n".join(all_warnings[:10])
                + u"\n\n仍要应用这 {0} 项修改?".format(len(changes)),
                yes=True, no=True, title=u"确认应用"):
            return
        failures = apply_changes(doc, changes)
        if failures:
            forms.alert(u"应用失败, 本次修改已全部回滚:\n\n"
                        + u"\n".join(failures[:15]), exitscript=False)
            return
        forms.alert(u"已应用 {0} 项修改 (一个事务, 可一次 Ctrl+Z 撤销)。"
                    .format(len(changes)), exitscript=False)
        self.Close()


def apply_changes(document, changes):
    """Write all changes in one transaction.

    Returns a list of per-type failure strings; empty means success. Any
    failure rolls the whole transaction back so the model never ends up
    half-edited.
    """
    failures = []
    transaction = Transaction(document, TRANSACTION_NAME)
    try:
        transaction.Start()
        for change in changes:
            element_id = ElementId(int(change["type_key"]))
            element_type = document.GetElement(element_id)
            if element_type is None:
                failures.append(u"类型 {0} 已不存在".format(change["type_key"]))
                continue
            parameter = element_type.LookupParameter(change["parameter"])
            if parameter is None or parameter.IsReadOnly:
                failures.append(u"{0} / {1}: 参数不存在或只读".format(
                    element_type.Name, change["parameter"]))
                continue
            if not _set_parameter(parameter, change["new_value"]):
                failures.append(u"{0} / {1}: 写入失败".format(
                    element_type.Name, change["parameter"]))
        if failures:
            transaction.RollBack()
        else:
            transaction.Commit()
    except Exception as error:
        logger.exception("apply failed")
        if transaction.HasStarted() and not transaction.HasEnded():
            transaction.RollBack()
        failures.append(u"{0}".format(error))
    return failures


def _set_parameter(parameter, value):
    storage = parameter.StorageType
    if storage == StorageType.Double:
        return parameter.Set(float(value))
    if storage == StorageType.Integer:
        return parameter.Set(int(value))
    if storage == StorageType.String:
        return parameter.Set(u"{0}".format(value))
    return False


def main():
    records = build_records(doc)
    if not records:
        forms.alert(u"当前项目中没有找到楼梯相关族类型 "
                    u"(楼梯 / 梯段 / 平台 / 支撑)。", exitscript=True)
    panel = StairPanel(records)
    panel.ShowDialog()


main()
