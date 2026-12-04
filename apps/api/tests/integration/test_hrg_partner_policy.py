# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ORG-HRG-UNIFIED-20261201: canonical HRG and other partner exclusivity."""
from datetime import date, timedelta
from uuid import uuid4

import pytest

from hris.core.errors import ApiError
from hris.modules.workforce.models import Organization, Person
from hris.modules.workforce.organization_models import OrganizationEvent, OrganizationHrg, PersonBpMembership
from hris.modules.workforce.hrg_partner_policy import assert_partner_types_exclusive
from hris.modules.workforce.organization_service import OrganizationService
from hris.modules.workforce.organization_schemas import BpMembershipCreate
from hris.core.concurrency import VersionCommand


async def seed(session):
    orgs = [Organization(code=f"POLICY{i}") for i in range(2)]
    person = Person(legal_name="合成互斥测试", display_name="合成互斥测试", status="active")
    session.add_all([person, *orgs])
    await session.flush()
    return person, orgs


@pytest.mark.parametrize("bp_first", [True, False])
async def test_rejects_both_write_orders_and_allows_disjoint_periods(db_session, bp_first):
    person, orgs = await seed(db_session)
    start = date(2026, 12, 1)
    hrg = OrganizationHrg(person_id=person.id, organization_id=orgs[0].id, effective_from=start)
    bp = PersonBpMembership(person_id=person.id, bp_type="EBP", effective_from=start, status="active")
    db_session.add(bp if bp_first else hrg)
    await db_session.flush()
    await assert_partner_types_exclusive(db_session)
    db_session.add(hrg if bp_first else bp)
    await db_session.flush()
    with pytest.raises(ApiError) as error:
        await assert_partner_types_exclusive(db_session)
    assert error.value.code == "BP_TYPE_OVERLAP"
    hrg.effective_to = start
    bp.effective_from = start + timedelta(days=1)
    await db_session.flush()
    await assert_partner_types_exclusive(db_session)
    # Same HRG may serve more than one department, even alongside a later BP period.
    db_session.add(OrganizationHrg(person_id=person.id, organization_id=orgs[1].id,
                                  effective_from=start, effective_to=start))
    await db_session.flush()
    await assert_partner_types_exclusive(db_session)


async def test_future_projection_clear_and_cancellation(db_session):
    person, orgs = await seed(db_session)
    start = date(2026, 12, 1)
    db_session.add(OrganizationHrg(person_id=person.id, organization_id=orgs[0].id, effective_from=start))
    bp = PersonBpMembership(person_id=person.id, bp_type="TBP", effective_from=start+timedelta(days=10), status="active")
    db_session.add(bp)
    plan = OrganizationEvent(organization_id=orgs[0].id, event_type="VERSION_CHANGE", status="planned",
        effective_date=start+timedelta(days=10), expected_version=1, idempotency_key=str(uuid4()),
        change_reason="合成清空", payload={"hrg_person_ids": []})
    db_session.add(plan)
    await db_session.flush()
    await assert_partner_types_exclusive(db_session)
    plan.status = "cancelled"
    await db_session.flush()
    with pytest.raises(ApiError):
        await assert_partner_types_exclusive(db_session)


async def test_bp_command_checks_hrg_and_rolls_back(db_session, admin_token):
    from hris.modules.workforce.models import OrganizationType, OrganizationVersion
    from hris.modules.platform.models import UserAccount
    from sqlalchemy import select, func
    person, orgs = await seed(db_session)
    kind = OrganizationType(code="POLICYTYPE", name="合成类型", is_active=True)
    db_session.add(kind)
    await db_session.flush()
    db_session.add(OrganizationVersion(organization_id=orgs[0].id, version=1, name="合成根组织",
        organization_type_id=kind.id, status="active", effective_from=date(2020, 1, 1), is_current=True, change_reason="合成"))
    db_session.add(OrganizationHrg(organization_id=orgs[0].id, person_id=person.id, effective_from=date(2020, 1, 1)))
    await db_session.flush()
    actor = await db_session.scalar(select(UserAccount.id))
    service = OrganizationService(db_session, actor_id=actor, trace_id="synthetic")
    with pytest.raises(ApiError) as error:
        async with db_session.begin_nested():
            await service.create_bp_membership(BpMembershipCreate(person_id=person.id, bp_type="EBP",
                organization_ids=[orgs[0].id], effective_from=date(2026, 12, 1),
                command=VersionCommand(expected_version=1, idempotency_key=uuid4(), change_reason="合成")))
    assert error.value.code == "BP_TYPE_OVERLAP"
    assert await db_session.scalar(select(func.count()).select_from(PersonBpMembership)) == 0


