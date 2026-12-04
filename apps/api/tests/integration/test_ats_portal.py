# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""演示门户：只用合成凭据与岗位，不发送短信或写业务库。"""
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from hris.core.config import get_settings
from hris.modules.workforce.models import RecruitmentRequest
from hris.modules.workflow.ats_portal_models import PortalIdentity
from hris.modules.workflow.models import JobApplication, Candidate
from .test_lifecycle_scenarios import seed

pytestmark = pytest.mark.asyncio
ROOT = "/api/v1/ats/portal"


async def test_login_is_opt_in_nonproduction_and_does_not_claim_hr_candidate(business_client, db_session, monkeypatch):
    from .test_personnel_record_api import _configure_synthetic_keys
    _configure_synthetic_keys(monkeypatch)
    s = get_settings()
    phone, secret = "13600001111", "000000"
    monkeypatch.setattr(s, "ats_demo_accounts", {phone: secret})
    monkeypatch.setattr(s, "ats_demo_enabled", False)
    async def login(code):
        return await business_client.post(ROOT + "/login", json={"phone": phone, "code": code})
    assert (await login(secret)).status_code == 404
    monkeypatch.setattr(s, "ats_demo_enabled", True)
    monkeypatch.setattr(s, "app_env", "production")
    assert (await login(secret)).status_code == 404
    monkeypatch.setattr(s, "app_env", "test")
    assert (await login(uuid4().hex)).status_code == 401
    # 同名不认领；同联系方式也不另建档（后一场景由 test_ats_candidate_identity 校验）。
    known = Candidate(candidate_number="PRIVATE-HR", display_name="演示候选人"+phone[-4:], contact_payload={}, status="active")
    db_session.add(known)
    await db_session.flush()
    first = await login(secret)
    assert first.status_code == 200, first.text
    identity = await db_session.get(PortalIdentity, phone)
    assert identity.candidate_id != known.id
    second = await login(secret)
    assert (await business_client.get(ROOT + "/jobs", headers={"Authorization":"Bearer " + first.json()["token"]})).status_code == 401
    identity.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.flush()
    assert (await business_client.get(ROOT + "/jobs", headers={"Authorization":"Bearer " + second.json()["token"]})).status_code == 401


async def test_logout_revokes_only_presented_session(business_client, monkeypatch):
    from .test_personnel_record_api import _configure_synthetic_keys
    _configure_synthetic_keys(monkeypatch)
    s = get_settings()
    monkeypatch.setattr(s, "ats_demo_enabled", True)
    monkeypatch.setattr(s, "app_env", "test")
    accounts = {"00000000001": uuid4().hex, "00000000002": uuid4().hex}
    monkeypatch.setattr(s, "ats_demo_accounts", accounts)
    async def login(phone):
        resp = await business_client.post(ROOT + "/login", json={"phone":phone, "code":accounts[phone]})
        return {"Authorization":"Bearer " + resp.json()["token"]}
    previous = await login("00000000001")
    current = await login("00000000001")
    other = await login("00000000002")
    for stale in [previous, {}, {"Authorization":"Bearer ats_demo_invalid"}]:
        assert (await business_client.post(ROOT + "/logout", headers=stale)).status_code == 204
    assert (await business_client.get(ROOT + "/messages", headers=current)).status_code == 200
    for _ in range(2):
        assert (await business_client.post(ROOT + "/logout", headers=current)).status_code == 204
    assert (await business_client.get(ROOT + "/messages", headers=current)).status_code == 401
    assert (await business_client.get(ROOT + "/messages", headers=other)).status_code == 200


