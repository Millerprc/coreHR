# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""校招从已维护批次读取；内推归社招频道；历史空批次不推测年份。"""
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from hris.core.config import get_settings
from hris.modules.workforce.models import RecruitmentRequest
from .test_lifecycle_scenarios import seed


@pytest.mark.asyncio
async def test_channel_and_configured_batch(business_client, db_session, admin_token, monkeypatch, campus_batch_code):
    from .test_personnel_record_api import _configure_synthetic_keys
    _configure_synthetic_keys(monkeypatch)
    root = "/api/v1/ats/portal"
    config = get_settings()
    for name, value in {"ats_demo_enabled": True, "app_env":"test", "ats_demo_accounts":{"13600002222":"123456"}}.items():
        monkeypatch.setattr(config, name, value)
    login = await business_client.post(root + "/login", json={"phone":"13600002222","code":"123456"})
    hdr = {"Authorization":"Bearer "+login.json()["token"]}
    assert (await business_client.put(root+"/profile/resume",headers=hdr,
                                      json={"schema_version":2,"basic":{"legal_name":"校招测试"}})).status_code==204
    _, _, refs = await seed(db_session, admin_token)
    for kind, batch in [("CAMPUS", campus_batch_code), ("CAMPUS", None), ("SOCIAL", None), ("REFERRAL", None)]:
        db_session.add(RecruitmentRequest(request_number=uuid4().hex, requested_count=1, reason="合成测试", status="published",
            organization_id=UUID(refs["organization_id"]), job_id=UUID(refs["job_id"]), recruitment_type_code=kind,
            campus_batch_code=batch, work_location_codes=["BEIJING","SHANGHAI"] if batch else [], position_title="合成职位", valid_from=date.today()-timedelta(days=1),
            valid_to=date.today()+timedelta(days=10), published_at=datetime.now(UTC)))
    await db_session.flush()
    options = (await business_client.get(root+"/campus-batches",headers=hdr)).json()["items"]
    label = next(i["name"] for i in options if i["code"] == campus_batch_code)
    async def jobs(**params):
        return (await business_client.get(root+"/jobs",params=params,headers=hdr)).json()["items"]
    campus = await jobs(type_code="CAMPUS",campus_batch_code=campus_batch_code)
    assert len(campus)==1 and campus[0]["campus_batch_name"]==label and campus[0]["published_at"]
    assert campus[0]["work_locations"]==[{"code":"BEIJING","name":"北京"},{"code":"SHANGHAI","name":"上海"}]
    assert len(await jobs(work_location_code="BEIJING"))==1
    assert not await jobs(work_location_code="SHENZHEN")
    assert len(await jobs(type_code="CAMPUS"))==1
    assert {r["recruitment_type_code"] for r in await jobs(type_code="SOCIAL_CHANNEL")}=={"SOCIAL","REFERRAL"}

    # The effective opening is the intersection after a campaign is shortened: keep history, stop new applications.
    from hris.modules.workflow.ats_campus import business_day
    from hris.modules.workflow.ats_portal_models import PortalIdentity
    today = business_day()
    admin = {"Authorization": "Bearer "+admin_token}
    url = "/api/v1/ats/campus-batches/"+campus_batch_code
    body = dict(name="合成批次", is_active=True, season="spring",
                valid_from=today.isoformat(), valid_to=today.isoformat())
    batches = (await business_client.get("/api/v1/ats/campus-batches", headers=admin)).json()["items"]
    old = next(batch["etag"] for batch in batches if batch["code"] == campus_batch_code)
    assert (await business_client.put(url, headers=admin, json=body)).status_code==422
    disabled = await business_client.put(url, headers=admin, json=body|{"expected_etag":old, "is_active":False})
    assert disabled.status_code==200 and disabled.json()["status"]=="disabled"
    stale = await business_client.put(url, headers=admin, json=body|{"expected_etag":old})
    assert stale.status_code==409 and stale.json()["code"]=="ATS_BATCH_CONFLICT"
    assert not await jobs(type_code="CAMPUS")
    updated = await business_client.put(url, headers=admin, json=body|{"expected_etag":disabled.json()["etag"]})
    assert updated.status_code==200 and updated.json()["employment_type"]=="intern", updated.text
    remaining = await jobs(type_code="CAMPUS")
    assert len(remaining)==1 and remaining[0]["valid_to"]==today.isoformat()
    async def apply():
        return (await business_client.post(root+"/applications", headers=hdr,
            json={"request_ids":[campus[0]["id"]], "idempotency_key":str(uuid4())})).json()["items"][0]
    assert (await apply())["success"]
    yesterday = (today-timedelta(days=1)).isoformat()
    expired = await business_client.put(url, headers=admin, json=body|{"valid_from": yesterday, "valid_to": yesterday,
                                                                       "expected_etag":updated.json()["etag"]})
    assert expired.json()["status"]=="expired"
    assert not await jobs(type_code="CAMPUS")
    assert not (await apply())["success"]
    assert len((await business_client.get(root+"/applications", headers=hdr)).json()["items"])==1
    assert campus_batch_code not in {b["code"] for b in (await business_client.get(root+"/campus-batches", headers=hdr)).json()["items"]}
    identity = await db_session.get(PortalIdentity, "13600002222")
    from .ats_resume_helpers import received_pdf
    file_id = await received_pdf(business_client,admin,identity.candidate_id)
    denied = await business_client.post("/api/v1/lifecycle/applications", headers=admin,
        json={"candidate_id":str(identity.candidate_id), "recruitment_request_id":campus[0]["id"],"resume_id":file_id})
    assert denied.status_code==409 and denied.json()["code"]=="ATS_BATCH_INACTIVE", denied.text
    legacy = await db_session.get(RecruitmentRequest, UUID(campus[0]["id"]))
    legacy.valid_to = None
    await db_session.flush()
    denied = await business_client.post("/api/v1/lifecycle/applications", headers=admin,
        json={"candidate_id":str(identity.candidate_id), "recruitment_request_id":campus[0]["id"],"resume_id":file_id})
    assert denied.status_code==409 and denied.json()["code"]=="ATS_POSITION_UNAVAILABLE", denied.text