async def test_concurrent_partner_writers_cannot_both_commit(test_engine):
    import asyncio
    from sqlalchemy import delete
    from sqlalchemy.ext.asyncio import AsyncSession
    # Only the dedicated test engine; committed synthetic rows are removed below.
    async with AsyncSession(test_engine) as session:
        org = Organization(code=f"RACE{uuid4().hex[:12]}")
        person = Person(legal_name="合成并发", display_name="合成并发", status="active")
        session.add_all([org, person])
        await session.flush()
        org_id, person_id = org.id, person.id
        await session.commit()
    first_locked = asyncio.Event()
    second_started = asyncio.Event()

    async def writer(is_hrg):
        async with AsyncSession(test_engine) as session:
            service = OrganizationService(session, actor_id=uuid4(), trace_id="synthetic-race")
            if not is_hrg:
                await first_locked.wait()
                second_started.set()
            try:
                await service.lock_hierarchy()
                if is_hrg:
                    first_locked.set()
                    await second_started.wait()
                    session.add(OrganizationHrg(organization_id=org_id, person_id=person_id, effective_from=date(2026, 12, 1)))
                else:
                    session.add(PersonBpMembership(person_id=person_id, bp_type="FBP", effective_from=date(2026, 12, 1), status="active"))
                await session.flush()
                await assert_partner_types_exclusive(session)
                await session.commit()
                return "committed"
            except ApiError as error:
                await session.rollback()
                return error.code
    try:
        results = await asyncio.wait_for(asyncio.gather(writer(True), writer(False)), timeout=10)
        assert results == ["committed", "BP_TYPE_OVERLAP"]
    finally:
        async with AsyncSession(test_engine) as session:
            await session.execute(delete(OrganizationHrg).where(OrganizationHrg.person_id == person_id))
            await session.execute(delete(PersonBpMembership).where(PersonBpMembership.person_id == person_id))
            await session.execute(delete(Person).where(Person.id == person_id))
            await session.execute(delete(Organization).where(Organization.id == org_id))
            await session.commit()


async def test_cancel_clear_api_rejects_restored_overlap(business_client, db_session, admin_token):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from hris.modules.workforce.models import OrganizationType, OrganizationVersion
    person, orgs = await seed(db_session)
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    tomorrow = today + timedelta(days=1)
    kind = OrganizationType(code="CANCEL_POLICY", name="合成类型", is_active=True)
    db_session.add(kind)
    await db_session.flush()
    db_session.add(OrganizationVersion(organization_id=orgs[0].id, version=1, name="合成组织", organization_type_id=kind.id,
        status="active", effective_from=today, is_current=True, change_reason="合成"))
    db_session.add(OrganizationHrg(organization_id=orgs[0].id, person_id=person.id, effective_from=today))
    db_session.add(PersonBpMembership(person_id=person.id, bp_type="EBP", effective_from=tomorrow, status="active"))
    plan = OrganizationEvent(organization_id=orgs[0].id, event_type="VERSION_CHANGE", status="planned",
        effective_date=tomorrow, expected_version=1, idempotency_key=str(uuid4()), change_reason="合成清空", payload={"hrg_person_ids": []})
    db_session.add(plan)
    await db_session.flush()
    await assert_partner_types_exclusive(db_session)
    response = await business_client.post(f"/api/v1/organization-events/{plan.id}/cancel", headers={"Authorization": f"Bearer {admin_token}"},
        json={"expected_version": 2, "idempotency_key": str(uuid4()), "change_reason": "合成撤销"})
    assert response.status_code == 409, response.text
    assert response.json()["code"] == "BP_TYPE_OVERLAP"
