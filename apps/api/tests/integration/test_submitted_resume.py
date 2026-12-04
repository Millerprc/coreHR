# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import base64
from uuid import UUID, uuid4
from datetime import timedelta
import pytest
from sqlalchemy import select, func
from hris.core.business_calendar import business_date
from hris.core.config import get_settings
from hris.modules.workflow.ats_portal_models import PortalIdentity
from hris.modules.workflow.ats_profile import save
from hris.modules.workflow.ats_resume_files import persist
from hris.modules.workflow.models import JobApplication, SubmittedResume
from hris.modules.workforce.models import RecruitmentRequest
from .test_lifecycle_scenarios import seed
from .test_personnel_record_api import _configure_synthetic_keys


@pytest.mark.asyncio
async def test_bulk_immutable_material(business_client,db_session,admin_token,restricted_token,monkeypatch):
    _configure_synthetic_keys(monkeypatch)
    config=get_settings()
    for k,v in {"ats_demo_enabled":True,"app_env":"test","ats_demo_accounts":{"00011111111":"123456"}}.items():
        monkeypatch.setattr(config,k,v)
    root="/api/v1/ats/portal"
    login=await business_client.post(root+"/login",json={"phone":"00011111111","code":"123456"})
    candidate={"Authorization":"Bearer "+login.json()["token"]}
    actor=(await db_session.get(PortalIdentity,"00011111111")).candidate_id
    raw=b"%PDF-1.4 synthetic snapshot"
    await save(db_session,actor,"cv123",base64.b64encode(raw).decode())
    await persist(db_session,actor,[{"id":"cv123","name":"original.pdf","updated_at":None}])
    _,_,refs=await seed(db_session,admin_token)
    day=business_date()
    records=[RecruitmentRequest(request_number=uuid4().hex,requested_count=1,reason="测试",status="published",
        organization_id=UUID(refs["organization_id"]),job_id=UUID(refs["job_id"]),recruitment_type_code="SOCIAL",
        position_title="测试",valid_from=day,valid_to=day+timedelta(days=1)) for _ in range(3)]
    db_session.add_all(records);await db_session.flush()
    async def apply(ids,key,choices=None,success=True):
        result=await business_client.post(root+"/applications",headers=candidate,json={"request_ids":ids,"idempotency_key":key,
            **({"resume_choices":choices} if choices is not None else {})})
        assert result.status_code==200,result.text
        assert all(item["success"] is success for item in result.json()["items"]), result.text
    key=str(uuid4())
    put=await business_client.put(root+"/profile/resume",headers=candidate,json={"schema_version":2,"basic":{"legal_name":"原版姓名"}})
    assert put.status_code==204
    ids=[str(r.id) for r in records[:2]]
    choices={ids[0]:"cv123",ids[1]:"online"}
    options=await business_client.get(root+"/resume-options",headers=candidate)
    assert options.json()["items"]==[{"id":"cv123","name":"original.pdf","is_default":True},{"id":"online","name":"在线简历","is_default":False}]
    await apply(ids,key,choices)
    await apply(ids,key,choices)
    conflict=await business_client.post(root+"/applications",headers=candidate,json={
        "request_ids":ids,"idempotency_key":key,"resume_choices":{ids[0]:"online",ids[1]:"online"}})
    assert conflict.status_code==409
    await apply([str(records[2].id)],str(uuid4()),{str(records[2].id):"cv_not_owned"},success=False)
    assert (await business_client.put(root+"/resume-files/cv123",headers=candidate,json={"name":"new.pdf"})).status_code==200
    assert (await business_client.delete(root+"/resume-files/cv123",headers=candidate)).status_code==204
    assert (await business_client.put(root+"/profile/resume",headers=candidate,json={"schema_version":2,"basic":{"legal_name":"新版姓名"}})).status_code==204
    assert (await business_client.delete(root+"/profile/resume",headers=candidate)).status_code==204
    await apply([str(records[2].id)],str(uuid4()),success=False)
    rows=(await db_session.scalars(select(JobApplication).where(JobApplication.candidate_id==actor))).all()
    assert len(rows)==2 and len({r.resume_snapshot_id for r in rows if r.has_resume_file})==2
    assert await db_session.scalar(select(func.count()).select_from(SubmittedResume))==2
    for row in rows:
        path=f"/api/v1/lifecycle/applications/{row.id}/submitted-resume"
        assert (await business_client.get(path,headers=candidate)).status_code==401
        assert (await business_client.get(path,headers={"Authorization":"Bearer "+restricted_token})).status_code==403
        download=await business_client.get(path,headers={"Authorization":"Bearer "+admin_token})
        if row.recruitment_request_id==records[1].id:
            assert download.status_code==200 and "姓名：原版姓名" in download.text and "新版姓名" not in download.text
        else:
            assert download.status_code==200 and download.content==raw
            assert "original.pdf" in download.headers["Content-Disposition"]

