# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from hris.modules.bpms.models import BPMSSubmission, BPMSVersion
from hris.modules.messaging.models import Message
from hris.modules.platform.models import UserAccount
from hris.modules.workflow.models import WorkflowDefinition, WorkflowInstance, WorkflowTask, WorkflowVersion

PATH = "/api/v1/workbench/inbox"
NOW = datetime(2026, 1, 2, tzinfo=UTC)


async def _runtime(db, name):
    definition = WorkflowDefinition(code=uuid4().hex, name=name, category="test")
    db.add(definition)
    await db.flush()
    version = WorkflowVersion(workflow_definition_id=definition.id, version=1, definition={}, change_reason="test")
    db.add(version)
    await db.flush()
    instance = WorkflowInstance(workflow_version_id=version.id, instance_number=uuid4().hex,
                                business_object_type="test", business_object_id=uuid4(),
                                started_at=NOW, status="running")
    db.add(instance)
    await db.flush()
    return definition, instance


def _task(instance, ref, kind="user", status="pending"):
    return WorkflowTask(workflow_instance_id=instance.id, node_code="review", assignee_type=kind,
                        assignee_ref=str(ref), status=status, sign_mode="any", created_at=NOW)


def _message(recipient, *, read=False, date=NOW, ref=None):
    return Message(recipient_user_id=recipient, title="同名事项", body="本人消息正文",
                   category="approval", source="unrelated", source_ref_id=ref, created_at=date,
                   read_at=NOW if read else None)


@pytest.mark.asyncio
async def test_views_and_permissions(business_client, db_session, admin_token, restricted_token):
    db = db_session
    admin, viewer = [await db.scalar(select(UserAccount.id).where(UserAccount.username == key))
                     for key in ("synthetic-admin", "synthetic-viewer")]
    _, old = await _runtime(db, "同名事项")
    owner, bpms = await _runtime(db, "受保护的运行定义")
    version = BPMSVersion(code="INBOX", version=1, definition={"name": "同名事项"}, created_by=viewer,
                          runtime_definition_id=owner.id)
    db.add(version)
    await db.flush()
    sub = BPMSSubmission(version_id=version.id, created_by=viewer, idempotency_key=uuid4(), checksum="x",
                         values={"hidden": "not-public"}, submitted_values={}, runtime_instance_id=bpms.id)
    orphan = WorkflowInstance(workflow_version_id=bpms.workflow_version_id, instance_number=uuid4().hex,
                              business_object_type="test", business_object_id=uuid4(), started_at=NOW,
                              status="running")
    db.add_all([sub, orphan])
    await db.flush()
    mine, via_role, modern, viewer_modern = _task(old, admin), _task(old, "SYSTEM_ADMIN", "role"), _task(bpms, admin), _task(bpms, viewer)
    db.add_all([mine, via_role, modern, viewer_modern, _task(old, viewer), _task(old, uuid4()),
                _task(old, "SYSTEM_ADMIN", "expression"), _task(old, admin, status="approved"),
                _task(orphan, admin)])
    await db.flush()
    # Even a matching source_ref_id and title from an unrelated module are not a task link.
    unread = _message(admin, date=NOW+timedelta(days=1), ref=modern.id)
    read = _message(admin, read=True, date=NOW-timedelta(days=1))
    db.add_all([unread, read, _message(viewer)])
    await db.flush()

    async def page(token, **params):
        res = await business_client.get(PATH, params=params, headers={"Authorization": f"Bearer {token}"})
        assert res.status_code == 200, res.text
        return res.json()

    all_ = await page(admin_token)
    assert (all_["total"], all_["task_count"], all_["unread_count"]) == (5, 3, 1)
    assert [r["message_id"] for r in all_["items"] if r["kind"] == "message"] == [str(unread.id), str(read.id)]
    assert all_["items"][0]["subtitle"] == "审批待办"
    ids = [r["id"] for r in all_["items"]]
    assert ids[0] == f"message:{unread.id}" and ids[-1] == f"message:{read.id}"
    middle = sorted([f"legacy:{mine.id}", f"legacy:{via_role.id}", f"bpms:{modern.id}"])
    assert ids[1:-1] == middle
    actual = []
    for off in (0, 2, 4, 6):
        part = await page(admin_token, limit=2, offset=off)
        assert (part["limit"], part["offset"], part["total"]) == (2, off, 5)
        actual.extend(row["id"] for row in part["items"])
    assert actual == ids
    tasks = await page(admin_token, view="tasks")
    assert tasks["total"] == 3 and [r["id"] for r in tasks["items"]] == middle
    modern_row = tasks["items"][0]
    assert modern_row["submission_id"] == str(sub.id) and modern_row["task_id"] == str(modern.id)
    assert all(row["submission_id"] is None for row in tasks["items"][1:])
    assert "not-public" not in str(all_)
    unread_page = await page(admin_token, view="unread")
    assert [r["message_id"] for r in unread_page["items"]] == [str(unread.id)]
    assert unread_page["items"][0]["task_id"] is None
    marked = await business_client.post(f"/api/v1/messaging/messages/{unread.id}/read",
                                        headers={"Authorization": f"Bearer {admin_token}"})
    assert marked.status_code == 200
    assert (await page(admin_token, view="unread"))["total"] == 0
    assert (await page(admin_token))["total"] == 5

    # No legacy admin permission even for a directly assigned legacy user task.
    viewer_page = await page(restricted_token)
    assert (viewer_page["task_count"], viewer_page["unread_count"], viewer_page["total"]) == (1, 1, 2)
    assert f"bpms:{viewer_modern.id}" in {r["id"] for r in viewer_page["items"]}
    assert (await page(admin_token, view="applications"))["total"] == 0
    applications = await page(restricted_token, view="applications")
    assert (applications["task_count"], applications["unread_count"], applications["total"]) == (1, 1, 1)
    app = applications["items"][0]
    assert (app["kind"], app["submission_id"], app["task_id"]) == ("application", str(sub.id), None)
    assert app["subtitle"] == f"运行中 · {bpms.instance_number}" and app["body"] is None
    assert (await page(restricted_token, view="applications", offset=1))["items"] == []


