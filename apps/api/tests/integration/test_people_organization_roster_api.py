# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""PEOPLE-ORG-VIEW-20261201: only synthetic roster data."""
from datetime import date
import json
from uuid import uuid4

import pytest
from sqlalchemy import event
from hris.modules.workforce.organization_models import OrganizationLeader, OrganizationHrg, OrganizationEvent
from hris.modules.workforce.models import (Person, Employment, EmploymentAssignment,
    Organization, OrganizationType, OrganizationVersion, OrganizationPersonRelation, JobCatalog)
from hris.modules.workforce.models import PersonFieldVersion
from .conftest import _seed_access_token


async def seed(db):
    kind = OrganizationType(code="VIEW", name="合成类型", is_active=True)
    root, child, other = [Organization(code=value) for value in ("VIEWROOT", "VIEWCHILD", "VIEWOTHER")]
    person = Person(legal_name="合成人员", display_name="合成人员", employee_number="980001", status="active")
    job = JobCatalog(code="VIEWJOB", name="合成职位", effective_from=date(2020, 1, 1), status="active")
    db.add_all([kind, root, child, other, person, job])
    await db.flush()
    for org, parent in ((root, None), (child, root.id), (other, root.id)):
        db.add(OrganizationVersion(organization_id=org.id, version=1, name=org.code, organization_type_id=kind.id,
            parent_organization_id=parent, status="active", effective_from=date(2020, 1, 1), is_current=True, change_reason="合成"))
    employment = Employment(person_id=person.id, employee_type_code="REGULAR", status="active", planned_start_date=date(2020, 1, 1))
    db.add(employment)
    await db.flush()
    db.add_all([
        EmploymentAssignment(employment_id=employment.id, organization_id=root.id, job_id=job.id, relation_type="primary", effective_from=date(2020, 1, 1)),
        EmploymentAssignment(employment_id=employment.id, organization_id=child.id, job_id=job.id, relation_type="concurrent", effective_from=date(2020, 1, 1)),
        OrganizationPersonRelation(person_id=person.id, organization_id=child.id, relation_type="concurrent", effective_from=date(2020, 1, 1), effective_to=date(2026, 1, 2), note=json.dumps({"job_id": str(job.id)})),
    ])
    await db.flush()
    return root, child, other, person, employment


async def test_primary_concurrent_descendants_paging_search_and_expiry(business_client, db_session, admin_token):
    root, child, other, _, _ = await seed(db_session)
    async def query(org, **params):
        response = await business_client.get("/api/v1/workforce/people/organization-roster", headers={"Authorization": f"Bearer {admin_token}"}, params={"organization_id": str(org.id), "as_of": "2026-01-01", **params})
        assert response.status_code == 200, response.text
        return response.json()
    primary = await query(root)
    assert primary["total"] == 1 and primary["items"][0]["relation_type"] == "primary"
    assert primary["items"][0]["is_leader"] is False
    assert primary["items"][0]["is_hrbp"] is False
    concurrent = await query(child)
    assert concurrent["total"] == 1 and concurrent["items"][0]["relation_type"] == "concurrent"
    assert concurrent["items"][0]["job_name"] == "合成职位"
    assert not {"legal_name", "note", "id_number"}.intersection(concurrent["items"][0])
    all_rows = await query(root, include_descendants="true", limit=1)
    page2 = await query(root, include_descendants="true", limit=1, offset=1)
    assert all_rows["total"] == page2["total"] == 2
    assert all_rows["items"][0]["id"] != page2["items"][0]["id"]
    assert (await query(other))["total"] == 0
    assert (await query(child, as_of="2026-01-02"))["total"] == 0
    assert (await query(root, search="980001"))["total"] == 1
    assert (await query(root, search="%"))["total"] == 0


