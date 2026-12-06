# -*- coding: utf-8 -*-
"""Batch-number selected Revit elements into a text instance parameter.

Pick elements (or pre-select them), choose the target text parameter,
a prefix, a start number and a zero-padding width. Elements are numbered
in a stable order (category, level, element id - never pick order), the
planned values are checked against values already used elsewhere in the
model, and everything is written in one transaction that rolls back on
any failure.
"""

__title__ = "批量\n编号"
__author__ = "glad"
__doc__ = "为选中的构件按顺序批量写入编号 (实例文本参数)"

from Autodesk.Revit.DB import (
    FilteredElementCollector,
    StorageType,
    Transaction,
)
from Autodesk.Revit.UI.Selection import ObjectType

from pyrevit import forms, revit, script

logger = script.get_logger()
uidoc = revit.uidoc
doc = revit.doc


def _element_sort_key(element):
    """Return a stable, readable sort order independent of pick order."""
    category_name = ""
    level_name = ""
    if element.Category:
        category_name = element.Category.Name or ""
    try:
        level = doc.GetElement(element.LevelId)
        if level:
            level_name = level.Name or ""
    except Exception:
        pass
    return (category_name.lower(), level_name.lower(),
            element.Id.IntegerValue)


def _get_elements():
    selected_ids = list(uidoc.Selection.GetElementIds())
    if selected_ids:
        elements = [doc.GetElement(eid) for eid in selected_ids]
        elements = [element for element in elements if element is not None]
    else:
        try:
            references = uidoc.Selection.PickObjects(
                ObjectType.Element,
                u"选择需要编号的构件, 按 Esc 结束选择",
            )
        except Exception:
            return []
        elements = [doc.GetElement(reference.ElementId)
                    for reference in references]

    # Remove duplicate IDs and element types, then sort deterministically.
    unique = {}
    for element in elements:
        if element and not element.IsElementType:
            unique[element.Id.IntegerValue] = element
    return sorted(unique.values(), key=_element_sort_key)


def _ask_text(prompt, default):
    return forms.ask_for_string(default=default, prompt=prompt)


def _parameter_for(element, parameter_name):
    # LookupParameter uses the displayed parameter name and returns an
    # instance parameter on the element. The command intentionally does
    # not modify types.
    return element.LookupParameter(parameter_name)


def _validate_targets(elements, parameter_name):
    issues = []
    parameters = {}
    for element in elements:
        parameter = _parameter_for(element, parameter_name)
        element_id = element.Id.IntegerValue
        if parameter is None:
            issues.append(u"ID {0}: 找不到参数“{1}”".format(
                element_id, parameter_name))
        elif parameter.IsReadOnly:
            issues.append(u"ID {0}: 参数为只读".format(element_id))
        elif parameter.StorageType != StorageType.String:
            issues.append(u"ID {0}: 参数不是文本 (String) 类型".format(element_id))
        else:
            parameters[element_id] = parameter
    return parameters, issues


def _find_conflicts(elements, parameter_name, planned_values):
    """Find planned values already used by non-selected model instances."""
    selected_ids = set(element.Id.IntegerValue for element in elements)
    planned = set(planned_values)
    conflicts = []
    collector = FilteredElementCollector(doc).WhereElementIsNotElementType()
    for element in collector:
        element_id = element.Id.IntegerValue
        if element_id in selected_ids:
            continue
        parameter = _parameter_for(element, parameter_name)
        if (parameter and parameter.StorageType == StorageType.String
                and parameter.AsString() in planned):
            conflicts.append((parameter.AsString(), element_id))
    return conflicts


def main():
    elements = _get_elements()
    if not elements:
        forms.alert(u"没有可编号的模型构件。请先选择构件, 或在命令中完成选择。",
                    exitscript=True)

    parameter_name = _ask_text(
        u"输入要写入的实例文本参数名称 (例如 Mark)", u"Mark")
    if parameter_name is None or not parameter_name.strip():
        script.exit()
    parameter_name = parameter_name.strip()

    prefix = _ask_text(u"输入编号前缀 (可留空)", u"")
    if prefix is None:
        script.exit()

    start_text = _ask_text(u"输入起始序号 (正整数)", u"1")
    if start_text is None:
        script.exit()
    try:
        start_number = int(start_text)
        if start_number < 0:
            raise ValueError()
    except Exception:
        forms.alert(u"起始序号必须是大于或等于 0 的整数。", exitscript=True)

    width_text = _ask_text(u"输入序号最少位数 (例如 3 得到 001)", u"3")
    if width_text is None:
        script.exit()
    try:
        width = int(width_text)
        if width < 1 or width > 12:
            raise ValueError()
    except Exception:
        forms.alert(u"位数必须是 1 到 12 之间的整数。", exitscript=True)

    values = [prefix + str(start_number + index).zfill(width)
              for index in range(len(elements))]

    parameters, issues = _validate_targets(elements, parameter_name)
    if issues:
        message = u"目标参数校验未通过, 未修改任何构件:\n\n" + u"\n".join(issues[:20])
        if len(issues) > 20:
            message += u"\n……以及另外 {0} 项".format(len(issues) - 20)
        forms.alert(message, exitscript=True)

    conflicts = _find_conflicts(elements, parameter_name, values)
    if conflicts:
        details = [u"{0} (元素 ID {1})".format(value, element_id)
                   for value, element_id in conflicts[:20]]
        message = (u"以下编号已被未选中的构件使用。为避免重复, 操作已取消:\n\n"
                   + u"\n".join(details))
        if len(conflicts) > 20:
            message += u"\n……以及另外 {0} 项".format(len(conflicts) - 20)
        forms.alert(message, exitscript=True)

    preview_count = min(5, len(elements))
    preview = u"\n".join(
        u"ID {0} -> {1}".format(elements[index].Id.IntegerValue, values[index])
        for index in range(preview_count))
    if len(elements) > preview_count:
        preview += u"\n……"

    confirmation = (
        u"将按类别、标高和元素 ID 排序, 为 {0} 个构件写入实例参数“{1}”。\n\n"
        u"编号示例:\n{2}\n\n是否继续?"
    ).format(len(elements), parameter_name, preview)

    if not forms.alert(confirmation, yes=True, no=True, title=u"确认批量编号"):
        script.exit()

    transaction = Transaction(doc, u"pyRevit 批量构件编号")
    changed = 0
    try:
        transaction.Start()
        for element, value in zip(elements, values):
            if not parameters[element.Id.IntegerValue].Set(value):
                raise Exception(u"元素 ID {0} 写入失败".format(
                    element.Id.IntegerValue))
            changed += 1
        transaction.Commit()
    except Exception as error:
        if transaction.HasStarted() and not transaction.HasEnded():
            transaction.RollBack()
        logger.exception(u"批量编号失败")
        forms.alert(u"编号失败, 已回滚本次修改。\n\n{0}".format(error),
                    exitscript=True)

    forms.alert(
        u"批量编号完成: 成功更新 {0} 个构件的“{1}”参数。".format(
            changed, parameter_name),
        title=u"完成",
    )


main()
