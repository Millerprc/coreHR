# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ATS-WAVE1: validate requisition data and prevent legacy state writes on ATS records."""
from datetime import date, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from hris.modules.platform.models import DataDictionary, DataDictionaryItem
from hris.modules.workforce.models import JobCatalog, Organization, OrganizationType, OrganizationVersion, RecruitmentRequest


@pytest.mark.asyncio
async def test_ats_draft_reference_validation_and_publication_gate(business_client, lifecycle_admin_token, db_session, campus_batch_code):
    today = date.today()
    org = Organization(code="ATS-SYNTH-ORG")
    job = JobCatalog(code="ATS-SYNTH-JOB", name="合成职位", effective_from=today - timedelta(days=7), status="active")
    kind = OrganizationType(code="ATS-SYNTH-TYPE", name="合成部门类型")
    db_session.add_all([org, job, kind])
    await db_session.flush()
    db_session.add(OrganizationVersion(organization_id=org.id, organization_type_id=kind.id, name="合成部门",
        effective_from=today - timedelta(days=7), status="active", change_reason="测试"))
    await db_session.flush()
    hdr = {"Authorization": "Bearer " + lifecycle_admin_token}
    url = "/api/v1/lifecycle/ats-recruitment-requests"
    body = dict(organization_id=str(org.id), job_id=str(job.id), requested_count=3,
        recruitment_type_code="SOCIAL", reason="合成需求", valid_from=today.isoformat(),
        valid_to=(today + timedelta(days=10)).isoformat(), position_title="合成职位", jd="合成岗位说明",
        salary_min="10000", salary_max="15000", currency="CNY", salary_period="month")
    async def create(**overrides):
        return await business_client.post(url, headers=hdr, json={**body, **overrides})
    from hris.modules.workforce.models import Person, Employment
    people = [Person(employee_number=f"95820{i}", legal_name=f"合成领导{i}", display_name=f"联系人{i}") for i in range(4)]
    db_session.add_all(people)
    await db_session.flush()
    engagements = [Employment(person_id=p.id, planned_start_date=today-timedelta(days=10),
                    employee_type_code="REGULAR", status="active" if i != 3 else "pending_start")
                   for i,p in enumerate(people)]
    db_session.add_all(engagements)
    await db_session.flush()
    ids = [str(p.id) for p in people]
    picker = "/api/v1/lifecycle/ats-options/persons"
    for needle in ["95820", "合成领导"]:
        found = (await business_client.get(picker, headers=hdr, params={"q":needle,"limit":2})).json()
        assert found["total"] == 3 and len(found["items"]) == 2
        assert set(found["items"][0]) == {"id", "employee_number", "name"}
    assert (await business_client.get(picker)).status_code == 401
    from hris.modules.workflow.ats_request_contacts import change_contact_labels
    assert await change_contact_labels(db_session, {}, set()) == {}
    assert await change_contact_labels(db_session, {"leader_person_ids":[]}, set()) == {"leader_person_names":[]}
    for field in ("leader_person_ids", "hrg_person_ids"):
        for invalid in (ids, [ids[0], ids[0]], [ids[3]], [str(uuid4())]):
            assert (await create(**{field:invalid})).status_code == 422
    created = await create(leader_person_ids=ids[:3], hrg_person_ids=[ids[2],ids[0]])
    assert created.status_code == 201, created.text
    assert [p["id"] for p in created.json()["hrg_persons"]] == [ids[2], ids[0]]
    req = created.json()["id"]
    engagements[0].status = "ended"
    await db_session.flush()
    detail = (await business_client.get("/api/v1/lifecycle/recruitment-requests/"+req, headers=hdr)).json()
    assert detail["leader_persons"][0]["name"] == people[0].display_name
    edited = await business_client.put(url+"/"+req, headers=hdr, json=body | {"hrg_person_ids":[]})
    assert edited.status_code == 200, edited.text
    assert edited.json()["leader_person_ids"] == ids[:3] and not edited.json()["hrg_person_ids"]
    assert (await create(status="approved")).status_code == 422
    cities=(await business_client.get("/api/v1/ats/dictionaries/WORK_LOCATION/items",headers=hdr)).json()["items"]
    assert {"北京","上海","深圳","杭州","香港"}.issubset({c["name"] for c in cities if c["is_active"]})
    assert (await create(work_location_codes=["UNKNOWN_CITY"])).status_code==422
    assert (await create(work_location_codes=["BEIJING","BEIJING"])).status_code==422
    multiple=await create(work_location_codes=["SHANGHAI","BEIJING"])
    assert multiple.status_code==201 and multiple.json()["work_location_codes"]==["SHANGHAI","BEIJING"]
    assert (await create(recruitment_type_code="MISSING")).status_code == 422
    assert (await create(recruitment_type_code="CAMPUS")).status_code == 422
    assert (await create(campus_batch_code="CAMPUS_2027")).status_code == 422
    assert (await create(recruitment_type_code="CAMPUS", campus_batch_code="UNKNOWN")).status_code == 422
    campus = await create(recruitment_type_code="CAMPUS", campus_batch_code=campus_batch_code)
    assert campus.status_code == 201 and campus.json()["campus_batch_code"] == campus_batch_code
    batches_url = "/api/v1/ats/dictionaries/CAMPUS_BATCH/items"
    batches = (await business_client.get(batches_url, headers=hdr)).json()["items"]
    batch = next(b for b in batches if b["code"] == campus_batch_code)
    assert (await business_client.patch(batches_url + "/" + batch["id"], headers=hdr,
                                        json={"is_active": False})).status_code == 409
    # 未来批次可筹备草稿，不能通过修改已发布需求提前上线。
    from hris.modules.workflow.ats_campus import business_day
    upcoming_start = (business_day()+timedelta(days=5)).isoformat()
    upcoming_end = (business_day()+timedelta(days=7)).isoformat()
    batch_url = "/api/v1/ats/campus-batches"
    spec = dict(code="SYNTH_FUTURE", name="合成秋招", season="autumn", is_active=True,
                valid_from=upcoming_start, valid_to=upcoming_end)
    assert (await business_client.post(batch_url, headers=hdr, json=spec|{"valid_from":upcoming_end, "valid_to":upcoming_start})).status_code==422
    new = await business_client.post(batch_url, headers=hdr, json=spec)
    assert new.status_code==201 and new.json()["status"]=="upcoming" and new.json()["employment_type"]=="regular", new.text
    assert (await business_client.post(batch_url, headers=hdr, json=spec)).status_code==409
    values = dict(recruitment_type_code="CAMPUS", campus_batch_code=spec["code"], valid_from=upcoming_start, valid_to=upcoming_end)
    assert (await create(**(values|{"valid_from":today.isoformat()}))).status_code==422
    future = await create(**values)
    assert future.status_code==201, future.text
    live = await db_session.get(RecruitmentRequest, UUID(future.json()["id"]))
    # Seed only the approval receipt so the public API publication guard is tested even without the private workflow engine.
    from hris.modules.bpms.models import BPMSSubmission, BPMSVersion
    actor = uuid4()
    version = BPMSVersion(code="CAMPUS_TEST_APPROVAL", version=1, status="published", definition={}, created_by=actor)
    db_session.add(version)
    await db_session.flush()
    approval = BPMSSubmission(version_id=version.id, created_by=actor, idempotency_key=uuid4(), checksum="test",
                              values={}, submitted_values={})
    db_session.add(approval)
    await db_session.flush()
    live.status, live.bpms_submission_id = "approved", approval.id
    await db_session.flush()
    publish_url = f"{url}/{live.id}/publish"
    premature = await business_client.post(publish_url, headers=hdr)
    assert premature.status_code==422 and premature.json()["code"]=="ATS_BATCH_INACTIVE"
    live.status = "published"
    await db_session.flush()
    edit_future = await business_client.put(f"{url}/{live.id}", params={"expected_revision":live.revision}, headers=hdr, json=body|values)
    assert edit_future.status_code==422 and edit_future.json()["code"]=="ATS_BATCH_INACTIVE"
    live.status = "approved"
    await db_session.flush()
    edit_batch = {key: value for key, value in spec.items() if key != "code"}
    opened = await business_client.put(batch_url+"/"+spec["code"], headers=hdr,
                                       json=edit_batch|{"valid_from":business_day().isoformat(), "expected_etag":new.json()["etag"]})
    assert opened.json()["status"]=="active"
    assert (await business_client.post(publish_url, headers=hdr)).status_code==200
    assert (await create(salary_max="5000")).status_code == 422
    assert (await create(valid_to=(today - timedelta(days=1)).isoformat())).status_code == 422
    good = await create()
    assert good.status_code == 201, good.text
    rid = good.json()["id"]
    for kind, code in (("organizations", org.code), ("jobs", job.code)):
        options = await business_client.get("/api/v1/lifecycle/ats-options/" + kind, headers=hdr)
        assert options.status_code == 200, options.text
        entry = next(r for r in options.json()["items"] if r["code"] == code)
        assert set(entry) == {"code", "name", "id"}
    reference = await business_client.get(f"{url}/{rid}/headcount-reference", headers=hdr)
    assert reference.status_code == 200 and reference.json()["items"] == []
    assert good.json()["bpms_submission_id"] is None and good.json()["status"] == "draft"
    assert good.json()["recruitment_type_code"] == "SOCIAL"
    old_url = "/api/v1/lifecycle/recruitment-requests/" + rid
    assert (await business_client.patch(old_url, headers=hdr, json={"status":"submitted","change_reason":"不可绕过审批"})).status_code == 409
    assert (await business_client.post(f"{url}/{rid}/publish", headers=hdr)).status_code == 409
    edit = await business_client.put(f"{url}/{rid}", headers=hdr, json={**body, "position_title":"新标题"})
    assert edit.status_code == 200 and edit.json()["position_title"] == "新标题"
    item = await db_session.scalar(select(DataDictionaryItem).join(DataDictionary)
        .where(DataDictionary.code == "RECRUITMENT_TYPE", DataDictionaryItem.code == "SOCIAL"))
    item.is_active = False
    await db_session.flush()
    assert (await create()).status_code == 422
    record = await db_session.get(RecruitmentRequest, UUID(rid))
    record.status = "submitted"
    await db_session.flush()
    assert (await business_client.put(f"{url}/{rid}", headers=hdr, json=body)).status_code == 409