async def test_latest_employment_selected_before_department_filter(business_client, db_session, admin_token):
    root, child, _, person, _ = await seed(db_session)
    newer = Employment(person_id=person.id, employee_type_code="REGULAR", status="active", planned_start_date=date(2025, 1, 1))
    db_session.add(newer)
    await db_session.flush()
    db_session.add(EmploymentAssignment(employment_id=newer.id, organization_id=child.id, relation_type="primary", effective_from=date(2025, 1, 1)))
    await db_session.flush()
    response = await business_client.get(f"/api/v1/workforce/people/organization-roster?organization_id={root.id}&as_of=2026-01-01", headers={"Authorization": f"Bearer {admin_token}"})
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 0


async def test_requires_both_permissions_and_valid_date(business_client, db_session, restricted_token, admin_token):
    root, *_ = await seed(db_session)
    path = f"/api/v1/workforce/people/organization-roster?organization_id={root.id}"
    assert (await business_client.get(path, headers={"Authorization": f"Bearer {restricted_token}"})).status_code == 403
    headers = {"Authorization": f"Bearer {admin_token}"}
    assert (await business_client.get(path+"&as_of=2099-01-01", headers=headers)).status_code == 422
    assert (await business_client.get(path+"&as_of=2019-01-01", headers=headers)).status_code == 404
    assert (await business_client.get(path+"&limit=201", headers=headers)).status_code == 422
    assert (await business_client.get(f"/api/v1/workforce/people/organization-roster?organization_id={uuid4()}", headers=headers)).status_code == 404


async def test_full_page_concurrent_without_employment_and_person_only_denied(business_client, db_session, admin_token):
    root, child, *_ = await seed(db_session)
    for number in range(21):
        person = Person(legal_name=f"合成{number}", display_name=f"合成{number}", employee_number=f"981{number:03d}", status="active")
        db_session.add(person)
        await db_session.flush()
        db_session.add(OrganizationPersonRelation(person_id=person.id, organization_id=child.id, relation_type="concurrent", effective_from=date(2026, 1, 1), note="invalid legacy note"))
    await db_session.flush()
    path = f"/api/v1/workforce/people/organization-roster?organization_id={child.id}&as_of=2026-01-01"
    headers = {"Authorization": f"Bearer {admin_token}"}
    first = (await business_client.get(path+"&limit=20", headers=headers)).json()
    second = (await business_client.get(path+"&limit=20&offset=20", headers=headers)).json()
    assert first["total"] == second["total"] == 22
    assert len(first["items"]) == 20 and len(second["items"]) == 2
    assert len({r["id"] for r in first["items"]+second["items"]}) == 22
    assert second["items"][0]["job_name"] is None
    token = await _seed_access_token(db_session, username="onlyperson", role_code="ONLY_PERSON", permission_code="PERSON_VIEW", raw_token="only-person-token")
    assert (await business_client.get(path, headers={"Authorization": f"Bearer {token}"})).status_code == 403


async def test_search_uses_name_at_date_before_pagination(business_client, db_session, admin_token):
    root, _, _, person, _ = await seed(db_session)
    db_session.add(PersonFieldVersion(person_id=person.id, field_code="display_name", version=1,
        new_value="合成改名", effective_from=date(2026, 1, 2), created_by=uuid4()))
    await db_session.flush()
    path = f"/api/v1/workforce/people/organization-roster?organization_id={root.id}&search=合成改名&limit=1"
    headers = {"Authorization": f"Bearer {admin_token}"}
    old = await business_client.get(path+"&as_of=2026-01-01", headers=headers)
    new = await business_client.get(path+"&as_of=2026-01-02", headers=headers)
    assert old.status_code == new.status_code == 200
    assert old.json()["total"] == 0
    assert new.json()["total"] == 1 and new.json()["items"][0]["display_name"] == "合成改名"


