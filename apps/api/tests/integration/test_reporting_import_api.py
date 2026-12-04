# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""REPORTING-IMPORT-20261201: synthetic records, transaction-isolated."""
from sqlalchemy import select, func
from hris.modules.workforce.models import Person, ReportingRelation, AuditLog

PATH = '/api/v1/workforce/reporting-relations'
HEADER = '上级工号,下级工号,关系类型,生效日期,失效日期\n'


async def seed(db):
    db.add_all([Person(employee_number=f'99000{i}', legal_name=f'合成{i}', display_name=f'合成{i}', status='active') for i in range(1, 4)])
    await db.flush()


async def upload(client, token, lines, action='preview'):
    return await client.post(PATH + '/import-' + action, params={'filename': 'test.csv'},
                             headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/octet-stream'},
                             content=(HEADER + lines).encode())


async def test_preview_confirm_repeat(business_client, db_session, admin_token):
    await seed(db_session)
    lines = '990001,990002,直属,2027-01-01,\n990002,990003,虚线,2027-01-01,\n'
    before = await db_session.scalar(select(func.count()).select_from(ReportingRelation))
    audits = await db_session.scalar(select(func.count()).select_from(AuditLog))
    preview = await upload(business_client, admin_token, lines)
    assert preview.status_code == 200, preview.text
    assert preview.json()['valid_rows'] == 2
    assert await db_session.scalar(select(func.count()).select_from(ReportingRelation)) == before
    assert await db_session.scalar(select(func.count()).select_from(AuditLog)) == audits
    confirm = await upload(business_client, admin_token, lines, 'confirm')
    assert confirm.json()['imported_rows'] == 2, confirm.text
    repeated = await upload(business_client, admin_token, lines, 'confirm')
    assert repeated.json()['imported_rows'] == 0
    assert len(repeated.json()['errors']) == 2


async def test_future_cycle_unordered_and_atomic(business_client, db_session, admin_token):
    await seed(db_session)
    before = await db_session.scalar(select(func.count()).select_from(ReportingRelation))
    response = await upload(business_client, admin_token,
        '990001,990002,直属,2027-03-01,\n990002,990001,直属,2027-01-01,\n', 'confirm')
    assert response.status_code == 200, response.text
    assert response.json()['imported_rows'] == 0
    assert response.json()['errors'][0]['row'] == 3
    assert '循环' in response.json()['errors'][0]['message']
    assert await db_session.scalar(select(func.count()).select_from(ReportingRelation)) == before


async def test_nonoverlapping_cycle_allowed(business_client, db_session, admin_token):
    await seed(db_session)
    response = await upload(business_client, admin_token,
        '990001,990002,直属,2027-03-01,\n990002,990001,直属,2027-01-01,2027-03-01\n', 'confirm')
    assert response.json()['imported_rows'] == 2, response.text


async def test_missing_person_and_self_errors(business_client, db_session, admin_token):
    await seed(db_session)
    response = await upload(business_client, admin_token,
        '000000,990002,直属,2027-01-01,\n990001,990001,直属,2027-01-01,\n')
    assert response.json()['valid_rows'] == 0, response.text
    assert response.json()['errors'][0]['field'] == '上级工号'
    assert '同一人' in response.json()['errors'][1]['message']


async def test_unauthenticated_rejected(business_client):
    response = await business_client.get(PATH + '/import-template')
    assert response.status_code == 401


async def test_readonly_cannot_import_or_download(business_client, restricted_token):
    response = await business_client.get(PATH + '/import-template', headers={'Authorization': f'Bearer {restricted_token}'})
    assert response.status_code == 403
    for action in ('preview', 'confirm'):
        response = await upload(business_client, restricted_token, '990001,990002,direct,2027-01-01,\n', action)
        assert response.status_code == 403


async def test_concurrent_opposite_edges_only_one_succeeds(test_engine):
    import asyncio
    from datetime import date
    from uuid import uuid4
    from sqlalchemy import delete
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from hris.core.errors import ApiError
    from hris.modules.platform.models import UserAccount
    from hris.modules.workforce.reporting_service import ReportingRelationService

    sessions = async_sessionmaker(test_engine, expire_on_commit=False)
    actor_id = uuid4()
    person_ids = [uuid4(), uuid4()]
    async with sessions() as db:
        db.add(UserAccount(id=actor_id, username=f'test-reporting-{actor_id}', display_name='合成并发',
                           password_hash='unused-test-only', status='active', failed_attempts=0))
        db.add_all([Person(id=pid, legal_name='合成并发', display_name='合成并发', status='active') for pid in person_ids])
        await db.commit()

    async def create(manager, subordinate):
        async with sessions() as db:
            try:
                await ReportingRelationService(db, actor_id=actor_id, trace_id='synthetic-concurrency').create_relation(
                    manager_person_id=manager, subordinate_person_id=subordinate, relation_type='direct',
                    effective_from=date(2027, 1, 1), effective_to=None)
                await db.commit()
                return 'created'
            except ApiError as exc:
                await db.rollback()
                return exc.code

    try:
        results = await asyncio.wait_for(asyncio.gather(create(*person_ids), create(*reversed(person_ids))), 15)
        assert sorted(results) == ['REPORTING_CYCLE_DETECTED', 'created']
    finally:
        async with sessions() as db:
            await db.execute(delete(AuditLog).where(AuditLog.actor_id == actor_id))
            await db.execute(delete(ReportingRelation).where(ReportingRelation.manager_person_id.in_(person_ids)))
            await db.execute(delete(Person).where(Person.id.in_(person_ids)))
            await db.execute(delete(UserAccount).where(UserAccount.id == actor_id))
            await db.commit()
