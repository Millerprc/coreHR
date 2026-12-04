# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import json
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from hris.modules.platform.models import UserAccount
from hris.modules.workforce.models import JobDimension, JobDimensionVersion, Person
from hris.modules.workflow.ats_profile import save
from hris.modules.workflow.ats_submitted_resume import attach_selected
from hris.modules.workflow.models import JobApplication
from .test_ats_interview_gate import setup_records
from .test_personnel_record_api import _configure_synthetic_keys

BASE = "/api/v1/lifecycle/resume-screenings"


@pytest.mark.asyncio
async def test_assigned_screeners_use_frozen_application_and_distinct_reviews(
    business_client, db_session, admin_token, restricted_token, ssc_token, monkeypatch,
):
    _configure_synthetic_keys(monkeypatch)
    admin, leader, hrg = [{"Authorization": "Bearer " + token} for token in (admin_token, restricted_token, ssc_token)]
    candidate, reqs = await setup_records(db_session)
    people = [Person(legal_name=s, display_name=s) for s in ("测试领导", "测试HRG")]
    dim = JobDimension(code="SYNTH-LEVEL", dimension_type="LEVEL")
    db_session.add_all([*people, dim])
    await db_session.flush()
    for name, person in zip(("synthetic-viewer", "synthetic-ssc"), people, strict=True):
        account = await db_session.scalar(select(UserAccount).where(UserAccount.username == name))
        account.person_id = person.id
    reqs[0].leader_person_ids = [people[0].id]
    reqs[0].hrg_person_ids = [p.id for p in people]
    db_session.add(JobDimensionVersion(dimension_id=dim.id, name="合成有效职级", version=1,
        effective_from=date.today()-timedelta(days=1), change_reason="测试"))
    apps = [JobApplication(candidate_id=candidate.id, recruitment_request_id=r.id, status="active") for r in reqs[:2]]
    db_session.add_all(apps)
    await db_session.flush()
    for i, app in enumerate(apps):
        await save(db_session, candidate.id, "resume", json.dumps({"name": f"投递版本{i}"}))
        await attach_selected(db_session, candidate.id, [app], {app.recruitment_request_id: "online"})
    await save(db_session, candidate.id, "resume", json.dumps({"name": "最新草稿"}))
    await db_session.flush()
    path, other = [BASE + "/" + str(a.id) for a in apps]
    assert (await business_client.get(path)).status_code == 401
    assert (await business_client.get(other, headers=leader)).status_code == 403
    assert (await business_client.get(other+"/resume", headers=leader)).status_code == 403
    assert (await business_client.put(path+"/draft", headers=admin, json={})).status_code == 403
    assert not (await business_client.get(path, headers=admin)).json()["can_edit"]
    listing = (await business_client.get(BASE + "/mine", headers=leader)).json()
    assert listing["total"] == 1 and listing["items"][0]["application_id"] == str(apps[0].id)
    page = (await business_client.get(path, headers=leader)).json()
    assert page["can_edit"] and page["candidate_name"] == page["resume"]["online"]["name"] == "投递版本0"
    assert (await business_client.get(other, headers=admin)).json()["resume"]["online"]["name"] == "投递版本1"
    assert page["reviewers"][0]["is_self"] and page["reviewers"][0]["roles"] == ["leader", "hrg"]
    assert {"code":dim.code,"name":"合成有效职级"} in page["levels"]
    assert "投递版本0" in (await business_client.get(path+"/resume", headers=leader)).content.decode("utf-8-sig")
    fields = {"skill_score": 4, "management_score": 3, "match_result": "undecided", "level_code": dim.code,
              "salary_min_k": 8.25, "salary_max_k": 12, "skill_notes":"第一行\n第二行", "remarks":"合成内部备注"}
    assert (await business_client.put(path+"/draft", headers=leader, json=fields)).json()["status"] == "draft"
    assert (await business_client.get(path, headers=leader)).json()["own_review"]["skill_notes"] == fields["skill_notes"]
    assert (await business_client.get(path, headers=hrg)).json()["own_review"] is None
    for invalid in ({"skill_score":6},{"match_result":"maybe"},{"salary_min_k":15},{"salary_max_k":None},
                    {"skill_notes":"x"*3001}):
        assert (await business_client.post(path+"/submit",headers=leader,json={**fields,**invalid})).status_code == 422
    assert (await business_client.post(path+"/submit",headers=leader,json={**fields,"level_code":"INVALID"})).status_code == 409
    apps[1].status = "interview"
    await db_session.flush()
    assert (await business_client.post(path+"/submit",headers=leader,json=fields)).status_code == 409
    apps[1].status = "rejected"
    await db_session.flush()
    assert (await business_client.post(path+"/submit",headers=leader,json=fields)).json()["status"] == "submitted"
    assert not (await business_client.get(path,headers=leader)).json()["can_edit"]
    assert (await business_client.put(path+"/draft",headers=leader,json={})).status_code == 409
    assert (await business_client.post(path+"/submit",headers=hrg,json={**fields,"match_result":"matched"})).status_code == 200
    final = (await business_client.get(path,headers=leader)).json()
    assert final["own_review"]["match_result"] == "undecided"
    assert final["application_status"] == "active" and all(r["status"] == "submitted" for r in final["reviewers"])
    reqs[0].hrg_person_ids = []
    await db_session.flush()
    assert (await business_client.get(path,headers=hrg)).status_code == 403
