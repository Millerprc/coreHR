# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""EXCEL-OPTIONS-20261201: authenticated dynamic templates, synthetic values only."""
from io import BytesIO
from openpyxl import load_workbook
from hris.modules.workforce.models import OrganizationType


async def test_template_uses_current_active_types(business_client, db_session, admin_token):
    db_session.add_all([OrganizationType(code='ExcelActive', name='合成启用', is_active=True), OrganizationType(code='ExcelOff', name='合成停用', is_active=False)])
    await db_session.flush()
    response = await business_client.get('/api/v1/governance/import-templates/organization/excel', headers={'Authorization': f'Bearer {admin_token}'})
    assert response.status_code == 200, response.text
    assert response.headers['cache-control'] == 'no-store'
    book = load_workbook(BytesIO(response.content))
    values = [cell.value for row in book['下拉选项'] for cell in row]
    assert 'ExcelActive' in values
    assert 'ExcelOff' not in values
    sheet = book['数据导入']
    sheet.cell(2, 1, 'synthetic-1')
    sheet.cell(2, 2, 'ORG001')
    output = BytesIO()
    book.save(output)
    book.close()
    parsed = await business_client.post('/api/v1/governance/import-templates/organization/read-excel', headers={'Authorization': f'Bearer {admin_token}', 'Content-Type': 'application/octet-stream'}, content=output.getvalue())
    assert parsed.status_code == 200, parsed.text
    assert 'synthetic-1,ORG001' in parsed.json()['csv']


async def test_anonymous_excel_rejected(business_client):
    assert (await business_client.get('/api/v1/governance/import-templates/dictionary/excel')).status_code == 401
    assert (await business_client.post('/api/v1/governance/import-templates/dictionary/read-excel', content=b'invalid')).status_code == 401


async def test_unrelated_reader_cannot_download_or_parse(business_client, restricted_token):
    headers = {'Authorization': f'Bearer {restricted_token}'}
    assert (await business_client.get('/api/v1/governance/import-templates/dictionary/excel', headers=headers)).status_code == 403
    assert (await business_client.post('/api/v1/governance/import-templates/dictionary/read-excel', headers=headers, content=b'invalid')).status_code == 403
