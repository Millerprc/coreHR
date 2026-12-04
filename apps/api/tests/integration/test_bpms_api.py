# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-20261201: synthetic-only persistence and runtime acceptance."""
from uuid import uuid4
import pytest
from sqlalchemy import select
from hris.modules.platform.models import UserAccount

pytestmark = pytest.mark.asyncio

def auth(token):
    return {"Authorization": "Bearer " + token}


async def test_legacy_workflow_routes_cannot_bypass_bpms(business_client, admin_token, db_session):
    """BPMS-ACTIVATE-20261201: old routes cannot leak context or mutate BPMS runtime."""
    pytest.importorskip("corehr_enterprise")
    from uuid import UUID
    from hris.modules.bpms.models import BPMSSubmission, BPMSVersion
    from hris.modules.workflow.models import WorkflowDefinition, WorkflowInstance, WorkflowTask

    _, row = await definition(business_client, admin_token, db_session)
    headers = auth(admin_token)
    endpoint = "/api/v1/bpms/versions/" + row["id"]
    assert (await business_client.post(endpoint + "/publish", headers=headers, json={"revision": 1})).status_code == 200
    response = await business_client.post(endpoint + "/submissions", headers=headers, json={"values": {"reason": "private sentinel"}, "idempotency_key": str(uuid4())})
    assert response.status_code == 201, response.text
    version = await db_session.get(BPMSVersion, UUID(row["id"]))
    submission = await db_session.get(BPMSSubmission, UUID(response.json()["id"]))
    runtime = await db_session.get(WorkflowDefinition, version.runtime_definition_id)
    instance = await db_session.get(WorkflowInstance, submission.runtime_instance_id)
    task = await db_session.scalar(select(WorkflowTask).where(WorkflowTask.workflow_instance_id == instance.id))
    # Real ownership, not the user-editable category or business-object marker.
    runtime.category = "hr_event"
    instance.business_object_type = "hr_event"
    await db_session.flush()
    await db_session.refresh(runtime)
    await db_session.refresh(instance)
    for path in [f"/api/v1/workflows/definitions/{runtime.id}", f"/api/v1/lifecycle/workflow-instances/{instance.id}", f"/api/v1/lifecycle/workflow-instances/{instance.id}/transitions", f"/api/v1/lifecycle/workflow-instances/{instance.id}/node-dwell"]:
        denied = await business_client.get(path, headers=headers)
        assert denied.status_code == 403, (path, denied.text)
        assert denied.json()["code"] == "BPMS_ENTRY_REQUIRED"
        assert "private sentinel" not in denied.text
    for path, payload in [
        (f"/api/v1/lifecycle/workflows/{runtime.id}/publish", {}),
        ("/api/v1/lifecycle/workflow-instances", {"workflow_definition_id": str(runtime.id), "business_object_type": "hr_event", "business_object_id": str(uuid4()), "context": {}}),
        *[(f"/api/v1/lifecycle/workflow-tasks/{task.id}/{action}", {"comment": "bypass"}) for action in ["approve", "reject", "rollback", "cancel", "return"]],
        (f"/api/v1/lifecycle/workflow-tasks/{task.id}/decision", {"decision": "approve"}),
        *[(f"/api/v1/lifecycle/workflow-tasks/{task.id}/{action}", {"assignee_type": "user", "assignee_ref": str(submission.created_by)}) for action in ["transfer", "add-sign"]],
    ]:
        denied = await business_client.post(path, headers=headers, json=payload)
        assert denied.status_code == 403, (path, denied.text)
        assert denied.json()["code"] == "BPMS_ENTRY_REQUIRED"
    for path in ["/api/v1/workflows/definitions", "/api/v1/lifecycle/workflow-instances", "/api/v1/lifecycle/workflow-tasks"]:
        listed = await business_client.get(path, headers=headers)
        assert listed.status_code == 200, listed.text
        assert listed.json()["total"] == 0, listed.text
    assert instance.status == "running"
    assert task.status == "pending"

    # Still protected by submission ownership even if definition linkage is absent.
    version.runtime_definition_id = None
    await db_session.flush()
    denied = await business_client.get(f"/api/v1/lifecycle/workflow-instances/{instance.id}", headers=headers)
    assert denied.status_code == 403
    assert (await business_client.get("/api/v1/lifecycle/workflow-instances", headers=headers)).json()["total"] == 0
    assert (await business_client.get("/api/v1/lifecycle/workflow-tasks", headers=headers)).json()["total"] == 0

