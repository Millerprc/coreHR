# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import pytest
from .ats_resume_helpers import received_pdf
from .test_ats_interview_gate import setup_records
from .test_personnel_record_api import _configure_synthetic_keys
from hris.modules.workflow.ats_resume_files import persist, manifest


@pytest.mark.asyncio
async def test_registration_only_uses_received_material(business_client, admin_token, restricted_token, db_session, monkeypatch):
    _configure_synthetic_keys(monkeypatch)
    candidate, jobs = await setup_records(db_session)
    auth = {"Authorization":"Bearer "+admin_token}
    path = f"/api/v1/lifecycle/candidates/{candidate.id}/received-resumes"
    application = {"candidate_id":str(candidate.id),"recruitment_request_id":str(jobs[0].id)}
    assert (await business_client.get(path,headers={"Authorization":"Bearer "+restricted_token})).status_code == 403
    key = await received_pdf(business_client, auth, candidate.id)
    items = await manifest(db_session,candidate.id)
    await persist(db_session,candidate.id,[*items,{"id":"cvprivate","name":"未投递.pdf"}])
    assert [i["id"] for i in (await business_client.get(path,headers=auth)).json()["items"]] == [key]
    for fields in ({}, {"resume_id":"cvprivate"}):
        r = await business_client.post("/api/v1/lifecycle/applications",headers=auth,json={**application,**fields})
        assert r.status_code == 422
    r = await business_client.post("/api/v1/lifecycle/applications",headers=auth,json={**application,"resume_id":key})
    assert r.status_code == 201 and r.json()["attempt_no"] == 1 and r.json()["has_resume_file"]
    assert (await business_client.delete(path+"/cvprivate",headers=auth)).status_code == 404
    assert (await business_client.delete(path+"/"+key,headers=auth)).status_code == 204
    snapshot = await business_client.get(f"/api/v1/lifecycle/applications/{r.json()['id']}/submitted-resume",headers=auth)
    assert snapshot.status_code == 200 and snapshot.content == b"%PDF-1.4\nsynthetic\n%%EOF"
