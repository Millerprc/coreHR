# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""IMPORT-HEADERS-20261130: bilingual templates preserve legacy header imports."""
from io import BytesIO

import pytest
from openpyxl import load_workbook

from hris.core.errors import ApiError
from hris.modules.workforce.organization_excel_codec import (
    BILINGUAL_HEADERS, HEADER_KEYS, HEADERS, read_rows, template_bytes,
)


def filled_template(headers):
    book = load_workbook(BytesIO(template_bytes()))
    sheet = book["部门导入"]
    for column, header in enumerate(headers, 1):
        sheet.cell(1, column, header)
    values = ("000001", "合成部门", "DEPT", "000000", "2026-11-30", "CN", "合成测试")
    for column, value in enumerate(values, 1):
        sheet.cell(2, column, value)
    output = BytesIO()
    book.save(output)
    book.close()
    return output.getvalue(), values


def test_template_displays_chinese_and_english_headers():
    book = load_workbook(BytesIO(template_bytes()), read_only=True)
    try:
        headers = tuple(cell.value for cell in next(book["部门导入"].iter_rows()))
        assert headers == BILINGUAL_HEADERS
        assert headers[1] == "部门名称(name)"
    finally:
        book.close()


@pytest.mark.parametrize("headers", [HEADERS, HEADER_KEYS, BILINGUAL_HEADERS,
    tuple(BILINGUAL_HEADERS[i] if i % 2 else HEADER_KEYS[i] for i in range(7))])
def test_import_normalizes_supported_headers(headers):
    content, values = filled_template(headers)
    assert read_rows(content) == [(2, dict(zip(HEADERS, values)))]


@pytest.mark.parametrize("headers", [
    ("错误(code)", *BILINGUAL_HEADERS[1:]),
    (BILINGUAL_HEADERS[1], BILINGUAL_HEADERS[0], *BILINGUAL_HEADERS[2:]),
    (BILINGUAL_HEADERS[1], *BILINGUAL_HEADERS[1:]),
])
def test_invalid_or_duplicate_headers_are_rejected(headers):
    content, _ = filled_template(headers)
    with pytest.raises(ApiError, match="表头"):
        read_rows(content)
