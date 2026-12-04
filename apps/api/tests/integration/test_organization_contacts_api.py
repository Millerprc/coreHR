# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ORG-CONTACTS-20261201: effective-dated, batched department list contacts."""

from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import event

from hris.modules.workforce.models import Organization, OrganizationType, OrganizationVersion, Person
from hris.modules.workforce.organization_models import (
    BpServiceScope, OrganizationEvent, OrganizationHrg, OrganizationLeader, PersonBpMembership,
)


async def test_tree_contacts_follow_dates_and_due_plans(business_client, admin_token, db_session):
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    old = today - timedelta(days=10)
    kind = OrganizationType(code="CONTACT_TEST", name="合成类型", is_active=True)
    org = Organization(code="CONTACT_ROOT")
    people = [Person(legal_name=f"合成{i}", display_name=f"合成{i}", status="active") for i in range(5)]
    db_session.add_all([kind, org, *people])
    await db_session.flush()
    db_session.add(OrganizationVersion(organization_id=org.id, version=1, name="合成组织",
        organization_type_id=kind.id, status="active", effective_from=old, is_current=True,
        change_reason="合成初始化"))
    db_session.add_all([
        OrganizationLeader(organization_id=org.id, person_id=people[0].id, effective_from=old, effective_to=today-timedelta(days=1)),
        OrganizationLeader(organization_id=org.id, person_id=people[1].id, effective_from=today),
        OrganizationHrg(organization_id=org.id, person_id=people[0].id, effective_from=old, effective_to=today-timedelta(days=1)),
        OrganizationHrg(organization_id=org.id, person_id=people[3].id, effective_from=today),
        OrganizationHrg(organization_id=org.id, person_id=people[4].id, effective_from=today+timedelta(days=1)),
    ])
    for index, bp_type in ((2, "EBP"), (3, "FBP"), (4, "TBP")):
        membership = PersonBpMembership(person_id=people[index].id, bp_type=bp_type,
            effective_from=old if index != 4 else today+timedelta(days=1))
        db_session.add(membership)
        await db_session.flush()
        db_session.add(BpServiceScope(membership_id=membership.id, organization_id=org.id, effective_from=old))
    await db_session.flush()
    headers = {"Authorization": f"Bearer {admin_token}"}
    async def tree(day):
        response = await business_client.get(f"/api/v1/organizations/tree?as_of={day}", headers=headers)
        assert response.status_code == 200, response.text
        return response.json()[0]
    past = await tree(today-timedelta(days=1))
    assert past["leader_names"] == ["合成0"]
    assert past["hrg_names"] == ["合成0"]
    current = await tree(today)
    assert current["leader_names"] == ["合成1"]
    # ORG-HRG-UNIFIED-20261201: HRG is independent of other BP types.
    assert current["hrg_names"] == ["合成3"]
    assert "hrbp_names" not in current
    plan = OrganizationEvent(organization_id=org.id, event_type="VERSION_CHANGE", status="planned",
        effective_date=today, expected_version=1, idempotency_key=str(uuid4()), change_reason="合成计划",
        payload={"name": "合成组织", "organization_type_id": str(kind.id), "leader_person_ids": [str(people[3].id)], "hrg_person_ids": [str(people[1].id)]})
    db_session.add(plan)
    await db_session.flush()
    assert (await tree(today))["leader_names"] == ["合成3"]
    assert (await tree(today))["hrg_names"] == ["合成1"]
    plan.effective_date = today+timedelta(days=1)
    await db_session.flush()
    assert (await tree(today))["hrg_names"] == ["合成3"]
    plan.effective_date = today
    plan.payload = {**plan.payload, "leader_person_ids": [], "hrg_person_ids": []}
    await db_session.flush()
    assert (await tree(today))["leader_names"] == []
    assert (await tree(today))["hrg_names"] == []
    plan.status = "cancelled"
    await db_session.flush()
    assert (await tree(today))["leader_names"] == ["合成1"]
    assert (await tree(today))["hrg_names"] == ["合成3"]

    # Adding departments must not multiply queries (in particular no per-row archives).
    connection = await db_session.connection()
    statements = []
    def record(_conn, _cursor, statement, _parameters, _context, _many):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)
    event.listen(connection.sync_connection, "before_cursor_execute", record)
    try:
        await tree(today)
        baseline = len(statements)
        for index in range(4):
            child = Organization(code=f"CONTACT_{index}")
            db_session.add(child)
            await db_session.flush()
            db_session.add(OrganizationVersion(organization_id=child.id, version=1, name=f"合成部门{index}",
                organization_type_id=kind.id, parent_organization_id=org.id, status="active", effective_from=old,
                is_current=True, change_reason="合成初始化"))
            db_session.add(OrganizationLeader(organization_id=child.id, person_id=people[1].id, effective_from=old))
        await db_session.flush()
        statements.clear()
        expanded = await tree(today)
        assert len(statements) == baseline
        assert len(expanded["children"]) == 4
        assert all(child["leader_names"] == ["合成1"] for child in expanded["children"])
    finally:
        event.remove(connection.sync_connection, "before_cursor_execute", record)
