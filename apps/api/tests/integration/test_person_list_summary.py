# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-LIST-20261201: current primary assignment, no future or first-work substitution."""
from datetime import date, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import event, select

from hris.core.config import get_settings
from hris.modules.workforce.models import (
    Employment, EmploymentAssignment, JobCatalog, JobCatalogVersion, Organization,
    OrganizationType, OrganizationVersion, Person,
)
from hris.modules.workforce.person_list_service import summarize_person_page
from hris.modules.workforce.organization_models import OrganizationEvent
from .test_employee_import_api import seed, row, content


def today():
    return datetime.now(ZoneInfo(get_settings().business_timezone)).date()


async def domain(db):
    organization = Organization(code=uuid4().hex)
    kind = OrganizationType(code=uuid4().hex, name="合成类型")
    job = JobCatalog(code=uuid4().hex, name="不可取未来主表名", effective_from=today()-timedelta(days=100))
    db.add_all([organization, kind, job])
    await db.flush()
    db.add_all([
        OrganizationVersion(organization_id=organization.id, organization_type_id=kind.id, name="当前部门",
            version=1, effective_from=today()-timedelta(days=100), effective_to=today()),
        OrganizationVersion(organization_id=organization.id, organization_type_id=kind.id, name="未来部门",
            version=2, effective_from=today()+timedelta(days=1)),
        JobCatalogVersion(job_id=job.id, version=1, name="当前职位", effective_from=today()-timedelta(days=100), effective_to=today(), change_reason="synthetic"),
        JobCatalogVersion(job_id=job.id, version=2, name="未来职位", effective_from=today()+timedelta(days=1), change_reason="synthetic"),
    ])
    await db.flush()
    return organization, job


async def person_employment(db, *, status="active", start=-10, end=None, actual=None):
    person = Person(legal_name="synthetic", display_name="synthetic", first_work_date=date(2000, 1, 1))
    db.add(person)
    await db.flush()
    employment = Employment(person_id=person.id, employee_type_code="REGULAR", status=status,
        planned_start_date=today()+timedelta(days=start), actual_start_date=today()+timedelta(days=actual) if actual is not None else None,
        end_date=today()+timedelta(days=end) if end is not None else None)
    db.add(employment)
    await db.flush()
    return person, employment