@pytest.mark.asyncio
async def test_counts_and_oldest_rows_beyond_one_hundred(business_client, db_session, admin_token):
    admin = await db_session.scalar(select(UserAccount.id).where(UserAccount.username == "synthetic-admin"))
    _, instance = await _runtime(db_session, "旧流程")
    tasks = [_task(instance, admin) for _ in range(101)]
    db_session.add_all(tasks + [_message(admin, date=NOW+timedelta(days=1))])
    await db_session.flush()
    res = await business_client.get(PATH, params={"offset": 100, "limit": 20},
                                    headers={"Authorization": f"Bearer {admin_token}"})
    assert res.status_code == 200
    page = res.json()
    assert (page["total"], page["task_count"], page["unread_count"]) == (102, 101, 1)
    assert [row["id"] for row in page["items"]] == sorted(f"legacy:{t.id}" for t in tasks)[-2:]


@pytest.mark.asyncio
async def test_empty_inbox_and_invalid_requests(business_client, restricted_token):
    headers = {"Authorization": f"Bearer {restricted_token}"}
    assert (await business_client.get(PATH)).status_code == 401
    for view in ("all", "tasks", "unread", "applications"):
        res = await business_client.get(PATH, params={"view": view, "offset": 8}, headers=headers)
        assert res.json() == {"items": [], "total": 0, "task_count": 0, "unread_count": 0,
                              "limit": 20, "offset": 8}
    for params in ({"view": "today"}, {"offset": -1}, {"limit": 101}):
        assert (await business_client.get(PATH, params=params, headers=headers)).status_code == 422
