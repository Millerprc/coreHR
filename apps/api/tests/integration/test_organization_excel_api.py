# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
from io import BytesIO

from openpyxl import load_workbook
from sqlalchemy import select

from hris.modules.workforce.models import Organization
from hris.modules.workforce.organization_excel_codec import template_bytes


def workbook(rows):
    book = load_workbook(BytesIO(template_bytes()))
    for row_number, row in enumerate(rows, 2):
        for col, value in enumerate(row, 1):
            book["部门导入"].cell(row_number, col, value)
    stream = BytesIO()
    book.save(stream)
    book.close()
    return stream.getvalue()


async def test_excel_preview_commit_and_atomic_errors(business_client, db_session, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    assert (await business_client.get("/api/v1/organization-excel/template")).status_code == 401
    template = await business_client.get("/api/v1/organization-excel/template", headers=headers)
    assert template.status_code == 200 and template.content[:2] == b"PK"
    assert (await business_client.post("/api/v1/organization-types", headers=headers,
        json={"code": "Corp001", "name": "Synthetic Excel type"})).status_code == 201
    # Child first proves dependency ordering; leading-zero codes remain strings.
    content = workbook([
        ["000802", "Synthetic child", "Corp001", "000801", "2020-01-01", "CN", "Synthetic import"],
        ["000801", "Synthetic root", "Corp001", "", "2020-01-01", "CN", "Synthetic import"],
    ])
    preview = await business_client.post("/api/v1/organization-excel/import", headers=headers, content=content)
    assert preview.status_code == 200, preview.text
    assert preview.json() == {"total": 2, "valid": 2, "errors": [], "committed": False}
    assert not await db_session.scalar(select(Organization.id).where(Organization.code == "000801"))
    result = await business_client.post("/api/v1/organization-excel/import?dry_run=false", headers=headers, content=content)
    assert result.status_code == 200 and result.json()["committed"], result.text
    assert await db_session.scalar(select(Organization.id).where(Organization.code == "000802"))
    # Replays refuse duplicate codes rather than silently overwriting.
    duplicate = await business_client.post("/api/v1/organization-excel/import?dry_run=false", headers=headers, content=content)
    assert not duplicate.json()["committed"]
    bad = workbook([
        ["000803", "Good child", "Corp001", "000801", "2020-01-01", "CN", "Synthetic import"],
        ["000804", "Bad child", "MISSING_TYPE", "000801", "2020-01-01", "CN", "Synthetic import"],
    ])
    result = await business_client.post("/api/v1/organization-excel/import?dry_run=false", headers=headers, content=bad)
    assert not result.json()["committed"] and result.json()["errors"][0]["row"] == 3
    assert not await db_session.scalar(select(Organization.id).where(Organization.code == "000803"))


async def test_excel_rejects_formula_cycle_and_restricted_user(business_client, admin_token, restricted_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    content = workbook([["EXCEL_X", "=1+1", "ANY", "", "2020-01-01", "", "test"]])
    assert (await business_client.post("/api/v1/organization-excel/import", headers=headers, content=content)).status_code == 422
    assert (await business_client.get("/api/v1/organization-excel/template", headers={"Authorization": f"Bearer {restricted_token}"})).status_code == 403
    cyclic = workbook([
        ["EXCEL_A", "A", "ANY", "EXCEL_B", "2020-01-01", "", "test"],
        ["EXCEL_B", "B", "ANY", "EXCEL_A", "2020-01-01", "", "test"],
    ])
    response = await business_client.post("/api/v1/organization-excel/import?dry_run=false", headers=headers, content=cyclic)
    assert response.json()["valid"] == 0 and not response.json()["committed"]
    assert (await business_client.post("/api/v1/organization-excel/import", headers=headers, content=b"not excel")).status_code == 422