async def test_candidate_eligibility_history_and_replays(business_client, admin_token, db_session, monkeypatch, campus_batch_code):
    from .test_personnel_record_api import _configure_synthetic_keys
    _configure_synthetic_keys(monkeypatch)
    s = get_settings()
    monkeypatch.setattr(s, "ats_demo_enabled", True)
    monkeypatch.setattr(s, "app_env", "test")
    accounts = {"00000000001":uuid4().hex, "00000000002":uuid4().hex}
    monkeypatch.setattr(s, "ats_demo_accounts", accounts)
    headers = []
    for phone,code in accounts.items():
        result = await business_client.post(ROOT + "/login", json={"phone":phone,"code":code})
        headers.append({"Authorization":"Bearer " + result.json()["token"]})
    assert (await business_client.put(ROOT+"/profile/resume",headers=headers[0],
                                      json={"schema_version":2,"basic":{"legal_name":"投递测试"}})).status_code==204
    _, _, refs = await seed(db_session, admin_token)
    from uuid import UUID
    async def make(kind, state="published", end=None):
        row = RecruitmentRequest(request_number=uuid4().hex, status=state, requested_count=2, reason="不对外",
            valid_from=date.today()-timedelta(days=30), valid_to=end or date.today()+timedelta(days=30),
            organization_id=UUID(refs["organization_id"]), job_id=UUID(refs["job_id"]), recruitment_type_code=kind,
            jd="合成JD", salary_min=1, salary_max=5, currency="CNY", salary_period="month", position_title="合成职位",
            campus_batch_code=campus_batch_code if kind=="CAMPUS" else None,
            published_at=datetime.now(UTC))
        db_session.add(row)
        await db_session.flush()
        return str(row.id)
    active = await make("SOCIAL")
    campus = await make("CAMPUS")
    expired = await make("CAMPUS", end=date.today()-timedelta(days=2))
    internal = await make("INTERNAL")
    await make("SOCIAL", state="draft")
    async def jobs():
        return (await business_client.get(ROOT + "/jobs?limit=1", headers=headers[0])).json()
    async def apply(ids, key):
        return await business_client.post(ROOT + "/applications", headers=headers[0],
                                         json={"request_ids":ids, "idempotency_key":key})
    assert (await jobs())["total"] == 2
    assert "不对外" not in str(await jobs())
    for attempt in range(1,4):
        key = str(uuid4())
        result = await apply([active,expired,internal], key)
        assert result.status_code == 200, result.text
        assert [item["success"] for item in result.json()["items"]] == [True, False, False], (attempt, result.json())
        mine = (await business_client.get(ROOT + "/applications", headers=headers[0])).json()
        assert mine["total"] == attempt
        assert "offer_payload" not in mine["items"][0]
        visible = await jobs()
        assert visible["total"] == 1 and visible["items"][0]["id"] == campus
        assert (await business_client.get(ROOT + "/applications", headers=headers[1])).json()["total"] == 0
        current = next(item for item in mine["items"] if item["attempt_no"] == attempt)
        path = ROOT + "/applications/" + current["id"] + "/withdraw"
        assert (await business_client.post(path, headers=headers[1])).status_code == 404
        if attempt == 1:
            app = await db_session.get(JobApplication, UUID(mine["items"][0]["id"]))
            app.status = "interview"
            await db_session.flush()
            assert (await jobs())["interview_busy"] is True
        assert (await business_client.post(path, headers=headers[0])).status_code == 204
        assert (await apply([active,expired,internal], key)).json() == result.json()
    assert (await jobs())["total"] == 1
    assert not (await apply([active],str(uuid4()))).json()["items"][0]["success"]
    # 3 次成功投递及 3 次撤回各发一封，重试和被拒投递不产生消息。
    msg = ROOT + "/messages"
    inbox = (await business_client.get(msg, headers=headers[0], params={"limit":2})).json()
    assert (inbox["total"], inbox["unread_count"], len(inbox["items"])) == (6,6,2)
    latest = inbox["items"][0]
    assert latest["position_title"] == "合成职位" and "已撤回" in latest["body"]
    assert set(latest) == {"id","title","position_title","body","read_at","created_at"}
    assert (await business_client.get(msg, headers=headers[1])).json()["total"] == 0
    read = msg + "/" + latest["id"] + "/read"
    assert (await business_client.post(read, headers=headers[1])).status_code == 404
    assert (await business_client.post(msg + "/read-all", headers=headers[1])).status_code == 204
    for _ in range(2):
        assert (await business_client.post(read, headers=headers[0])).status_code == 204
    assert (await business_client.get(msg, headers=headers[0])).json()["unread_count"] == 5
    assert (await business_client.post(msg + "/read-all", headers=headers[0])).status_code == 204
    assert (await business_client.get(msg, headers=headers[0])).json()["unread_count"] == 0
    # 社招的 3 次已用完；同职位档案的校招单仍可独立投递。
    assert (await apply([campus],str(uuid4()))).json()["items"][0]["success"]
    assert (await jobs())["total"] == 0
