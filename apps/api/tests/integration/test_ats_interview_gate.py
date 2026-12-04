# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ATS: an interview reserves one candidate, not every application stage; withdrawals allow at most three attempts."""
import asyncio
from datetime import date, timedelta
from uuid import uuid4

import pytest
from .ats_resume_helpers import received_pdf
from .test_personnel_record_api import _configure_synthetic_keys
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.errors import ApiError
from hris.modules.workforce.models import AuditLog, JobCatalog, Organization, RecruitmentRequest
from hris.modules.workflow.extended_schemas import JobApplicationUpdate
from hris.modules.workflow.extended_service import LifecycleService
from hris.modules.workflow.models import Candidate, JobApplication
from hris.modules.workflow.ats_message_model import PortalMessage

pytestmark = pytest.mark.asyncio
PATH = "/api/v1/lifecycle/applications"


async def test_application_cards_count_attempts_across_pages(business_client, db_session, admin_token):
    from datetime import UTC, datetime
    from hris.modules.workforce.models import OrganizationType, OrganizationVersion

    candidate, requests = await setup_records(db_session)
    stamp = datetime(2026, 7, 1, 16, 30, tzinfo=UTC)
    dept_type = OrganizationType(code="ATS-TEST-TYPE", name="合成部门")
    db_session.add(dept_type)
    await db_session.flush()
    db_session.add(OrganizationVersion(organization_id=requests[0].organization_id, organization_type_id=dept_type.id,
                   version=1, name="时点部门", effective_from=date(2026, 7, 2)))
    requests[0].position_title = "发布职位名"
    requests[1].recruitment_type_code = None
    rows = [JobApplication(candidate_id=candidate.id, recruitment_request_id=requests[i % 2].id,
                           status=state, attempt_no=i//2+1, created_at=stamp)
            for i, state in enumerate(["withdrawn", "screening", "rejected", "offer_declined", "interview"])]
    db_session.add_all(rows)
    await db_session.flush()
    headers = {"Authorization": "Bearer " + admin_token}
    async def page(**filters):
        return await business_client.get(PATH, headers=headers, params={"candidate_id": str(candidate.id), **filters})
    first = (await page(limit=1)).json()
    assert first["total"] == 5 and len(first["items"]) == 1
    assert first["stage_counts"] == {"all":5, "active":0, "screening":1, "interview":1, "offer":0, "hired":0, "ended":3}
    closed = (await page(stage_group="ended", limit=1, offset=1)).json()
    ended = sorted((r.id for r in rows if r.status in ("withdrawn","rejected","offer_declined")), reverse=True)
    assert closed["total"] == 3 and closed["items"][0]["id"] == str(ended[1])
    assert closed["stage_counts"] == first["stage_counts"]
    opened = (await page(stage_group="screening")).json()["items"][0]
    assert opened["paused"] and opened["is_legacy_request"] and opened["job_title"] == "合成职位1"
    r = (await page(stage_group="interview")).json()["items"][0]
    assert r["candidate_name"] == candidate.display_name and r["request_number"] == requests[0].request_number
    assert r["organization_name"] == "时点部门" and r["job_title"] == "发布职位名"
    assert datetime.fromisoformat(r["applied_at"]) == stamp and r["attempt_no"] == 3
    assert (await page(stage_group="unknown")).status_code == 422
    assert (await business_client.get(PATH)).status_code == 401


async def setup_records(db):
    org = Organization(code="ATS-GATE")
    candidate = Candidate(candidate_number="ATS-GATE", display_name="合成候选人", status="active")
    jobs = [JobCatalog(code=f"ATS-GATE-{i}", name=f"合成职位{i}", effective_from=date.today(), status="active")
            for i in range(3)]
    db.add_all([org, candidate, *jobs])
    await db.flush()
    reqs = [RecruitmentRequest(request_number=f"ATS-GATE-{i}", organization_id=org.id, job_id=job.id,
        recruitment_type_code="SOCIAL", status="published", reason="测试", requested_count=1,
        valid_from=date.today() - timedelta(days=1), valid_to=date.today() + timedelta(days=7))
        for i, job in enumerate(jobs)]
    db.add_all(reqs)
    await db.flush()
    return candidate, reqs


@pytest.mark.parametrize("release", ["rejected", "withdrawn", "offer_declined"])
async def test_paused_applications_keep_stage_and_resume(release, business_client, admin_token, db_session, monkeypatch):
    _configure_synthetic_keys(monkeypatch)
    candidate, reqs = await setup_records(db_session)
    headers = {"Authorization": "Bearer " + admin_token}
    resume_id = await received_pdf(business_client,headers,candidate.id)
    async def apply(index):
        return await business_client.post(PATH, headers=headers, json={
            "candidate_id": str(candidate.id), "recruitment_request_id": str(reqs[index].id),"resume_id":resume_id})
    async def move(app_id, status):
        return await business_client.patch(f"{PATH}/{app_id}", headers=headers, json={
            "status": status, "current_stage": status, "change_reason": "合成流转"})
    async def read(app_id):
        return (await business_client.get(f"{PATH}/{app_id}", headers=headers)).json()
    first, second = (await apply(0)).json()["id"], (await apply(1)).json()["id"]
    assert (await move(second, "screening")).status_code == 200
    assert (await move(first, "interview")).status_code == 200
    assert (await read(first))["paused"] is False
    assert (await apply(2)).json()["code"] == "CANDIDATE_INTERVIEW_BUSY"
    assert (await move(second, "interview")).json()["code"] == "CANDIDATE_INTERVIEW_BUSY"
    if release == "offer_declined":
        assert (await move(first, "offer")).status_code == 200
        assert (await apply(2)).json()["code"] == "CANDIDATE_INTERVIEW_BUSY"
    paused = await read(second)
    titles = list(await db_session.scalars(select(PortalMessage.title).where(PortalMessage.candidate_id == candidate.id)))
    assert titles.count("应聘已暂停") == 1
    assert (paused["status"], paused["current_stage"], paused["paused"]) == ("screening", "screening", True)
    assert (await move(first, release)).status_code == 200
    resumed = await read(second)
    titles = list(await db_session.scalars(select(PortalMessage.title).where(PortalMessage.candidate_id == candidate.id)))
    assert titles.count("应聘已恢复") == 1
    assert (resumed["status"], resumed["current_stage"], resumed["paused"]) == ("screening", "screening", False)
    assert (await apply(2)).status_code == 201
    assert (await move(second, "interview")).status_code == 200


async def test_disabled_interview_stage_cannot_be_entered(business_client, admin_token, db_session, monkeypatch):
    _configure_synthetic_keys(monkeypatch)
    candidate, reqs = await setup_records(db_session)
    headers = {"Authorization": "Bearer " + admin_token}
    stage_path = "/api/v1/ats/dictionaries/RECRUITMENT_STAGE/items"
    stages = (await business_client.get(stage_path, headers=headers)).json()["items"]
    stage = next(row for row in stages if row["code"] == "INTERVIEW")
    path = stage_path + "/" + stage["id"]
    app = (await business_client.post(PATH, headers=headers, json={"candidate_id": str(candidate.id),
                         "recruitment_request_id": str(reqs[0].id),"resume_id":await received_pdf(business_client,headers,candidate.id)})).json()
    assert (await business_client.patch(path, headers=headers, json={"is_active":False})).status_code == 200
    change = {"status":"interview", "change_reason":"安排测试面试"}
    assert (await business_client.patch(PATH + "/" + app["id"], headers=headers, json=change)).json()["code"] == "ATS_STAGE_DISABLED"
    assert (await business_client.patch(path, headers=headers, json={"is_active":True, "name":"业务面谈"})).status_code == 200
    assert (await business_client.patch(PATH + "/" + app["id"], headers=headers, json=change)).status_code == 200
    assert (await business_client.get(PATH + "/" + app["id"], headers=headers)).json()["stage_label"] == "业务面谈"
    assert (await business_client.patch(path, headers=headers, json={"is_active":False})).status_code == 409


async def test_three_successful_attempts_per_request(business_client, admin_token, db_session, monkeypatch):
    _configure_synthetic_keys(monkeypatch)
    candidate, reqs = await setup_records(db_session)
    reqs[1].job_id = reqs[0].job_id  # Different requisitions for the same job.
    await db_session.flush()
    headers = {"Authorization": "Bearer " + admin_token}
    async def apply(req):
        return await business_client.post(PATH, headers=headers, json={
            "candidate_id": str(candidate.id), "recruitment_request_id": str(req.id),"resume_id":resume_id})
    resume_id = await received_pdf(business_client,headers,candidate.id)
    for attempt, req in [(1, reqs[0]), (1, reqs[1]), (2, reqs[0]), (3, reqs[0])]:
        result = await apply(req)
        assert result.status_code == 201 and result.json()["attempt_no"] == attempt
        assert (await apply(req)).status_code == 409  # repeated click doesn't use another attempt
        assert (await business_client.patch(f"{PATH}/{result.json()['id']}", headers=headers, json={
            "status": "withdrawn", "change_reason": "本人撤回"})).status_code == 200
    assert (await apply(reqs[0])).json()["code"] == "APPLICATION_LIMIT_REACHED"
    listed = (await business_client.get(PATH, params={"candidate_id": str(candidate.id)}, headers=headers)).json()
    assert listed["total"] == 4 and {r["status"] for r in listed["items"]} == {"withdrawn"}
    assert (await apply(reqs[1])).json()["attempt_no"] == 2


async def test_legacy_hire_respects_other_interview_even_for_historical_conflicts(business_client, admin_token, db_session):
    candidate, reqs = await setup_records(db_session)
    reqs[0].recruitment_type_code = None
    offer, interview = [JobApplication(candidate_id=candidate.id, recruitment_request_id=req.id,
        status=state, current_stage=state) for req, state in zip(reqs, ("offer", "interview"))]
    db_session.add_all([offer, interview])
    await db_session.flush()
    result = await business_client.post(f"{PATH}/{offer.id}/hire", headers={"Authorization":"Bearer " + admin_token}, json={
        "idempotency_key": str(uuid4()), "planned_start_date": date.today().isoformat(), "employee_type_code":"FORMAL",
        "contract_legal_entity_id": str(uuid4()), "reason":"模拟旧系统异常记录"})
    assert result.status_code == 409 and result.json()["code"] == "CANDIDATE_INTERVIEW_BUSY", result.text


async def test_simultaneous_interviews_allocate_one_slot(test_engine):
    # The fixture refuses a non-test database. Separate connections use only this private schema.
    schema = "ats_gate_test_" + uuid4().hex
    scoped = test_engine.execution_options(schema_translate_map={None: schema})
    async with test_engine.begin() as db:
        await db.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    try:
        async with scoped.begin() as db:
            for table in ("candidates", "job_applications", "audit_logs", "application_hire_conversions",
                          "employments", "data_dictionaries", "data_dictionary_items", "ats_portal_messages"):
                await db.exec_driver_sql(f'CREATE TABLE "{schema}"."{table}" (LIKE public."{table}" INCLUDING ALL)')
            for table in ("data_dictionaries", "data_dictionary_items"):
                await db.exec_driver_sql(f'INSERT INTO "{schema}"."{table}" SELECT * FROM public."{table}"')
        actor = uuid4()
        async with AsyncSession(scoped, expire_on_commit=False) as db, db.begin():
            candidate = Candidate(candidate_number="SYNTH", display_name="合成并发", status="active")
            db.add(candidate)
            await db.flush()
            records = [JobApplication(candidate_id=candidate.id, recruitment_request_id=uuid4(), status="screening") for _ in range(2)]
            db.add_all(records)
            await db.flush()
            ids = [r.id for r in records]
        barrier = asyncio.Barrier(2)
        async def advance(row_id):
            async with AsyncSession(scoped) as db, db.begin():
                pid = await db.scalar(text("select pg_backend_pid()"))
                await barrier.wait()
                try:
                    result = await LifecycleService(db, actor_id=actor, trace_id="synthetic-race").update_application(
                        row_id, JobApplicationUpdate(status="interview", change_reason="合成并发"))
                    return pid, result.status
                except ApiError as error:
                    return pid, error.code
        results = await asyncio.wait_for(asyncio.gather(*(advance(i) for i in ids), return_exceptions=True), 20)
        for result in results:
            if isinstance(result, BaseException):
                raise result
        assert len({pid for pid, _ in results}) == 2
        assert {state for _, state in results} == {"interview", "CANDIDATE_INTERVIEW_BUSY"}
        async with AsyncSession(scoped) as db:
            assert await db.scalar(select(func.count()).select_from(JobApplication).where(JobApplication.status == "interview")) == 1
    finally:
        async with test_engine.begin() as db:
            await db.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
