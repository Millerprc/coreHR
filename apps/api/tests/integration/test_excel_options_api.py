# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""EXCEL-OPTIONS-20261201: synthetic template snapshots and personnel export permissions."""
from datetime import date
from io import BytesIO

from openpyxl import load_workbook

from hris.modules.workforce.models import Organization, OrganizationType, OrganizationVersion, Person
from .test_reporting_relations_api import _seed_permission_token


async def test_department_template_refreshes_enabled_data(business_client, db_session, admin_token):
    kind = OrganizationType(code='OPT_DEPT', name='合成部门类型', is_active=True)
    disabled = OrganizationType(code='OPT_DISABLED', name='合成停用类型', is_active=False)
    parent = Organization(code='OPT_ROOT')
    db_session.add_all([kind, disabled, parent])
    await db_session.flush()
    db_session.add(OrganizationVersion(organization_id=parent.id, organization_type_id=kind.id,
        name='合成根组织', status='active', effective_from=date(2020, 1, 1)))
    await db_session.flush()
    headers = {'Authorization': f'Bearer {admin_token}'}
    first = await business_client.get('/api/v1/organization-excel/template', headers=headers)
    assert first.status_code == 200, first.text
    assert first.headers['cache-control'] == 'no-store'
    book = load_workbook(BytesIO(first.content))
    types = [cell.value for cell in book['下拉选项']['C']]
    assert 'OPT_DEPT' in types and 'OPT_DISABLED' not in types
    assert 'OPT_ROOT' in [cell.value for cell in book['下拉选项']['D']]
    kind.is_active = False
    db_session.add(OrganizationType(code='OPT_NEW', name='新建类型', is_active=True))
    await db_session.flush()
    second = await business_client.get('/api/v1/organization-excel/template', headers=headers)
    book = load_workbook(BytesIO(second.content))
    types = [cell.value for cell in book['下拉选项']['C']]
    assert 'OPT_NEW' in types and 'OPT_DEPT' not in types


async def test_reporting_template_respects_person_read_permissions(business_client, db_session, admin_token):
    db_session.add_all([
        Person(employee_number='992001', legal_name='合成可见', display_name='合成可见', status='active'),
        Person(employee_number='992002', legal_name='合成停用', display_name='合成停用', status='inactive'),
    ])
    await db_session.flush()
    path = '/api/v1/workforce/reporting-relations/import-template'
    allowed = await business_client.get(path, headers={'Authorization': f'Bearer {admin_token}'})
    assert allowed.status_code == 200
    book = load_workbook(BytesIO(allowed.content))
    values = [cell.value for cell in book['下拉选项']['A']]
    assert '992001' in values and '992002' not in values
    token = await _seed_permission_token(db_session, username='options-writer', role_code='OPTIONS_WRITER',
        permission_code='WORKFORCE_ADMIN', raw_token='synthetic-options-writer')
    restricted = await business_client.get(path, headers={'Authorization': f'Bearer {token}'})
    assert restricted.status_code == 200
    book = load_workbook(BytesIO(restricted.content))
    assert len(book['汇报关系导入'].data_validations.dataValidation) == 1
    assert all(cell.value not in ('992001', '合成可见') for sheet in book for row in sheet for cell in row)
