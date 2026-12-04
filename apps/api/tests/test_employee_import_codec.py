# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import csv
from io import StringIO

import pytest

from hris.core.errors import ApiError
from hris.modules.workforce.employee_import_codec import HEADERS, MAX_FILE, read_rows, template_bytes


def source(headers=None, values=None, *, count=1, encoding="utf-8-sig"):
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(headers or [f"{label}({key})" for label, key in HEADERS])
    row = {"employee_number": "000123", "legal_name": "合成测试", "organization": "ORG-TEST",
           "job": "JOB-TEST", "legal_entity": "LE-TEST", "employee_type": "正式员工",
           "employment_status": "在职", "hire_date": "2026/1/2", "effective_from": "2026/1/2",
           "is_primary": "是", "operation": "员工初始化", "change_type": "员工初始化",
           "gender_code": "女", "level": "-", "grade": "-", "nickname": "Test Nick"} | (values or {})
    for _ in range(count):
        writer.writerow([row.get(key, "") for _, key in HEADERS])
    return output.getvalue().encode(encoding)


@pytest.mark.parametrize("headers", [None, [x[0] for x in HEADERS], [x[1] for x in HEADERS]])
def test_bilingual_chinese_english_headers_and_values(headers):
    number, row = read_rows(source(headers))[0]
    assert number == 2
    assert row["employee_number"] == "000123"
    assert row["hire_date"] == "2026-01-02"
    assert row["gender_code"] == "F"
    assert row["employment_status"] == "active"
    assert row["is_primary"] == "true"
    assert row["operation"] == "initialize"
    assert row["nickname"] == "Test Nick"
    assert row["level"] == row["grade"] == ""


def test_gb18030_and_quoted_comma_newline_preserved():
    rows = read_rows(source(values={"notes": '说明,含"引号"\n换行'}, encoding="gb18030"))
    assert rows[0][1]["notes"] == '说明,含"引号"\n换行'


def test_bad_values_preserved_for_row_errors_not_silently_corrected():
    row = read_rows(source(values={"employee_number": "0000001", "hire_date": "2026/2/30", "operation": "调岗"}))[0][1]
    assert row["employee_number"] == "0000001"
    assert row["hire_date"] == "2026/2/30"
    assert row["operation"] == "调岗"


@pytest.mark.parametrize("content,match", [
    (b"", "非空"), (b"x" * (MAX_FILE + 1), "4MiB"), (b"\x00", "有效CSV"),
    (template_bytes(), "没有员工数据"), ("员工姓名\n合成\n".encode(), "缺少必填列"),
])
def test_invalid_structure(content, match):
    with pytest.raises(ApiError, match=match):
        read_rows(content)


def test_rejects_duplicate_and_misleading_headers():
    keys = [key for _, key in HEADERS]
    with pytest.raises(ApiError, match="表头重复"):
        read_rows(source(keys[:-1] + ["员工编码"]))
    with pytest.raises(ApiError, match="无法识别"):
        read_rows(source(["员工姓名(employee_number)"] + keys[1:]))


def test_row_limit_and_column_mismatch():
    assert len(read_rows(source(count=500))) == 500
    with pytest.raises(ApiError, match="500行"):
        read_rows(source(count=501))
    with pytest.raises(ApiError, match="第2行列数"):
        read_rows(template_bytes() + b"too,few\n")


def test_template_is_bilingual_header_only_without_personal_examples():
    assert template_bytes().startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(StringIO(template_bytes().decode("utf-8-sig"))))
    assert len(rows) == 1
    assert "Nickname(nickname)" in rows[0]
    assert "劳动关系法人公司(legal_entity)" in rows[0]


def test_excel_dropdown_template_roundtrip_and_formula_rejection():
    from io import BytesIO
    from openpyxl import load_workbook
    from hris.modules.workforce.employee_import_codec import excel_template_bytes
    content = excel_template_bytes({3: ["000001"], 6: ["REGULAR"]}, {3: {"000001": "测试部门"}})
    book = load_workbook(BytesIO(content))
    sheet = book["员工导入"]
    assert len(sheet.data_validations.dataValidation) == 2
    assert book["下拉选项"].sheet_state == "hidden"
    csv_rows = list(csv.reader(StringIO(source().decode("utf-8-sig"))))
    for column, value in enumerate(csv_rows[1], 1):
        sheet.cell(2, column, value)
    output = BytesIO()
    book.save(output)
    result = read_rows(output.getvalue())
    assert len(result) == 1
    assert result[0][1]["employee_number"] == "000123"
    assert result[0][1]["employment_status"] == "active"
    sheet.cell(2, 2, "=1+1")
    output = BytesIO()
    book.save(output)
    with pytest.raises(ApiError, match="公式"):
        read_rows(output.getvalue())
    book.close()


def test_excel_template_empty_and_oversize_rows_rejected():
    from io import BytesIO
    from openpyxl import load_workbook
    from hris.modules.workforce.employee_import_codec import excel_template_bytes
    content = excel_template_bytes({}, {})
    with pytest.raises(ApiError, match="没有员工数据"):
        read_rows(content)
    book = load_workbook(BytesIO(content))
    book["员工导入"].cell(502, 1, "000123")
    output = BytesIO()
    book.save(output)
    with pytest.raises(ApiError, match="500行"):
        read_rows(output.getvalue())
    book.close()
