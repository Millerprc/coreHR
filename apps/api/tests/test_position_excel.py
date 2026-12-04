# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""EXCEL-OPTIONS-20261201: workbooks round-trip through the existing JSON import transport."""
from io import BytesIO
import pytest
from openpyxl import load_workbook
from hris.core.errors import ApiError
from hris.modules.workforce.position_excel import template_bytes, xlsx_to_csv


def test_job_template_options_and_roundtrip():
    book = load_workbook(BytesIO(template_bytes('jobs', None, [('DUTY', '001', '专家'), ('SUBCATEGORY', 'S1', '算法')])) )
    sheet = book['导入数据']
    assert any(str(v.sqref) == 'C2:C501' for v in sheet.data_validations.dataValidation)
    for col, value in enumerate(['J1', '专家职位', '001', 'S1', '[]', 'active', '2026-12-01', '初始化'], 1):
        sheet.cell(2, col, value)
    output = BytesIO(); book.save(output); book.close()
    csv = xlsx_to_csv(output.getvalue())
    assert 'J1,专家职位,001,S1,[],active,2026-12-01,初始化,' in csv
    assert '职务编号(duty_code)' in csv


def test_dimension_parent_options():
    book = load_workbook(BytesIO(template_bytes('job-dimensions', 'CATEGORY', [('FAMILY', 'F1', '集团'), ('DUTY', 'D1', '经理')])))
    checks = book['导入数据'].data_validations.dataValidation
    assert any(str(v.sqref) == 'E2:E501' for v in checks)
    assert any(str(v.sqref) == 'A2:A501' for v in checks)
    book.close()


def test_formula_rejected():
    book = load_workbook(BytesIO(template_bytes('jobs', None, [])))
    book['导入数据']['A2'] = '=1+1'
    output = BytesIO(); book.save(output); book.close()
    with pytest.raises(ApiError, match='公式'):
        xlsx_to_csv(output.getvalue())


def test_invalid_type_and_file_rejected():
    with pytest.raises(ApiError):
        template_bytes('job-dimensions', 'UNKNOWN', [])
    with pytest.raises(ApiError):
        xlsx_to_csv(b'not excel')
