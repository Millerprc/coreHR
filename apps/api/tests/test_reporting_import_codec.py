# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import pytest
from io import BytesIO
from hris.core.errors import ApiError
from hris.modules.workforce.reporting_import_codec import read_rows, template_bytes
from hris.modules.workforce.organization_excel_codec import excel_library


def test_bilingual_csv_preserves_numbers():
    rows = read_rows('上级工号(manager_employee_number),下级工号,关系类型,生效日期,失效日期\n000001,000002,直属,2026-12-01,\n'.encode(), 'data.csv')
    assert rows[0][1]['manager_employee_number'] == '000001'


def test_template_xlsx_roundtrip():
    _, load = excel_library()
    book = load(BytesIO(template_bytes()))
    sheet = book['汇报关系导入']
    for index, value in enumerate(['000001', '000002', '虚线', '2026-12-01'], 1):
        sheet.cell(2, index, value)
    output = BytesIO()
    book.save(output)
    rows = read_rows(output.getvalue(), 'data.xlsx')
    assert rows[0][1]['subordinate_employee_number'] == '000002'


@pytest.mark.parametrize('content', [b'bad\n1', b'manager_employee_number,manager_employee_number\n1,2'])
def test_bad_headers(content):
    with pytest.raises(ApiError):
        read_rows(content, 'data.csv')


def test_formula_rejected():
    _, load = excel_library()
    book = load(BytesIO(template_bytes()))
    book['汇报关系导入']['A2'] = '=1+1'
    output = BytesIO()
    book.save(output)
    with pytest.raises(ApiError, match='公式'):
        read_rows(output.getvalue(), 'data.xlsx')


def test_too_many_rows():
    body = 'manager_employee_number,subordinate_employee_number,relation_type,effective_from\n' + '000001,000002,direct,2027-01-01\n' * 501
    with pytest.raises(ApiError, match='500'):
        read_rows(body.encode(), 'data.csv')