async def definition(client, token, db):
    actor = await db.scalar(select(UserAccount).where(UserAccount.username == "synthetic-admin"))
    body = {"code": "BPMS_TEST_" + uuid4().hex, "name": "合成审批", "fields": [{"key": "reason", "label": "原因", "type": "text", "required": True}], "nodes": [{"id": "start", "label": "开始", "type": "start"}, {"id": "approve", "label": "审批", "type": "approval", "assignee_ids": [str(actor.id)]}, {"id": "end", "label": "结束", "type": "end"}], "edges": [{"source": "start", "target": "approve"}, {"source": "approve", "target": "end"}]}
    response = await client.post("/api/v1/bpms/versions", headers=auth(token), json=body)
    assert response.status_code == 201, response.text
    return body, response.json()

async def test_version_publication_permissions_and_immutability(business_client, admin_token, restricted_token, db_session):
    body, row = await definition(business_client, admin_token, db_session)
    endpoint = "/api/v1/bpms/versions/" + row["id"]
    denied = await business_client.get("/api/v1/bpms/versions", headers=auth(restricted_token))
    assert denied.status_code == 403
    stale = await business_client.put(endpoint, headers=auth(admin_token), json={"definition": body, "revision": 99})
    assert stale.status_code == 409
    published = await business_client.post(endpoint + "/publish", headers=auth(admin_token), json={"revision": 1})
    assert published.status_code == 200, published.text
    immutable = await business_client.put(endpoint, headers=auth(admin_token), json={"definition": body, "revision": 1})
    assert immutable.status_code == 409
    copied = await business_client.post("/api/v1/bpms/versions", headers=auth(admin_token), json=body)
    assert copied.json()["version"] == 2

async def test_submit_idempotency_and_approval(business_client, admin_token, restricted_token, db_session):
    pytest.importorskip("corehr_enterprise")
    body, row = await definition(business_client, admin_token, db_session)
    body["nodes"][1]["field_permissions"] = {"reason": "edit"}
    saved = await business_client.put("/api/v1/bpms/versions/" + row["id"], headers=auth(admin_token), json={"definition": body, "revision": 1})
    assert saved.status_code == 200
    endpoint = "/api/v1/bpms/versions/" + row["id"]
    assert (await business_client.post(endpoint + "/publish", headers=auth(admin_token), json={"revision": 2})).status_code == 200
    payload = {"values": {"reason": "合成测试"}, "idempotency_key": str(uuid4())}
    first = await business_client.post(endpoint + "/submissions", headers=auth(admin_token), json=payload)
    assert first.status_code == 201, first.text
    second = await business_client.post(endpoint + "/submissions", headers=auth(admin_token), json=payload)
    assert first.json() == second.json()
    conflict = await business_client.post(endpoint + "/submissions", headers=auth(admin_token), json={**payload, "values": {"reason": "不同值"}})
    assert conflict.status_code == 409
    sid = first.json()["id"]
    detail = await business_client.get("/api/v1/bpms/submissions/" + sid, headers=auth(admin_token))
    assert detail.json()["status"] == "running", detail.text
    task = detail.json()["tasks"][0]
    action = {"task_id": task["id"], "decision": "approve", "values": {"reason": "审批更正"}}
    denied = await business_client.post(f"/api/v1/bpms/submissions/{sid}/decisions", headers=auth(restricted_token), json=action)
    assert denied.status_code == 403
    done = await business_client.post(f"/api/v1/bpms/submissions/{sid}/decisions", headers=auth(admin_token), json=action)
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "completed"
    duplicate = await business_client.post(f"/api/v1/bpms/submissions/{sid}/decisions", headers=auth(admin_token), json=action)
    assert duplicate.status_code == 200
    from hris.modules.bpms.models import BPMSSubmission
    from uuid import UUID
    submission = await db_session.get(BPMSSubmission, UUID(sid))
    assert submission.submitted_values == {"reason": "合成测试"}
    assert submission.values == {"reason": "审批更正"}
    conflict = await business_client.post(f"/api/v1/bpms/submissions/{sid}/decisions", headers=auth(admin_token), json={**action, "values": {"reason": "不同更正"}})
    assert conflict.status_code == 409


async def test_author_who_is_assignee_still_obeys_hidden_fields(business_client, admin_token, db_session):
    pytest.importorskip("corehr_enterprise")
    body, row = await definition(business_client, admin_token, db_session)
    body["nodes"][1]["field_permissions"] = {"reason": "hidden"}
    endpoint = "/api/v1/bpms/versions/" + row["id"]
    saved = await business_client.put(endpoint, headers=auth(admin_token), json={"definition": body, "revision": 1})
    assert saved.status_code == 200, saved.text
    assert (await business_client.post(endpoint + "/publish", headers=auth(admin_token), json={"revision": 2})).status_code == 200
    response = await business_client.post(endpoint + "/submissions", headers=auth(admin_token), json={"values": {"reason": "合成私密内容"}, "idempotency_key": str(uuid4())})
    assert response.status_code == 201, response.text
    detail = await business_client.get("/api/v1/bpms/submissions/" + response.json()["id"], headers=auth(admin_token))
    assert detail.status_code == 200, detail.text
    assert "reason" not in detail.json()["values"]

