# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""EXCEL-OPTIONS-20261201: permission checks and freshly queried enabled metadata."""
from datetime import date
from io import BytesIO
from openpyxl import load_workbook
from hris.modules.workforce.models import JobDimension, JobDimensionVersion


async def test_live_template_excludes_disabled(business_client, db_session, admin_token):
    dimension = JobDimension(dimension_type='DUTY', code='EXCEL_TEST_001')
    db_session.add(dimension)
    await db_session.flush()
    version = JobDimensionVersion(dimension_id=dimension.id, version=1, name='合成职务', status='active',
        effective_from=date(2026, 1, 1), change_reason='synthetic')
    db_session.add(version)
    await db_session.flush()
    headers = {'Authorization': f'Bearer {admin_token}'}
    url = '/api/v1/workforce/position-excel/template?kind=jobs&effective_at=2026-12-01'
    response = await business_client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers['cache-control'] == 'no-store'
    book = load_workbook(BytesIO(response.content))
    assert any(cell.value == 'EXCEL_TEST_001' for sheet in book for row in sheet for cell in row)
    book.close()
    version.status = 'inactive'
    await db_session.flush()
    response = await business_client.get(url, headers=headers)
    book = load_workbook(BytesIO(response.content))
    assert not any(cell.value == 'EXCEL_TEST_001' for sheet in book for row in sheet for cell in row)
    book.close()


async def test_template_and_parse_require_admin(business_client, restricted_token):
    headers = {'Authorization': f'Bearer {restricted_token}'}
    assert (await business_client.get('/api/v1/workforce/position-excel/template?kind=jobs', headers=headers)).status_code == 403
    assert (await business_client.post('/api/v1/workforce/position-excel/parse', headers=headers, content=b'bad')).status_code == 403