async def test_directory_roles_are_per_row_identity_and_effective_period(business_client, db_session, admin_token):
    root, child, other, person, _ = await seed(db_session)
    # Same name, no assignment: this unrelated leader must not generate a row/flag.
    homonym = Person(legal_name=person.legal_name, display_name=person.display_name, status="active")
    db_session.add(homonym); await db_session.flush()
    db_session.add_all([
        OrganizationLeader(organization_id=root.id, person_id=homonym.id, effective_from=date(2020, 1, 1)),
        OrganizationLeader(organization_id=root.id, person_id=person.id, effective_from=date(2020, 1, 1), effective_to=date(2025, 12, 30)),
        OrganizationLeader(organization_id=child.id, person_id=person.id, effective_from=date(2026, 1, 1)),
        OrganizationHrg(organization_id=child.id, person_id=person.id, effective_from=date(2020, 1, 1), effective_to=date(2026, 1, 1)),
        OrganizationHrg(organization_id=root.id, person_id=person.id, effective_from=date(2026, 1, 2)),
        OrganizationLeader(organization_id=other.id, person_id=person.id, effective_from=date(2020, 1, 1)),
    ])
    await db_session.flush()
    headers = {"Authorization": f"Bearer {admin_token}"}
    async def query(day, **params):
        response = await business_client.get("/api/v1/workforce/people/organization-roster", headers=headers,
            params={"organization_id": str(root.id), "include_descendants": "true", "as_of": day, **params})
        assert response.status_code == 200, response.text
        return response.json()
    expired_boundary = await query("2025-12-30")
    assert next(row for row in expired_boundary["items"] if row["organization_id"] == str(root.id))["is_leader"] is True
    historic = await query("2025-12-31")
    by_org = {row["organization_id"]: row for row in historic["items"]}
    assert by_org[str(root.id)]["is_leader"] is False
    assert (by_org[str(child.id)]["is_leader"], by_org[str(child.id)]["is_hrbp"]) == (False, True)
    current = await query("2026-01-01")
    assert current["total"] == 2
    by_org = {row["organization_id"]: row for row in current["items"]}
    assert (by_org[str(root.id)]["is_leader"], by_org[str(root.id)]["is_hrbp"]) == (False, False)
    assert (by_org[str(child.id)]["is_leader"], by_org[str(child.id)]["is_hrbp"]) == (True, True)
    later = await query("2026-01-02")
    assert later["total"] == 1 and later["items"][0]["is_hrbp"] is True
    first = await query("2026-01-01", limit=1)
    second = await query("2026-01-01", limit=1, offset=1)
    assert {row["id"]: (row["is_leader"], row["is_hrbp"]) for row in first["items"]+second["items"]} == {
        row["id"]: (row["is_leader"], row["is_hrbp"]) for row in current["items"]}

    # Due planned changes replace a role set; omitted role retains base, [] clears.
    plan = OrganizationEvent(organization_id=child.id, event_type="VERSION_CHANGE", status="planned",
        effective_date=date(2026, 1, 1), expected_version=1, idempotency_key=str(uuid4()),
        change_reason="合成角色计划", payload={"leader_person_ids": [], "hrg_person_ids": []})
    db_session.add(plan); await db_session.flush()
    planned = await query("2026-01-01")
    child_row = next(row for row in planned["items"] if row["organization_id"] == str(child.id))
    assert (child_row["is_leader"], child_row["is_hrbp"]) == (False, False)
    plan.payload = {"leader_person_ids": []}; await db_session.flush()
    child_row = next(row for row in (await query("2026-01-01"))["items"] if row["organization_id"] == str(child.id))
    assert (child_row["is_leader"], child_row["is_hrbp"]) == (False, True)
    plan.effective_date = date(2026, 1, 2); await db_session.flush()
    child_row = next(row for row in (await query("2026-01-01"))["items"] if row["organization_id"] == str(child.id))
    assert child_row["is_leader"] is True
    plan.effective_date = date(2026, 1, 1); plan.status = "cancelled"; await db_session.flush()
    assert next(row for row in (await query("2026-01-01"))["items"] if row["organization_id"] == str(child.id))["is_leader"] is True

    # Increasing page rows does not increase SELECT count.
    connection = await db_session.connection()
    statements = []
    def record(_conn, _cursor, statement, _params, _context, _many):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)
    event.listen(connection.sync_connection, "before_cursor_execute", record)
    try:
        await query("2026-01-01", limit=1)
        count = len(statements)
        statements.clear()
        await query("2026-01-01", limit=20)
        assert len(statements) == count
    finally:
        event.remove(connection.sync_connection, "before_cursor_execute", record)