async def test_transfer_approves_then_executes_once_on_due_date(business_client, admin_token, db_session):
    pytest.importorskip("corehr_enterprise")
    from datetime import timedelta
    from hris.modules.workforce.models import Person, Organization, JobCatalog, Employment, EmploymentAssignment
    from hris.modules.workforce.models import HrEvent
    from hris.modules.workflow.extended_service import LifecycleService
    today = LifecycleService._business_today()
    old = Organization(code="BPMS-OLD")
    target = Organization(code="BPMS-NEW")
    job = JobCatalog(code="BPMS-JOB", name="合成职位", effective_from=today - timedelta(days=30))
    person = Person(legal_name="合成调岗", display_name="合成调岗")
    db_session.add_all([old, target, job, person])
    await db_session.flush()
    # BPMS-SCENARIOS-20261201: a transfer target must have an active dated department version.
    from hris.modules.workforce.models import OrganizationType, OrganizationVersion
    organization_type = OrganizationType(code="BPMS-TARGET-TYPE", name="合成部门", is_active=True, sort_order=0)
    db_session.add(organization_type)
    await db_session.flush()
    db_session.add(OrganizationVersion(organization_id=target.id, version=1, name="合成目标部门",
        organization_type_id=organization_type.id, status="active", effective_from=today-timedelta(days=30)))
    await db_session.flush()
    employment = Employment(person_id=person.id, employee_type_code="REGULAR", status="active", planned_start_date=today - timedelta(days=30))
    db_session.add(employment)
    await db_session.flush()
    assignment = EmploymentAssignment(employment_id=employment.id, organization_id=old.id, job_id=job.id, relation_type="primary", effective_from=today - timedelta(days=30), version=1)
    db_session.add(assignment)
    await db_session.flush()
    body, _ = await definition(business_client, admin_token, db_session)
    body["adapter"] = "transfer"
    from hris.modules.workforce.organization_models import OrganizationLeader, OrganizationHrg
    actor = await db_session.scalar(select(UserAccount).where(UserAccount.username == "synthetic-admin"))
    actor.person_id = person.id
    db_session.add_all([OrganizationLeader(organization_id=old.id, person_id=person.id, effective_from=today), OrganizationHrg(organization_id=old.id, person_id=person.id, effective_from=today)])
    await db_session.flush()
    body["nodes"][1].update(assignee_kind="department_head", assignee_ids=[])
    body["nodes"].insert(2, {"id": "hrg", "label": "HRG", "type": "approval", "assignee_kind": "hrg"})
    body["edges"] = [{"source": "start", "target": "approve"}, {"source": "approve", "target": "hrg"}, {"source": "hrg", "target": "end"}]
    body["fields"] = [{"key": key, "label": key, "type": kind, "required": True} for key, kind in [("person_id", "person"), ("organization_id", "department"), ("job_id", "position"), ("effective_date", "date"), ("reason", "textarea")]] + [{"key": key, "label": key, "type": "text", "readonly": True} for key in ["current_organization", "current_position"]]
    response = await business_client.post("/api/v1/bpms/versions", headers=auth(admin_token), json=body)
    endpoint = "/api/v1/bpms/versions/" + response.json()["id"]
    published = await business_client.post(endpoint + "/publish", headers=auth(admin_token), json={"revision": 1})
    assert published.status_code == 200, published.text
    tomorrow = today + timedelta(days=1)
    values = {"person_id": str(person.id), "organization_id": str(target.id), "job_id": str(job.id), "effective_date": tomorrow.isoformat(), "reason": "合成调岗", "current_organization": old.code, "current_position": job.name}
    submitted = await business_client.post(endpoint + "/submissions", headers=auth(admin_token), json={"values": values, "idempotency_key": str(uuid4())})
    assert submitted.status_code == 201, submitted.text
    sid = submitted.json()["id"]
    # BPMS-ACTIVATE-20261201: an ordinary legacy definition cannot take ownership of
    # the HR event created by BPMS, even though the supplied definition is not BPMS.
    event = await db_session.scalar(select(HrEvent).where(HrEvent.object_id == employment.id))
    original_instance_id = event.workflow_instance_id
    legacy = await business_client.post("/api/v1/workflows/definitions", headers=auth(admin_token), json={
        "code": "LEGACY_REBIND_" + uuid4().hex.upper(), "name": "合成抢绑", "category": "hr_event", "change_reason": "合成测试",
        "nodes": [{"code": "start", "name": "开始", "node_type": "start"}, {"code": "approve", "name": "审批", "node_type": "approval", "sign_mode": "any", "assignees": [{"assignee_type": "user", "assignee_ref": str(actor.id)}]}, {"code": "end", "name": "结束", "node_type": "end"}],
        "edges": [{"source": "start", "target": "approve"}, {"source": "approve", "target": "end"}],
    })
    assert legacy.status_code == 201, legacy.text
    assert (await business_client.post(f"/api/v1/lifecycle/workflows/{legacy.json()['id']}/publish", headers=auth(admin_token))).status_code == 200
    denied = await business_client.post("/api/v1/lifecycle/workflow-instances", headers=auth(admin_token), json={"workflow_definition_id": legacy.json()["id"], "business_object_type": "hr_event", "business_object_id": str(event.id), "context": {}})
    assert denied.status_code == 403, denied.text
    assert denied.json()["code"] == "BPMS_ENTRY_REQUIRED"
    await db_session.refresh(event)
    assert event.workflow_instance_id == original_instance_id
    assert event.status == "pending_approval"
    detail = (await business_client.get("/api/v1/bpms/submissions/" + sid, headers=auth(admin_token))).json()
    approved = await business_client.post(f"/api/v1/bpms/submissions/{sid}/decisions", headers=auth(admin_token), json={"task_id": detail["tasks"][0]["id"], "decision": "approve"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "running"
    pending = next(task for task in approved.json()["tasks"] if task["status"] == "pending")
    approved = await business_client.post(f"/api/v1/bpms/submissions/{sid}/decisions", headers=auth(admin_token), json={"task_id": pending["id"], "decision": "approve"})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "completed"
    event = await db_session.scalar(select(HrEvent).where(HrEvent.object_id == employment.id))
    assert event.status == "scheduled"
    assert assignment.effective_to is None
    actor = await db_session.scalar(select(UserAccount).where(UserAccount.username == "synthetic-admin"))
    lifecycle = LifecycleService(db_session, actor_id=actor.id, trace_id="bpms-test")
    assert await lifecycle._execute_hr_event_if_due(event, as_of=tomorrow)
    assert not await lifecycle._execute_hr_event_if_due(event, as_of=tomorrow)
    assert event.attempts == 1
    assert assignment.effective_to == today

async def test_unsupported_controls_and_empty_approvers_block_publication(business_client, admin_token, db_session):
    body, _ = await definition(business_client, admin_token, db_session)
    body["fields"].append({"key": "file", "label": "附件", "type": "attachment"})
    saved = await business_client.post("/api/v1/bpms/versions", headers=auth(admin_token), json=body)
    published = await business_client.post(f"/api/v1/bpms/versions/{saved.json()['id']}/publish", headers=auth(admin_token), json={"revision": 1})
    assert published.status_code == 422
    body["fields"].pop()
    body["nodes"][1]["assignee_ids"] = []
    saved = await business_client.post("/api/v1/bpms/versions", headers=auth(admin_token), json=body)
    published = await business_client.post(f"/api/v1/bpms/versions/{saved.json()['id']}/publish", headers=auth(admin_token), json={"revision": 1})
    assert published.status_code == 422


async def test_directory_edit_is_rejected_before_publication(business_client, admin_token, db_session):
    # BPMS-ACTIVATE-20261201: never widen directory permissions for ordinary approvers.
    body, _ = await definition(business_client, admin_token, db_session)
    body["fields"] = [{"key": "person", "label": "员工", "type": "person"}]
    body["nodes"][1]["field_permissions"] = {"person": "edit"}
    saved = await business_client.post("/api/v1/bpms/versions", headers=auth(admin_token), json=body)
    assert saved.status_code == 201
    published = await business_client.post(f"/api/v1/bpms/versions/{saved.json()['id']}/publish", headers=auth(admin_token), json={"revision": 1})
    assert published.status_code == 422
    assert "审批" in published.json()["message"]

async def test_demo_engine_does_not_run_submission(business_client, admin_token, db_session, monkeypatch):
    from hris.modules.workflow import bpms_adapter
    from hris.modules.workflow.demo_engine import DemoWorkflowEngine
    monkeypatch.setattr(bpms_adapter, "resolve_engine", lambda session, **kwargs: DemoWorkflowEngine(session))
    _, row = await definition(business_client, admin_token, db_session)
    endpoint = "/api/v1/bpms/versions/" + row["id"]
    assert (await business_client.post(endpoint + "/publish", headers=auth(admin_token), json={"revision": 1})).status_code == 200
    result = await business_client.post(endpoint + "/submissions", headers=auth(admin_token), json={"values": {"reason": "拒绝运行"}, "idempotency_key": str(uuid4())})
    assert result.status_code == 403
    assert result.json()["code"] == "LICENSE_REQUIRED"
