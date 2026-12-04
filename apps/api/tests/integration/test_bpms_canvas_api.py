# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-CANVAS-20261201: layout persists without changing frozen/runtime definitions."""
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from hris.modules.bpms.models import BPMSVersion
from hris.modules.platform.models import UserAccount
from hris.modules.workflow.models import WorkflowVersion

pytestmark = pytest.mark.asyncio


async def test_canvas_save_read_publish_and_execute(business_client, admin_token, db_session):
    pytest.importorskip("corehr_enterprise")
    actor = await db_session.scalar(select(UserAccount).where(UserAccount.username == "synthetic-admin"))
    headers = {"Authorization": "Bearer " + admin_token}
    body = {
        "code": "CANVAS_" + uuid4().hex, "name": "Synthetic canvas",
        "nodes": [
            {"id": "start", "label": "Start", "type": "start"},
            {"id": "review", "label": "Review", "type": "approval", "assignee_ids": [str(actor.id)]},
            {"id": "end", "label": "End", "type": "end"},
        ],
        "edges": [{"source": "start", "target": "review"}, {"source": "review", "target": "end"}],
    }
    created = await business_client.post("/api/v1/bpms/versions", headers=headers, json=body)
    assert created.status_code == 201, created.text
    assert created.json()["definition"]["nodes"][0]["position"] is None
    endpoint = "/api/v1/bpms/versions/" + created.json()["id"]
    positions = [{"x": 20.5, "y": -30}, {"x": 300, "y": 100}, {"x": 300, "y": 400}]
    for node, position in zip(body["nodes"], positions, strict=True):
        node["position"] = position
    saved = await business_client.put(endpoint, headers=headers, json={"definition": body, "revision": 1})
    assert saved.status_code == 200, saved.text
    listed = await business_client.get("/api/v1/bpms/versions", headers=headers)
    current = next(row for row in listed.json()["items"] if row["id"] == created.json()["id"])
    assert [node["position"] for node in current["definition"]["nodes"]] == positions
    published = await business_client.post(endpoint + "/publish", headers=headers, json={"revision": 2})
    assert published.status_code == 200, published.text
    version = await db_session.get(BPMSVersion, UUID(created.json()["id"]))
    runtime = await db_session.scalar(select(WorkflowVersion).where(WorkflowVersion.workflow_definition_id == version.runtime_definition_id))
    assert all("position" not in node for node in runtime.definition["nodes"])
    body["nodes"][0]["position"] = {"x": 999, "y": 999}
    frozen = await business_client.put(endpoint, headers=headers, json={"definition": body, "revision": 2})
    assert frozen.status_code == 409
    submitted = await business_client.post(endpoint + "/submissions", headers=headers, json={"values": {}, "idempotency_key": str(uuid4())})
    assert submitted.status_code == 201, submitted.text
    submission_endpoint = "/api/v1/bpms/submissions/" + submitted.json()["id"]
    detail = await business_client.get(submission_endpoint, headers=headers)
    assert detail.status_code == 200, detail.text
    assert [node["position"] for node in detail.json()["definition"]["nodes"]] == positions
    task = detail.json()["tasks"][0]
    completed = await business_client.post(submission_endpoint + "/decisions", headers=headers, json={"task_id": task["id"], "decision": "approve", "values": {}})
    assert completed.status_code == 200, completed.text
    assert completed.json()["status"] == "completed"
