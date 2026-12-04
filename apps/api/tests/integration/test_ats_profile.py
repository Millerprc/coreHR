# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import date

import pytest
from sqlalchemy import select

from hris.core.config import get_settings
from hris.modules.workflow.ats_profile import ProfilePart, read_resume_v2, save, unpack_resume
from hris.modules.workflow.ats_portal_models import PortalIdentity
from hris.modules.workflow.ats_resume_handoff import prepare_onboarding_resume
from hris.modules.workflow.ats_resume_schema import ResumeV2
from .test_person_avatar_api import picture
from .test_personnel_record_api import _configure_synthetic_keys

BASE = "/api/v1/ats/portal"


@pytest.mark.asyncio
async def test_private_profile_resume_and_files(business_client, db_session, monkeypatch):
    _configure_synthetic_keys(monkeypatch)
    settings = get_settings()
    accounts = {"00012345678":"111111","00012345679":"222222"}
    monkeypatch.setattr(settings,"ats_demo_accounts",accounts)
    monkeypatch.setattr(settings,"ats_demo_enabled",True)
    monkeypatch.setattr(settings,"app_env","test")
    sessions = []
    for phone,code in accounts.items():
        r = await business_client.post(BASE+"/login",json={"phone":phone,"code":code})
        assert r.status_code == 200
        sessions.append({"Authorization":"Bearer "+r.json()["token"]})
    path = BASE+"/profile"
    own, other = sessions
    assert (await business_client.get(path)).status_code == 401
    old = {"name":"Synthetic name","target":"test","experience":"旧文本，不可推断出经历明细。"}
    assert (await business_client.put(path+"/resume",headers=own,json=old)).status_code == 204
    data = (await business_client.get(path,headers=own)).json()
    assert data["display_name"] == "Synthetic name" and data["resume"] is None
    assert data["legacy_resume"]["experience"] == old["experience"]
    work = {"employer_name":"Synthetic Employer","job_title":"Tester","job_description":"Testing",
            "work_start_date":"2020-02-29","work_end_date":None}
    v2 = {"schema_version":2,"basic":{"legal_name":"Synthetic Legal","nickname":"合成昵称"},
          "work_experiences":[work,{**work,"job_title":"Team lead"}],
          "family_members":[{"relationship_code":"parent","name":"示例家人","is_emergency_contact":True}],
          "education_records":[{"institution_name":"示例学校","education_level_code":"本科","major_name":"软件工程",
                                "education_description":"示例","study_start_date":"2016-01-01"}],
          "project_experiences":[{"project_name":"示例项目","project_responsibilities":"研发","project_start_date":"2020-01-01"}]}
    for invalid in [{**v2,"basic":{**v2["basic"],"employee_number":"000888"}},
                    {**v2,"work_experiences":[{**work,"work_end_date":"2019-01-01"}]},
                    {**v2,"contacts":[{"contact_type":"personal_phone","contact_value":"123456","is_primary":True}]*2}]:
        assert (await business_client.put(path+"/resume",headers=own,json=invalid)).status_code == 422
    assert (await business_client.put(path+"/resume",headers=own,json=v2)).status_code == 204
    assert (await business_client.put(path+"/resume",headers=own,json=old)).status_code == 409
    data = (await business_client.get(path,headers=own)).json()
    assert data["display_name"] == "Synthetic Legal" and data["legacy_resume"]["target"] == "test"
    assert data["resume"]["work_experiences"] == v2["work_experiences"]
    assert data["phone"] == "000****5678" and "contacts" not in data["resume"]
    # 联系人归账号管理。原来的手填记录只存档，修改简历不覆盖历史、也不让旧号码进入入职预填。
    cid = (await db_session.get(PortalIdentity,"00012345678")).candidate_id
    original = [{"contact_type":"personal_phone","contact_value":"15500000000","is_primary":True}]
    await save(db_session,cid,"resume",ResumeV2.model_validate({**v2,"contacts":original}).model_dump_json())
    for spoof in [original, [], [{"contact_type":"personal_email","contact_value":"a@example.invalid"}]]:
        assert (await business_client.put(path+"/resume",headers=own,json={**v2,"contacts":spoof})).status_code == 422
    assert (await business_client.put(path+"/resume",headers=own,json=v2)).status_code == 204
    stored = unpack_resume(await db_session.get(ProfilePart,(cid,"resume")))
    assert [c.model_dump() for c in stored.contacts] == original
    canonical = await read_resume_v2(db_session,cid)
    draft = prepare_onboarding_resume(canonical,effective_from=date(2026,12,2),change_reason="合成验收")
    assert [(c.contact_type,c.contact_value,c.is_primary) for c in draft.contacts] == [
        ("personal_phone","00012345678",True)]
    assert data["resume"]["family_members"][0]["is_emergency_contact"]
    assert (await business_client.get(path,headers=other)).json()["resume"] is None
    assert (await business_client.put(path+"/avatar",headers={**own,"Content-Type":"image/png"},content=picture())).status_code == 204
    assert (await business_client.get(path+"/avatar",headers=own)).headers["content-type"] == "image/png"
    pdf = {**own,"Content-Type":"application/pdf"}
    assert (await business_client.put(path+"/file",headers=pdf,content=b"bad")).status_code == 422
    for data in [b"%PDF-1.4\ninitial\n%%EOF",b"%PDF-1.7\nreplacement\n%%EOF"]:
        assert (await business_client.put(path+"/file",headers=pdf,content=data)).status_code == 204
        r = await business_client.get(path+"/file",headers=own)
        assert r.content == data and "attachment" in r.headers["content-disposition"]
        assert (await business_client.get(path+"/file",headers=other)).status_code == 404
        items=(await business_client.get("/api/v1/ats/portal/resume-files",headers=own)).json()["items"]
        key=next(item["id"] for item in items if item.get("source")=="legacy_pdf")
        ciphertext = await db_session.scalar(select(ProfilePart.ciphertext).where(ProfilePart.kind==key))
        assert ciphertext and ciphertext != data
    for part in ["file","resume","avatar"]:
        assert (await business_client.delete(path+"/"+part,headers=own)).status_code == 204
    r = (await business_client.get(path,headers=own)).json()
    assert r["resume"] is None and r["legacy_resume"] is None and r["has_file"] and not r["has_avatar"]
    remaining=(await business_client.get("/api/v1/ats/portal/resume-files",headers=own)).json()["items"]
    assert len(remaining)==1 and remaining[0]["id"]!=key
    assert (await business_client.get("/api/v1/ats/portal/resume-files/"+remaining[0]["id"],headers=own)).content==b"%PDF-1.4\ninitial\n%%EOF"
