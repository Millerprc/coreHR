# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""EXCEL-OPTIONS-20261201: synthetic templates, no business writes."""
from io import BytesIO
import pytest
from openpyxl import load_workbook
from hris.core.errors import ApiError
from hris.modules.platform.import_excel import template_bytes, excel_to_csv
from hris.modules.platform.import_service import _TEMPLATES


@pytest.mark.parametrize('kind', list(_TEMPLATES))
def test_all_templates_roundtrip(kind):
    columns, _ = _TEMPLATES[kind]
    content = template_bytes(columns, {})
    book = load_workbook(BytesIO(content))
    sheet = book['数据导入']
    sheet.cell(2, 1, '000001')
    sheet.cell(2, 2, 'sample')
    output = BytesIO()
    book.save(output)
    book.close()
    text = excel_to_csv(output.getvalue(), columns)
    assert '来源记录ID(source_record_id)' in text
    assert '000001,sample' in text


def test_dynamic_dropdown_and_formula_rejection():
    content = template_bytes(['organization_type_code'], {'organization_type_code': ['Corp001', 'BU']})
    book = load_workbook(BytesIO(content))
    sheet = book['数据导入']
    assert len(sheet.data_validations.dataValidation) == 1
    assert sheet.data_validations.dataValidation[0].sqref == 'B2:B501'
    sheet.cell(2, 1, '=1+1')
    output = BytesIO()
    book.save(output)
    book.close()
    with pytest.raises(ApiError):
        excel_to_csv(output.getvalue(), ['organization_type_code'])


def test_invalid_binary():
    with pytest.raises(ApiError):
        excel_to_csv(b'invalid', ['code'])


@pytest.mark.parametrize('kind,key', [('job_version', 'job_code'), ('job_dimension_version', 'dimension_code'), ('organization_version', 'organization_code')])
def test_version_targets_allow_inactive_or_future_manual_code(kind, key):
    book = load_workbook(BytesIO(template_bytes([key, 'status'], {key: ['CURRENT'], 'status': ['active', 'inactive']}, kind)))
    rules = book['数据导入'].data_validations.dataValidation
    assert rules[0].showErrorMessage is False
    assert rules[1].showErrorMessage is True
    book.close()
