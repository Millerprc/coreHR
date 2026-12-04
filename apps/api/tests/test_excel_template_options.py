# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""EXCEL-OPTIONS-20261201: downloadable references remain text and survive a file round trip."""
from io import BytesIO

import pytest
from openpyxl import Workbook, load_workbook

from hris.core.errors import ApiError
from hris.shared.excel_templates import add_dropdowns, MAX_OPTIONS
from hris.modules.workforce.organization_excel_codec import template_bytes, read_rows
from hris.modules.workforce.reporting_import_codec import template_bytes as reporting_template


def test_department_dropdowns_and_manual_new_parent_round_trip():
    book = load_workbook(BytesIO(template_bytes({'DEPT': '部门'}, {'000001': '集团'})))
    sheet = book['部门导入']
    validation = list(sheet.data_validations.dataValidation)
    assert str(validation[0].sqref) == 'C2:C501'
    assert validation[0].showErrorMessage is True
    assert validation[1].showErrorMessage is False
    assert validation[0].showDropDown is False
    assert book['下拉选项'].sheet_state == 'hidden'
    for column, value in enumerate(['000002', '新部门', 'DEPT', 'NEW_PARENT', '2026-12-01', 'CN', '初始化'], 1):
        sheet.cell(2, column, value)
    output = BytesIO()
    book.save(output)
    rows = read_rows(output.getvalue())
    assert rows[0][1]['上级部门编号'] == 'NEW_PARENT'
    assert len(rows) == 1  # Reference sheets are not data rows.


def test_long_list_leading_zero_and_formula_looking_values_are_literal():
    book = Workbook()
    sheet = book.active
    sheet.append(['工号'])
    values = ['000001', '=1+1', '+cmd', '@SUM(A1)', *[f'CODE{i}' for i in range(100)]]
    add_dropdowns(book, sheet, {1: values}, reference_labels={1: {'000001': '=HYPERLINK("https://invalid.test")'}})
    output = BytesIO()
    book.save(output)
    loaded = load_workbook(BytesIO(output.getvalue()))
    assert loaded['下拉选项']['A1'].value == '000001'
    assert loaded['下拉选项']['A2'].data_type == 's'
    assert loaded['选项参考']['C3'].data_type == 's'
    validation = list(loaded.active.data_validations.dataValidation)[0]
    assert len(validation.formula1) < 255
    assert validation.formula1[1:] in loaded.defined_names
    assert loaded.active['A2'].number_format == '@'


def test_reporting_has_relation_and_authorized_people_options():
    book = load_workbook(BytesIO(reporting_template({'000001': '合成人员'})))
    assert len(book['汇报关系导入'].data_validations.dataValidation) == 3
    assert book['下拉选项']['A1'].value == '000001'
    assert book['下拉选项']['C1'].value == '直属'


def test_empty_options_do_not_create_broken_named_ranges():
    book = load_workbook(BytesIO(reporting_template()))
    assert len(book['汇报关系导入'].data_validations.dataValidation) == 1
    assert '暂无可选资料' in book['选项参考']['B3'].value


def test_option_limit_is_explicit_not_silent_truncation():
    book = Workbook()
    with pytest.raises(ApiError, match='超过'):
        add_dropdowns(book, book.active, {1: [str(i) for i in range(MAX_OPTIONS + 1)]})