async def test_imported_person_list_displays_summary(business_client, db_session, admin_token):
    await seed(db_session)
    headers = {"Authorization": f"Bearer {admin_token}"}
    imported = await business_client.post("/api/v1/employee-import/import?dry_run=false", headers=headers,
        content=content([row(first_work_date="2000-01-01")]))
    assert imported.status_code == 200 and imported.json()["committed"], imported.text
    response = await business_client.get("/api/v1/workforce/persons?search=989001&limit=1", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 1
    item = response.json()["items"][0]
    assert item["primary_organization_name"] == "合成部门"
    assert item["primary_job_name"] == "合成职位"
    assert item["hire_date"] == "2026-01-01"
    archive = await business_client.get(f"/api/v1/workforce/persons/{item['id']}", headers=headers)
    assert "primary_job_name" not in archive.json()["person"]


@pytest.mark.parametrize("status,start,end,actual,expected", [
    ("active", -10, None, -5, -5), ("pending_start", -5, None, None, -5),
    ("pending_start", 5, None, None, None), ("withdrawn", -5, None, None, None),
    ("terminated", -5, -1, None, None), ("terminated", -5, 0, None, -5),
    ("active", -5, None, 5, None),
])
async def test_employment_date_boundaries(db_session, status, start, end, actual, expected):
    person, employment = await person_employment(db_session, status=status, start=start, end=end, actual=actual)
    result = (await summarize_person_page(db_session, [person], today()))[0]
    assert result.hire_date == (today()+timedelta(days=expected) if expected is not None else None)
    assert result.primary_organization_name is None
    assert result.primary_job_name is None


async def test_only_current_primary_assignment_and_current_version_names(db_session):
    organization, job = await domain(db_session)
    person, employment = await person_employment(db_session)
    for relation, start, end, version in [("primary", -8, 0, 1), ("primary", 1, None, 2), ("concurrent", -1, None, 3)]:
        db_session.add(EmploymentAssignment(employment_id=employment.id, organization_id=organization.id,
            job_id=job.id, relation_type=relation, effective_from=today()+timedelta(days=start),
            effective_to=today()+timedelta(days=end) if end is not None else None, version=version))
    await db_session.flush()
    result = (await summarize_person_page(db_session, [person], today()))[0]
    assert result.primary_organization_name == "当前部门"
    assert result.primary_job_name == "当前职位"


async def test_rehire_does_not_use_old_assignment(db_session):
    organization, job = await domain(db_session)
    person, old = await person_employment(db_session, start=-100, end=-20, status="terminated")
    current = Employment(person_id=person.id, employee_type_code="REGULAR", status="active", planned_start_date=today()-timedelta(days=5))
    db_session.add_all([current, EmploymentAssignment(employment_id=old.id, organization_id=organization.id,
        job_id=job.id, relation_type="primary", effective_from=today()-timedelta(days=100))])
    await db_session.flush()
    result = (await summarize_person_page(db_session, [person], today()))[0]
    assert result.hire_date == today()-timedelta(days=5)
    assert result.primary_organization_name is None


async def test_legacy_job_and_missing_current_version(db_session):
    organization, job = await domain(db_session)
    person, employment = await person_employment(db_session)
    legacy = JobCatalog(code=uuid4().hex, name="旧职位", effective_from=today()-timedelta(days=10))
    db_session.add(legacy)
    await db_session.flush()
    assignment = EmploymentAssignment(employment_id=employment.id, organization_id=organization.id,
        job_id=legacy.id, relation_type="primary", effective_from=today()-timedelta(days=5))
    db_session.add(assignment)
    await db_session.flush()
    assert (await summarize_person_page(db_session, [person], today()))[0].primary_job_name == "旧职位"
    db_session.add(JobCatalogVersion(job_id=legacy.id, version=1, name="仅未来版本", effective_from=today()+timedelta(days=1), change_reason="synthetic"))
    await db_session.flush()
    assert (await summarize_person_page(db_session, [person], today()))[0].primary_job_name is None


async def test_query_count_is_constant_per_page(db_session):
    organization, job = await domain(db_session)
    people = []
    for _ in range(5):
        person, employment = await person_employment(db_session)
        people.append(person)
        db_session.add(EmploymentAssignment(employment_id=employment.id, organization_id=organization.id,
            job_id=job.id, relation_type="primary", effective_from=today()-timedelta(days=5)))
    await db_session.flush()
    connection = await db_session.connection()
    queries = []
    def capture(conn, cursor, statement, parameters, context, executemany):
        queries.append(statement)
    event.listen(connection.sync_connection, "before_cursor_execute", capture)
    try:
        await summarize_person_page(db_session, people[:1], today())
        one_count = len(queries)
        queries.clear()
        await summarize_person_page(db_session, people, today())
        assert len(queries) == one_count == 6
    finally:
        event.remove(connection.sync_connection, "before_cursor_execute", capture)


async def test_list_permissions_pagination_and_no_employment(business_client, admin_token, restricted_token, db_session):
    people = [Person(legal_name="synthetic", display_name=f"list-test-{i}") for i in range(3)]
    db_session.add_all(people)
    await db_session.flush()
    path = "/api/v1/workforce/persons?search=list-test-&limit=1&offset=1"
    assert (await business_client.get(path)).status_code == 401
    assert (await business_client.get(path, headers={"Authorization": f"Bearer {restricted_token}"})).status_code == 403
    response = await business_client.get(path, headers={"Authorization": f"Bearer {admin_token}"})
    assert response.status_code == 200, response.text
    assert response.json()["total"] == 3 and len(response.json()["items"]) == 1
    assert response.json()["items"][0]["hire_date"] is None


async def test_due_organization_plan_projection_excludes_future_cancelled_and_stale(db_session):
    organization, job = await domain(db_session)
    person, employment = await person_employment(db_session)
    db_session.add(EmploymentAssignment(employment_id=employment.id, organization_id=organization.id,
        job_id=job.id, relation_type="primary", effective_from=today()-timedelta(days=5)))
    for name, offset, status, expected in [
        ("旧计划", -2, "planned", 1), ("今日名称", 0, "planned", 2),
        ("已取消", 0, "cancelled", 3), ("未来计划", 1, "planned", 4),
        ("乱序低版本", 0, "planned", 1),
    ]:
        db_session.add(OrganizationEvent(organization_id=organization.id, event_type="VERSION_CHANGE", status=status,
            effective_date=today()+timedelta(days=offset), expected_version=expected, idempotency_key=uuid4(),
            payload={"name": name}, change_reason="synthetic"))
    await db_session.flush()
    result = (await summarize_person_page(db_session, [person], today()))[0]
    assert result.primary_organization_name == "今日名称"
    current = await db_session.scalar(select(OrganizationVersion).where(OrganizationVersion.organization_id == organization.id, OrganizationVersion.version == 1))
    current.version = 3
    current.name = "最新已生效名称"
    await db_session.flush()
    assert (await summarize_person_page(db_session, [person], today()))[0].primary_organization_name == "最新已生效名称"
