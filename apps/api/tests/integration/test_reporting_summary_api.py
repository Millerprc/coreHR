# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""REPORTING-GRAPH-A-20261201: authorized page summaries use effective primary jobs."""
from datetime import timedelta

from hris.modules.workforce.models import EmploymentAssignment, Person, ReportingRelation
from .test_person_list_summary import domain, person_employment, today
from .test_reporting_relations_api import _seed_permission_token


async def seed(db):
    organization, job = await domain(db)
    manager, employment = await person_employment(db)
    manager.employee_number = '991001'
    subordinate = Person(legal_name='合成下级', display_name='合成下级', employee_number='991002')
    outsider = Person(legal_name='页外人员', display_name='页外人员', employee_number='991003')
    db.add_all([subordinate, outsider])
    await db.flush()
    db.add(EmploymentAssignment(employment_id=employment.id, organization_id=organization.id,
        job_id=job.id, relation_type='primary', effective_from=today()-timedelta(days=5)))
    db.add(ReportingRelation(manager_person_id=manager.id, subordinate_person_id=subordinate.id,
        relation_type='direct', effective_from=today()-timedelta(days=5)))
    await db.flush()
    return manager, subordinate, outsider


async def test_authorized_summary_effective_date_and_page_scope(business_client, db_session, admin_token, monkeypatch):
    manager, subordinate, outsider = await seed(db_session)
    from hris.modules.workforce import reporting_service
    original = reporting_service.summarize_person_page
    seen = []
    async def capture(session, persons, effective):
        seen.append({person.id for person in persons})
        return await original(session, persons, effective)
    monkeypatch.setattr(reporting_service, 'summarize_person_page', capture)
    for offset, job in [(0, '当前职位'), (1, '未来职位')]:
        response = await business_client.get('/api/v1/workforce/reporting-relations',
            params={'manager_person_id': str(manager.id), 'effective_at': (today()+timedelta(days=offset)).isoformat()},
            headers={'Authorization': f'Bearer {admin_token}'})
        assert response.status_code == 200, response.text
        item = response.json()['items'][0]
        assert item['manager_employee_number'] == '991001'
        assert item['subordinate_employee_number'] == '991002'
        assert item['manager_job_name'] == job
        assert item['manager_organization_name'] == ('当前部门' if offset == 0 else '未来部门')
        assert item['subordinate_organization_name'] is None
        assert item['subordinate_job_name'] is None
        assert 'birth_date' not in item
        assert seen[-1] == {manager.id, subordinate.id}
        assert outsider.id not in seen[-1]


async def test_org_only_reader_gets_null_summaries(business_client, db_session, monkeypatch):
    manager, subordinate, _ = await seed(db_session)
    token = await _seed_permission_token(db_session, username='summary-viewer', role_code='SUMMARY_VIEW',
        permission_code='ORGANIZATION_VIEW', raw_token='synthetic-summary-viewer')
    async def forbidden(*args, **kwargs):
        raise AssertionError('Unauthorized readers must not fetch personnel summaries')
    monkeypatch.setattr('hris.modules.workforce.reporting_service.summarize_person_page', forbidden)
    response = await business_client.get('/api/v1/workforce/reporting-relations',
        params={'manager_person_id': str(manager.id)}, headers={'Authorization': f'Bearer {token}'})
    assert response.status_code == 200, response.text
    item = response.json()['items'][0]
    assert item['subordinate_name'] == subordinate.display_name
    for field in ('manager_employee_number', 'subordinate_employee_number', 'manager_job_name', 'subordinate_job_name', 'manager_organization_name', 'subordinate_organization_name'):
        assert item[field] is None
