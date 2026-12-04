# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""EXCEL-OPTIONS-20261201: download-time dropdowns, never a substitute for import validation."""
from typing import TYPE_CHECKING

from hris.core.errors import ApiError

if TYPE_CHECKING:
    from openpyxl.workbook.workbook import Workbook
    from openpyxl.worksheet.worksheet import Worksheet

MAX_OPTIONS = 10_000


def add_dropdowns(
    book: "Workbook", sheet: "Worksheet", options: dict[int, list[str]], *,
    allow_other_columns: set[int] | None = None,
    reference_labels: dict[int, dict[str, str]] | None = None,
) -> None:
    """Use named ranges instead of Excel's 255-character inline-list limit.

    Parent codes may refer to new rows in the same import, so those columns only
    suggest existing values. All values, including formula-looking codes, are text.
    """
    from openpyxl.utils import get_column_letter, quote_sheetname
    from openpyxl.workbook.defined_name import DefinedName
    from openpyxl.worksheet.datavalidation import DataValidation

    allow_other_columns = allow_other_columns or set()
    reference_labels = reference_labels or {}
    values_sheet = book.create_sheet("下拉选项")
    values_sheet.sheet_state = "hidden"
    reference = book.create_sheet("选项参考")
    reference.append(["字段", "编号／导入值", "名称"])
    for column in "ABC":
        reference.column_dimensions[column].width = 36
    reference.freeze_panes = "A2"
    reference.append(["下载时快照", "新增或停用资料后请重新下载", "导入时仍按实际生效日期校验"])
    reference_row = 2
    for target_column, raw_values in options.items():
        values = list(dict.fromkeys(str(value) for value in raw_values if value is not None and str(value)))
        if len(values) > MAX_OPTIONS:
            raise ApiError(status_code=422, code="TEMPLATE_OPTIONS_LIMIT",
                           message=f"模板单列选项超过{MAX_OPTIONS}条，请缩小资料范围后下载")
        label = str(sheet.cell(1, target_column).value or target_column)
        if not values:
            reference.append([label, "暂无可选资料，请先维护后重新下载", ""])
            reference_row += 1
            continue
        col = get_column_letter(target_column)
        for row, value in enumerate(values, 1):
            cell = values_sheet.cell(row, target_column, value)
            cell.data_type = "s"
            cell.number_format = "@"
            reference.append([label, value, reference_labels.get(target_column, {}).get(value, "")])
            reference_row += 1
            for column in range(1, 4):
                reference_cell = reference.cell(reference_row, column)
                reference_cell.data_type = "s"
                reference_cell.number_format = "@"
        name = f"ImportOptions_{len(book.defined_names) + 1}_{col}"
        book.defined_names.add(DefinedName(name, attr_text=f"{quote_sheetname(values_sheet.title)}!${col}$1:${col}${len(values)}"))
        validation = DataValidation(type="list", formula1=f"={name}", allow_blank=True)
        validation.showDropDown = False
        validation.showErrorMessage = target_column not in allow_other_columns
        validation.errorStyle = "stop"
        validation.errorTitle = "请选择有效选项"
        validation.error = "请选择下拉值；新增资料后请重新下载模板。"
        validation.showInputMessage = True
        validation.promptTitle = "下载时的可选资料"
        validation.prompt = "下拉使用编号，名称见选项参考；导入时重新校验。"
        sheet.add_data_validation(validation)
        validation.add(f"{col}2:{col}501")
        for row in range(2, 502):
            sheet.cell(row, target_column).number_format = "@"
