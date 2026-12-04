# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ATS 合成测试：绑定需求、审批回写与发布严格分开。"""
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from hris.modules.bpms.models import BPMSSubmission
from hris.modules.platform.models import UserAccount
from hris.modules.workflow.engine import enterprise_engine_available
from hris.modules.workforce.models import RecruitmentRequest
from .test_lifecycle_scenarios import seed


@pytest.mark.asyncio
@pytest.mark.parametrize("enterprise", [
    pytest.param(False, id="community"),
    pytest.param(True, id="enterprise", marks=pytest.mark.skipif(
        not enterprise_engine_available(), reason="完整审批回写需要企业工作流引擎")),
])
async def test_ats_bound_approval(business_client, admin_token, restricted_token, db_session, monkeypatch, enterprise, campus_batch_code):
    # 公开部署拒绝流程写入；企业部署才可验证办理与回写，不能用关闭授权代替引擎。
    if not enterprise and enterprise_engine_available():
        from hris.modules.workflow import bpms_adapter
        from hris.modules.workflow.demo_engine import DemoWorkflowEngine
        monkeypatch.setattr(bpms_adapter, "resolve_engine", lambda session, **kwargs: DemoWorkflowEngine(session))
    headers = {"Authorization": "Bearer " + admin_token}
    api = "/api/v1/bpms"
    service, _, refs = await seed(db_session, admin_token)
    today = service._business_today()
    request = RecruitmentRequest(request_number="ATS_SYNTHETIC", status="draft", requested_count=3, reason="扩招",
        valid_from=today, valid_to=today, organization_id=UUID(refs["organization_id"]), job_id=UUID(refs["job_id"]),
        recruitment_type_code="SOCIAL", jd="测试职责", salary_min=100, salary_max=200, currency="CNY",
        salary_period="month", position_title="合成职位")
    db_session.add(request)
    await db_session.flush()
    actor = await db_session.scalar(select(UserAccount).where(UserAccount.username == "synthetic-admin"))
    catalog = (await business_client.get(api + "/scenarios", headers=headers)).json()["items"]
    definition = next(s["definition"] for s in catalog if s["code"] == "recruitment_request")
    definition["fields"].extend([
        {"key": "business_case", "label": "附加说明", "type": "text", "required": True},
        {"key": "campus_batch_code", "label": "校招批次", "type": "text"},
        {"key": "leader_person_ids", "label": "上级领导", "type": "text"},
        {"key": "target_month", "label": "目标月份", "type": "date"},
    ])
    definition["nodes"][1]["assignee_ids"] = [str(actor.id)]
    definition["nodes"][1]["field_permissions"] = {"campus_batch_code": "hidden", "leader_person_ids":"hidden"}
    root = api + "/versions"
    version = (await business_client.post(root, headers=headers, json=definition)).json()["id"]
    bound = api + f"/recruitment-requests/{request.id}/submit"
    body = {"version_id": version, "values": {"business_case": "synthetic"}, "idempotency_key": str(uuid4())}
    assert (await business_client.post(bound, headers=headers, json=body)).status_code == 409
    assert (await business_client.post(root + f"/{version}/publish", headers=headers, json={"revision": 1})).status_code == 200
    assert version in [v["id"] for v in (await business_client.get(root + "?adapter=recruitment_request&status=published", headers=headers)).json()["items"]]
    assert (await business_client.post(root + f"/{version}/submissions", headers=headers, json=body)).status_code == 403
    assert (await business_client.post(bound, headers={"Authorization": "Bearer " + restricted_token}, json=body)).status_code == 403
    for invalid in [{}, {"business_case": "X", "requested_count": 50}]:
        assert (await business_client.post(bound, headers=headers, json={**body, "values": invalid})).status_code == 422

    if not enterprise:
        denied = await business_client.post(bound, headers=headers, json=body)
        assert denied.status_code == 403 and denied.json()["code"] == "LICENSE_REQUIRED", denied.text
        await db_session.refresh(request)
        assert request.status == "draft" and request.bpms_submission_id is None
        return

    for decision in ["reject", "approve"]:
        body["idempotency_key"] = str(uuid4())
        submitted = await business_client.post(bound, headers=headers, json=body)
        assert submitted.status_code == 200, submitted.text
        assert (await business_client.post(bound, headers=headers, json=body)).json() == submitted.json()
        assert (await business_client.post(bound, headers=headers, json={**body, "idempotency_key": str(uuid4())})).status_code == 409
        endpoint = api + "/submissions/" + submitted.json()["id"]
        detail = (await business_client.get(endpoint, headers=headers)).json()
        assert detail["values"]["requested_count"] == 3
        result = await business_client.post(endpoint + "/decisions", headers=headers, json={
            "task_id": detail["tasks"][0]["id"], "decision": decision,
        })
        assert result.status_code == 200, result.text
        await db_session.refresh(request)
        assert request.status == ("approved" if decision == "approve" else "rejected")
        assert request.published_at is None

    publish_url = f"/api/v1/lifecycle/ats-recruitment-requests/{request.id}"
    published = await business_client.post(publish_url + "/publish", headers=headers)
    assert published.status_code == 200, published.text
    await verify_published_changes(
        business_client, db_session, request, today, headers, restricted_token, published.json(), version, monkeypatch, campus_batch_code
    )


async def verify_published_changes(client, db, request, today, headers, restricted_token, published, version, monkeypatch, campus_batch_code):
    """发布之后仍是同一条需求；候选人只看直接修改或已批准的版本。"""
    from hris.core.config import get_settings
    from .test_personnel_record_api import _configure_synthetic_keys
    _configure_synthetic_keys(monkeypatch)

    url = f"/api/v1/lifecycle/ats-recruitment-requests/{request.id}"
    bound = f"/api/v1/bpms/recruitment-requests/{request.id}"
    change_url = bound + "/changes"
    restricted = {"Authorization": "Bearer " + restricted_token}
    baseline = {key: published[key] for key in (
        "organization_id", "job_id", "requested_count", "target_month", "reason", "recruitment_type_code",
        "campus_batch_code", "position_title", "valid_from", "valid_to", "jd", "salary_min",
        "salary_max", "currency", "salary_period",
    )}
    baseline.update(recruitment_type_code="CAMPUS", campus_batch_code=campus_batch_code, work_location_codes=["BEIJING"],
                    valid_to=(today + timedelta(days=30)).isoformat())
    revision = published["revision"]
    settings = get_settings()
    phone, code = "00000000001", uuid4().hex
    monkeypatch.setattr(settings, "ats_demo_enabled", True)
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "ats_demo_accounts", {phone: code})
    portal = "/api/v1/ats/portal"
    login = await client.post(portal + "/login", json={"phone": phone, "code": code})
    assert login.status_code == 200, login.text
    candidate = {"Authorization": "Bearer " + login.json()["token"]}
    from hris.modules.workforce.models import Person, Employment
    contact = Person(legal_name="合成审批联系人", display_name="合成审批联系人", employee_number="958290")
    db.add(contact)
    await db.flush()
    db.add(Employment(person_id=contact.id, status="active", planned_start_date=today, employee_type_code="REGULAR"))
    await db.flush()
    assert (await client.get("/api/v1/lifecycle/ats-options/persons", headers=restricted)).status_code == 403

    async def campus_titles():
        resp = await client.get(portal + "/jobs", headers=candidate,
                                params={"type_code": "CAMPUS", "campus_batch_code": campus_batch_code})
        assert resp.status_code == 200, resp.text
        assert "leader_person" not in resp.text and "hrg_person" not in resp.text and str(contact.id) not in resp.text
        return [row["position_title"] for row in resp.json()["items"] if row["id"] == str(request.id)]

    # 无权限不能直接改；不需要修改原因，原发布与审批关联保留。
    params = {"expected_revision": revision}
    assert not await campus_titles()
    assert (await client.put(url, params=params, headers=restricted, json=baseline)).status_code == 403
    assert (await client.put(url, params=params, headers=headers,
                             json=baseline | {"valid_from": (today + timedelta(days=31)).isoformat()})).status_code == 422
    assert (await client.put(url, params=params, headers=headers, json=baseline | {"job_id": str(uuid4())})).status_code == 409
    direct = await client.put(url, params=params, headers=headers, json=baseline)
    assert direct.status_code == 200, direct.text
    assert direct.json()["status"] == "published" and direct.json()["revision"] == revision + 1
    assert direct.json()["published_at"] == published["published_at"]
    assert direct.json()["bpms_submission_id"] == published["bpms_submission_id"]
    assert await campus_titles() == [baseline["position_title"]]
    assert (await client.put(url, params=params, headers=headers, json=baseline)).status_code == 409

    template = await client.get(bound + "/approval-version", headers=headers)
    assert template.status_code == 200 and template.json()["id"] == version
    proposal = baseline | {"position_title": "审批后生效的新名称", "requested_count": 6, "work_location_codes":["SHANGHAI","HANGZHOU"],
                           "leader_person_ids":[str(contact.id)], "hrg_person_ids":[str(contact.id)],
                           "target_month": today.replace(day=1).isoformat()}
    for decision in ("reject", "approve"):
        payload = {"expected_revision": revision + 1, "version_id": version, "values": {"business_case": "新增校招需求"},
                   "proposed": proposal, "change_reason": "增加招聘人数", "idempotency_key": str(uuid4())}
        assert (await client.post(change_url, headers=restricted, json=payload)).status_code == 403
        assert (await client.post(change_url, headers=headers, json=payload | {"change_reason": " "})).status_code == 422
        assert (await client.post(change_url, headers=headers, json=payload | {"values": {}})).status_code == 422
        for wrong_value in ({"campus_batch_code": "FAKE_BATCH"}, {"target_month": "2000-01-01"}):
            spoofed = payload | {"values": payload["values"] | wrong_value}
            assert (await client.post(change_url, headers=headers, json=spoofed)).status_code == 422
        assert (await client.post(change_url, headers=headers,
                                  json=payload | {"proposed": proposal | {"job_id": str(uuid4())}})).status_code == 409
        submitted = await client.post(change_url, headers=headers, json=payload)
        assert submitted.status_code == 200, submitted.text
        sid = submitted.json()["id"]
        # 当前 fixture 共享外层回滚事务；模拟正常请求结束时的 flush 后再从数据库读取。
        await db.flush()
        await db.refresh(request)
        assert str(request.pending_change_submission_id) == sid
        assert request.status == "published" and request.requested_count == 3
        assert await campus_titles() == [baseline["position_title"]]
        assert (await client.put(url, params={"expected_revision": revision + 1},
                                 headers=headers, json=baseline)).status_code == 409
        assert (await client.post(change_url, headers=headers,
                                  json=payload | {"idempotency_key": str(uuid4())})).status_code == 409
        endpoint = "/api/v1/bpms/submissions/" + sid
        detail = (await client.get(endpoint, headers=headers)).json()
        assert detail["values"]["requested_count"] == 6
        assert detail["recruitment_change"]["work_location_names"] == ["上海","杭州"]
        assert "leader_person_names" not in detail["recruitment_change"]
        assert detail["recruitment_change"]["hrg_person_names"] == [contact.display_name]
        assert request.work_location_codes == ["BEIJING"]
        assert request.leader_person_ids == [] and request.hrg_person_ids == []
        assert detail["values"]["target_month"] == proposal["target_month"]
        stored = await db.get(BPMSSubmission, UUID(sid))
        assert stored.submitted_values["campus_batch_code"] == proposal["campus_batch_code"]
        assert "campus_batch_code" not in detail["values"]
        assert proposal["campus_batch_code"] not in str(detail)
        result = await client.post(endpoint + "/decisions", headers=headers,
                                   json={"task_id": detail["tasks"][0]["id"], "decision": decision})
        assert result.status_code == 200, result.text
        await db.flush()
        await db.refresh(request)
        assert request.pending_change_submission_id is None and request.status == "published"
        assert request.revision == revision + (2 if decision == "approve" else 1)
        assert request.requested_count == (6 if decision == "approve" else 3)
        assert request.work_location_codes == (proposal if decision == "approve" else baseline)["work_location_codes"]
        assert request.leader_person_ids == request.hrg_person_ids == ([contact.id] if decision == "approve" else [])
        assert await campus_titles() == [(proposal if decision == "approve" else baseline)["position_title"]]
