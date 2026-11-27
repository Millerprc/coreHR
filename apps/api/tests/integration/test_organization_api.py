# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hris.modules.platform.governance_models import OutboxEvent
from hris.modules.workforce.models import AuditLog, LegalEntity, Person
from hris.modules.workforce.organization_models import OrganizationEvent


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_current_correction_and_planned_edit_are_locked_and_audited(business_client, admin_token, restricted_token, db_session):
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    kind = await _create_type(business_client, admin_token, "EDIT_TYPE", "编辑类型")
    org = await _create_organization(business_client, admin_token, name="原名称", organization_type_id=kind["id"], effective_from=(today - timedelta(days=3)).isoformat())
    path = f"/api/v1/organizations/{org['id']}"
    body = dict(target_version=org["version"], edit_token=org["edit_token"], name="更正名称", organization_type_id=kind["id"], parent_organization_id=None, country_code="CN", command=_command())
    # ORG-EDIT-REASON-20261118: callers omit editing reasons; the server records its own marker.
    body["command"].pop("change_reason")
    denied = await business_client.post(path + "/corrections", headers=_auth(restricted_token), json=body)
    assert denied.status_code == 403
    corrected = await business_client.post(path + "/corrections", headers=_auth(admin_token), json=body)
    assert corrected.status_code == 200, corrected.text
    assert corrected.json()["effective_from"] == org["effective_from"]
    assert corrected.json()["version"] == org["version"]
    stale = await business_client.post(path + "/corrections", headers=_auth(admin_token), json=body)
    assert stale.status_code == 409
    # ORG-DRAG-20261118: a same-version correction must invalidate a dragged snapshot.
    guarded_plan = dict(name="拖动前旧名称", organization_type_id=kind["id"],
                        effective_date=(today + timedelta(days=5)).isoformat(),
                        edit_token=org["edit_token"], command=_command())
    stale_move = await business_client.post(path + "/versions", headers=_auth(admin_token), json=guarded_plan)
    assert stale_move.status_code == 409, stale_move.text
    assert stale_move.json()["code"] == "ORGANIZATION_EDIT_CONFLICT"
    future = await business_client.post(path + "/versions", headers=_auth(admin_token), json=dict(name="未来名称", organization_type_id=kind["id"], effective_date=(today + timedelta(days=5)).isoformat(), command=_command()))
    assert future.status_code == 201, future.text
    detail = (await business_client.get(path, headers=_auth(admin_token))).json()
    event = future.json()
    body.update(target_version=event["expected_version"] + 1, edit_token=detail["edit_token"], name="编辑未来名称", command=_command(detail["aggregate_version"]))
    body["command"].pop("change_reason")
    edited = await business_client.patch(f"/api/v1/organization-events/{event['id']}", headers=_auth(admin_token), json=body)
    assert edited.status_code == 200, edited.text
    assert edited.json()["effective_date"] == event["effective_date"]
    detail = (await business_client.get(path, headers=_auth(admin_token))).json()
    body.update(target_version=1, edit_token=detail["edit_token"], name="再次更正当前", command=_command(detail["aggregate_version"]))
    corrected = await business_client.post(path + "/corrections", headers=_auth(admin_token), json=body)
    assert corrected.status_code == 200, corrected.text
    applied = await business_client.post("/api/v1/organization-events/apply-due", headers=_auth(admin_token), params={"business_date": event["effective_date"]})
    assert applied.status_code == 200, applied.text
    historical = await business_client.post(path + "/corrections", headers=_auth(admin_token), json=body)
    assert historical.status_code == 409
    late_edit = await business_client.patch(f"/api/v1/organization-events/{event['id']}", headers=_auth(admin_token), json=body)
    assert late_edit.status_code == 409
    actions = (await db_session.scalars(select(AuditLog.action).where(AuditLog.object_id.in_([UUID(org["id"]), UUID(event["id"])])))).all()
    assert "organization.version.correct" in actions
    assert "organization.version.edit_planned" in actions
    system_audits = (await db_session.scalars(select(AuditLog).where(
        AuditLog.object_id.in_([UUID(org["id"]), UUID(event["id"])]),
        AuditLog.reason == "直接编辑（系统记录）",
    ))).all()
    assert {item.action for item in system_audits} >= {"organization.version.correct", "organization.version.edit_planned"}


def _command(expected_version: int = 1) -> dict[str, object]:
    return {
        "expected_version": expected_version,
        "idempotency_key": str(uuid4()),
        "change_reason": "合成组织测试",
    }


async def test_inline_relations_are_previewed_and_current_correction_preserves_history(business_client, admin_token, db_session):
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    past = today - timedelta(days=5)
    future_day = today + timedelta(days=5)
    legal = LegalEntity(code="EDIT_LEGAL", name="合成法人", country_code="CN", effective_from=past)
    person = Person(legal_name="合成负责人", display_name="合成负责人")
    db_session.add_all([legal, person])
    await db_session.flush()
    kind = await _create_type(business_client, admin_token, "INLINE", "关联编辑")
    created = await business_client.post("/api/v1/organizations", headers=_auth(admin_token), json=dict(name="合成部门", organization_type_id=kind["id"], effective_from=past.isoformat(), legal_entity_ids=[str(legal.id)], leader_person_ids=[str(person.id)], command=_command()))
    assert created.status_code == 201, created.text
    org = created.json()
    path = f"/api/v1/organizations/{org['id']}"
    first = (await business_client.get(path + "/relations", headers=_auth(admin_token))).json()
    assert first["legal_entity_ids"] == [str(legal.id)]
    assert first["leader_person_ids"] == [str(person.id)]
    corrected = await business_client.post(path + "/corrections", headers=_auth(admin_token), json=dict(target_version=1, edit_token=org["edit_token"], name="更正部门", organization_type_id=kind["id"], legal_entity_ids=[], leader_person_ids=[], command=_command()))
    assert corrected.status_code == 200, corrected.text
    history = (await business_client.get(path + "/relations", headers=_auth(admin_token), params={"effective_at": past.isoformat()})).json()
    current = (await business_client.get(path + "/relations", headers=_auth(admin_token))).json()
    assert history["leader_person_ids"] == [str(person.id)]
    assert current["leader_person_ids"] == []
    plan = await business_client.post(path + "/versions", headers=_auth(admin_token), json=dict(name="计划部门", organization_type_id=kind["id"], effective_date=future_day.isoformat(), legal_entity_ids=[str(legal.id)], leader_person_ids=[str(person.id)], command=_command()))
    assert plan.status_code == 201, plan.text
    preview = (await business_client.get(path + "/relations", headers=_auth(admin_token), params={"effective_at": future_day.isoformat()})).json()
    assert preview["leader_person_ids"] == [str(person.id)]
    current = (await business_client.get(path + "/relations", headers=_auth(admin_token))).json()
    assert current["leader_person_ids"] == []
    cancelled = await business_client.post(f"/api/v1/organization-events/{plan.json()['id']}/cancel", headers=_auth(admin_token), json=_command(2))
    assert cancelled.status_code == 200, cancelled.text
    preview = (await business_client.get(path + "/relations", headers=_auth(admin_token), params={"effective_at": future_day.isoformat()})).json()
    assert preview["leader_person_ids"] == []


async def test_drag_reparent_keeps_subtree_history_and_supports_idempotent_retry(business_client, admin_token):
    # ORG-DRAG-20261118: moving a node changes its parent, not the descendants or past tree.
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    past = (today - timedelta(days=10)).isoformat()
    kind = await _create_type(business_client, admin_token, "DRAG_TYPE", "拖动测试")
    async def create(name, parent=None):
        return await _create_organization(business_client, admin_token, name=name,
            organization_type_id=kind["id"], effective_from=past, parent_organization_id=parent)
    root = await create("根组织")
    moving = await create("待移动部门", root["id"])
    child = await create("随行子部门", moving["id"])
    target = await create("目标部门", root["id"])
    body = dict(name=moving["name"], organization_type_id=kind["id"],
        parent_organization_id=target["id"], country_code="CN", status="active",
        effective_date=today.isoformat(), edit_token=moving["edit_token"], command=_command())
    path = f"/api/v1/organizations/{moving['id']}/versions"
    moved = await business_client.post(path, headers=_auth(admin_token), json=body)
    assert moved.status_code == 201, moved.text
    assert moved.json()["status"] == "applied"
    retry = await business_client.post(path, headers=_auth(admin_token), json=body)
    assert retry.status_code == 201, retry.text
    assert retry.json()["id"] == moved.json()["id"]
    current_tree = (await business_client.get("/api/v1/organizations/tree", headers=_auth(admin_token))).json()
    assert _find_parent_code(current_tree, moving["code"]) == target["code"]
    assert _find_parent_code(current_tree, child["code"]) == moving["code"]
    past_tree = (await business_client.get("/api/v1/organizations/tree", headers=_auth(admin_token), params={"as_of": past})).json()
    assert _find_parent_code(past_tree, moving["code"]) == root["code"]


async def test_sibling_order_is_shared_and_rejects_partial_or_cross_parent_sets(business_client, admin_token, restricted_token):
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    kind = await _create_type(business_client, admin_token, "SORT", "排序")
    async def create(name, parent=None):
        return await _create_organization(business_client, admin_token, name=name,
            organization_type_id=kind["id"], effective_from=(today-timedelta(days=2)).isoformat(), parent_organization_id=parent)
    root = await create("集团")
    a, b = await create("A", root["id"]), await create("B", root["id"])
    child = await create("child", a["id"])
    path = "/api/v1/organizations/sibling-order"
    body = dict(parent_organization_id=root["id"], organization_ids=[b["id"], a["id"]])
    denied = await business_client.put(path, headers=_auth(restricted_token), json=body)
    assert denied.status_code == 403
    saved = await business_client.put(path, headers=_auth(admin_token), json=body)
    assert saved.status_code == 200, saved.text
    tree = (await business_client.get("/api/v1/organizations/tree", headers=_auth(admin_token))).json()
    assert [node["id"] for node in tree[0]["children"]] == [b["id"], a["id"]]
    assert tree[0]["children"][1]["children"][0]["id"] == child["id"]
    for invalid in ([a["id"]], [a["id"], a["id"]], [a["id"], child["id"]]):
        rejected = await business_client.put(path, headers=_auth(admin_token), json={**body, "organization_ids": invalid})
        assert rejected.status_code == 409, rejected.text
    detail = (await business_client.get(f"/api/v1/organizations/{a['id']}", headers=_auth(admin_token))).json()
    assert detail["version"] == 1


async def test_hrg_is_independent_versioned_and_limited(business_client, admin_token, db_session):
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    past, future = today-timedelta(days=5), today+timedelta(days=5)
    people = [Person(legal_name=f"HRG{i}", display_name=f"HRG{i}") for i in range(4)]
    db_session.add_all(people)
    await db_session.flush()
    ids = [str(person.id) for person in people]
    kind = await _create_type(business_client, admin_token, "HRG", "HRG测试")
    base = dict(name="HRG组织", organization_type_id=kind["id"], effective_from=past.isoformat(), command=_command())
    for invalid in (ids, [ids[0], ids[0]], [str(uuid4())]):
        bad = await business_client.post("/api/v1/organizations", headers=_auth(admin_token), json={**base, "command": _command(), "hrg_person_ids": invalid})
        assert bad.status_code == 422, bad.text
    created = await business_client.post("/api/v1/organizations", headers=_auth(admin_token), json={**base, "hrg_person_ids": ids[:3], "leader_person_ids": [ids[3]]})
    assert created.status_code == 201, created.text
    org = created.json()
    path = f"/api/v1/organizations/{org['id']}"
    async def relations(day=today):
        return (await business_client.get(path+"/relations", headers=_auth(admin_token), params={"effective_at": day.isoformat()})).json()
    assert set((await relations())["hrg_person_ids"]) == set(ids[:3])
    corrected = await business_client.post(path+"/corrections", headers=_auth(admin_token), json=dict(target_version=1, edit_token=org["edit_token"], name="HRG组织", organization_type_id=kind["id"], hrg_person_ids=[], command=_command()))
    assert corrected.status_code == 200, corrected.text
    assert (await relations())["hrg_person_ids"] == []
    assert (await relations())["leader_person_ids"] == [ids[3]]
    assert set((await relations(past))["hrg_person_ids"]) == set(ids[:3])
    planned = await business_client.post(path+"/versions", headers=_auth(admin_token), json=dict(name="未来HRG", organization_type_id=kind["id"], effective_date=future.isoformat(), hrg_person_ids=[ids[0]], command=_command()))
    assert planned.status_code == 201, planned.text
    assert (await relations(future))["hrg_person_ids"] == [ids[0]]
    # ORG-HRG-20261119: omitted/None relationships mean preserve the existing plan, not clear it.
    for optional_hrg in ({}, {"hrg_person_ids": None}):
        detail = (await business_client.get(path, headers=_auth(admin_token))).json()
        renamed = await business_client.patch(f"/api/v1/organization-events/{planned.json()['id']}", headers=_auth(admin_token), json=dict(target_version=2, edit_token=detail["edit_token"], name="仅改计划名称", organization_type_id=kind["id"], country_code=None, command=_command(2), **optional_hrg))
        assert renamed.status_code == 200, renamed.text
        assert renamed.json()["payload"]["country_code"] is None
        assert (await relations(future))["hrg_person_ids"] == [ids[0]]
    detail = (await business_client.get(path, headers=_auth(admin_token))).json()
    edited = await business_client.patch(f"/api/v1/organization-events/{planned.json()['id']}", headers=_auth(admin_token), json=dict(target_version=2, edit_token=detail["edit_token"], name="未来HRG", organization_type_id=kind["id"], hrg_person_ids=[ids[1]], command=_command(2)))
    assert edited.status_code == 200, edited.text
    assert (await relations(future))["hrg_person_ids"] == [ids[1]]
    detail = (await business_client.get(path, headers=_auth(admin_token))).json()
    cleared = await business_client.patch(f"/api/v1/organization-events/{planned.json()['id']}", headers=_auth(admin_token), json=dict(target_version=2, edit_token=detail["edit_token"], name="显式清空计划HRG", organization_type_id=kind["id"], hrg_person_ids=[], command=_command(2)))
    assert cleared.status_code == 200, cleared.text
    assert (await relations(future))["hrg_person_ids"] == []
    cancelled = await business_client.post(f"/api/v1/organization-events/{planned.json()['id']}/cancel", headers=_auth(admin_token), json=_command(2))
    assert cancelled.status_code == 200, cancelled.text
    assert (await relations(future))["hrg_person_ids"] == []
    latest = (await business_client.get(path, headers=_auth(admin_token))).json()
    applied = await business_client.post(path+"/versions", headers=_auth(admin_token), json=dict(name="今日HRG", organization_type_id=kind["id"], effective_date=today.isoformat(), hrg_person_ids=[ids[2]], command=_command(latest["aggregate_version"])))
    assert applied.status_code == 201, applied.text
    assert applied.json()["status"] == "applied"
    assert (await relations())["hrg_person_ids"] == [ids[2]]
    assert (await relations())["leader_person_ids"] == [ids[3]]
    assert set((await relations(past))["hrg_person_ids"]) == set(ids[:3])


async def _create_type(
    client: AsyncClient,
    token: str,
    code: str,
    name: str,
) -> dict[str, object]:
    response = await client.post(
        "/api/v1/organization-types",
        headers=_auth(token),
        json={"code": code, "name": name},
    )
    assert response.status_code == 201
    return response.json()


async def _create_organization(
    client: AsyncClient,
    token: str,
    *,
    name: str,
    organization_type_id: str,
    effective_from: str,
    parent_organization_id: str | None = None,
) -> dict[str, object]:
    response = await client.post(
        "/api/v1/organizations",
        headers=_auth(token),
        json={
            "name": name,
            "organization_type_id": organization_type_id,
            "parent_organization_id": parent_organization_id,
            "country_code": "CN",
            "effective_from": effective_from,
            "command": _command(),
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _find_parent_code(nodes: list[dict[str, object]], child_code: str) -> str | None:
    def visit(node: dict[str, object], parent_code: str | None) -> str | None:
        if node["code"] == child_code:
            return parent_code
        for child in node["children"]:
            result = visit(child, str(node["code"]))
            if result is not None:
                return result
        return None

    for node in nodes:
        result = visit(node, None)
        if result is not None:
            return result
    return None


async def test_referenced_organization_type_cannot_be_disabled(
    business_client: AsyncClient,
    admin_token: str,
) -> None:
    # 2026-11-18：部门类型维护不能破坏当前或未来组织的类型引用。
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    for offset, code in ((0, "QA_CURRENT"), (30, "QA_FUTURE")):
        item = await _create_type(business_client, admin_token, code, "合成类型")
        await _create_organization(
            business_client, admin_token, name="合成组织", organization_type_id=str(item["id"]),
            effective_from=(today + timedelta(days=offset)).isoformat(),
        )
        response = await business_client.patch(
            f"/api/v1/organization-types/{item['id']}", headers=_auth(admin_token),
            json={"is_active": False, "change_reason": "验收引用保护"},
        )
        assert response.status_code == 409, response.text
        assert response.json()["code"] == "ORGANIZATION_TYPE_IN_USE"


async def test_planned_type_reference_blocks_disable_until_cancelled(
    business_client: AsyncClient,
    admin_token: str,
) -> None:
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    old = await _create_type(business_client, admin_token, "QA_OLD", "旧类型")
    new = await _create_type(business_client, admin_token, "QA_NEW", "新类型")
    organization = await _create_organization(
        business_client, admin_token, name="合成组织", organization_type_id=str(old["id"]),
        effective_from=today.isoformat(),
    )
    scheduled = await business_client.post(
        f"/api/v1/organizations/{organization['id']}/versions", headers=_auth(admin_token),
        json={"name": "合成组织", "organization_type_id": new["id"], "parent_organization_id": None,
              "country_code": "CN", "status": "active", "effective_date": (today + timedelta(days=1)).isoformat(),
              "command": _command()},
    )
    assert scheduled.status_code == 201, scheduled.text
    url = f"/api/v1/organization-types/{new['id']}"
    payload = {"is_active": False, "change_reason": "合成停用"}
    blocked = await business_client.patch(url, headers=_auth(admin_token), json=payload)
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["code"] == "ORGANIZATION_TYPE_IN_USE"
    cancelled = await business_client.post(
        f"/api/v1/organization-events/{scheduled.json()['id']}/cancel",
        headers=_auth(admin_token), json=_command(expected_version=2),
    )
    assert cancelled.status_code == 200, cancelled.text
    allowed = await business_client.patch(url, headers=_auth(admin_token), json=payload)
    assert allowed.status_code == 200, allowed.text


async def test_organization_type_crud_and_permissions(
    business_client: AsyncClient,
    admin_token: str,
    restricted_token: str,
) -> None:
    group_type = await _create_type(
        business_client,
        admin_token,
        "GROUP",
        "集团",
    )
    duplicate = await business_client.post(
        "/api/v1/organization-types",
        headers=_auth(admin_token),
        json={"code": "GROUP", "name": "重复集团"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "ORGANIZATION_TYPE_CODE_CONFLICT"

    updated = await business_client.patch(
        f"/api/v1/organization-types/{group_type['id']}",
        headers=_auth(admin_token),
        json={"is_active": False, "change_reason": "合成停用测试"},
    )
    assert updated.status_code == 200
    assert updated.json()["code"] == "GROUP"
    assert updated.json()["is_active"] is False

    listed = await business_client.get(
        "/api/v1/organization-types",
        headers=_auth(restricted_token),
    )
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == group_type["id"]

    denied = await business_client.patch(
        f"/api/v1/organization-types/{group_type['id']}",
        headers=_auth(restricted_token),
        json={"is_active": False, "change_reason": "合成权限测试"},
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "PERMISSION_DENIED"


async def test_mixed_case_type_code_and_reason_free_edit_are_preserved(business_client, admin_token, db_session):
    # ORG-TYPE-CODE-20261118 / ORG-EDIT-REASON-20261118: no uppercasing, no user-supplied edit reason.
    created = await _create_type(business_client, admin_token, "Corp001", "集团")
    assert created["code"] == "Corp001"
    updated = await business_client.patch(
        f"/api/v1/organization-types/{created['id']}", headers=_auth(admin_token),
        json={"name": "集团修正", "sort_order": 1},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["code"] == "Corp001"
    assert updated.json()["name"] == "集团修正"
    duplicate = await business_client.post("/api/v1/organization-types", headers=_auth(admin_token),
        json={"code": "Corp001", "name": "重复"})
    assert duplicate.status_code == 409
    audit = await db_session.scalar(select(AuditLog).where(
        AuditLog.object_id == UUID(created["id"]), AuditLog.action == "organization.type.update",
    ))
    assert audit is not None
    assert audit.reason == "直接编辑（系统记录）"


async def test_current_tree_future_detail_cycle_and_version_conflicts(
    business_client: AsyncClient,
    admin_token: str,
) -> None:
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    tomorrow = today + timedelta(days=1)
    group_type = await _create_type(business_client, admin_token, "GROUP", "集团")
    bg_type = await _create_type(business_client, admin_token, "BG", "事业群")
    bu_type = await _create_type(business_client, admin_token, "BU", "事业部")
    await _create_type(business_client, admin_token, "DEPARTMENT", "部门")

    group = await _create_organization(
        business_client,
        admin_token,
        name="合成集团",
        organization_type_id=str(group_type["id"]),
        effective_from=today.isoformat(),
    )
    bg1 = await _create_organization(
        business_client,
        admin_token,
        name="合成事业群一",
        organization_type_id=str(bg_type["id"]),
        parent_organization_id=str(group["id"]),
        effective_from=today.isoformat(),
    )
    bu = await _create_organization(
        business_client,
        admin_token,
        name="合成事业部",
        organization_type_id=str(bu_type["id"]),
        parent_organization_id=str(bg1["id"]),
        effective_from=today.isoformat(),
    )
    bg2 = await _create_organization(
        business_client,
        admin_token,
        name="合成事业群二",
        organization_type_id=str(bg_type["id"]),
        parent_organization_id=str(group["id"]),
        effective_from=today.isoformat(),
    )
    assert [group["code"], bg1["code"], bu["code"], bg2["code"]] == [
        "000001",
        "000002",
        "000003",
        "000004",
    ]

    move_command = _command(expected_version=1)
    move_payload = {
        "name": bu["name"],
        "organization_type_id": bu["organization_type_id"],
        "parent_organization_id": bg2["id"],
        "country_code": "CN",
        "status": "active",
        "effective_date": tomorrow.isoformat(),
        "command": move_command,
    }
    scheduled = await business_client.post(
        f"/api/v1/organizations/{bu['id']}/versions",
        headers=_auth(admin_token),
        json=move_payload,
    )
    assert scheduled.status_code == 201, scheduled.text
    assert scheduled.json()["status"] == "planned"

    repeated = await business_client.post(
        f"/api/v1/organizations/{bu['id']}/versions",
        headers=_auth(admin_token),
        json=move_payload,
    )
    assert repeated.status_code == 201
    assert repeated.json()["id"] == scheduled.json()["id"]

    current_tree = await business_client.get(
        "/api/v1/organizations/tree",
        headers=_auth(admin_token),
    )
    assert current_tree.status_code == 200
    assert _find_parent_code(current_tree.json(), str(bu["code"])) == bg1["code"]

    future_detail = await business_client.get(
        f"/api/v1/organizations/{bu['id']}?effective_at={tomorrow.isoformat()}",
        headers=_auth(admin_token),
    )
    assert future_detail.status_code == 200
    assert future_detail.json()["parent_organization_code"] == bg2["code"]
    assert future_detail.json()["version"] == 2

    future_tree = await business_client.get(
        f"/api/v1/organizations/tree?effective_at={tomorrow.isoformat()}",
        headers=_auth(admin_token),
    )
    assert future_tree.status_code == 422
    assert future_tree.json()["code"] == "CURRENT_TREE_ONLY"

    stale_payload = {**move_payload, "command": _command(expected_version=1)}
    stale = await business_client.post(
        f"/api/v1/organizations/{bu['id']}/versions",
        headers=_auth(admin_token),
        json=stale_payload,
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "VERSION_CONFLICT"

    cycle = await business_client.post(
        f"/api/v1/organizations/{group['id']}/versions",
        headers=_auth(admin_token),
        json={
            "name": group["name"],
            "organization_type_id": group["organization_type_id"],
            "parent_organization_id": bu["id"],
            "country_code": "CN",
            "status": "active",
            "effective_date": tomorrow.isoformat(),
            "command": _command(expected_version=1),
        },
    )
    assert cycle.status_code == 409
    assert cycle.json()["code"] == "ORGANIZATION_CYCLE"

    legacy_bypass = await business_client.post(
        "/api/v1/workforce/organizations",
        headers=_auth(admin_token),
        json={"code": "888888"},
    )
    assert legacy_bypass.status_code == 404


async def test_apply_cancel_history_audit_and_outbox(
    business_client: AsyncClient,
    admin_token: str,
    restricted_token: str,
    db_session: AsyncSession,
) -> None:
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    tomorrow = today + timedelta(days=1)
    day_after = today + timedelta(days=2)
    group_type = await _create_type(business_client, admin_token, "GROUP", "集团")
    bg_type = await _create_type(business_client, admin_token, "BG", "事业群")
    bu_type = await _create_type(business_client, admin_token, "BU", "事业部")
    group = await _create_organization(
        business_client,
        admin_token,
        name="合成集团",
        organization_type_id=str(group_type["id"]),
        effective_from=today.isoformat(),
    )
    bg1 = await _create_organization(
        business_client,
        admin_token,
        name="合成事业群一",
        organization_type_id=str(bg_type["id"]),
        parent_organization_id=str(group["id"]),
        effective_from=today.isoformat(),
    )
    bg2 = await _create_organization(
        business_client,
        admin_token,
        name="合成事业群二",
        organization_type_id=str(bg_type["id"]),
        parent_organization_id=str(group["id"]),
        effective_from=today.isoformat(),
    )
    bu = await _create_organization(
        business_client,
        admin_token,
        name="合成事业部",
        organization_type_id=str(bu_type["id"]),
        parent_organization_id=str(bg1["id"]),
        effective_from=today.isoformat(),
    )

    client_code = await business_client.post(
        "/api/v1/organizations",
        headers=_auth(admin_token),
        json={
            "code": "999999",
            "name": "禁止指定编码",
            "organization_type_id": bu_type["id"],
            "effective_from": today.isoformat(),
            "command": _command(),
        },
    )
    assert client_code.status_code == 422
    assert client_code.json()["code"] == "REQUEST_VALIDATION_FAILED"

    scheduled = await business_client.post(
        f"/api/v1/organizations/{bu['id']}/versions",
        headers=_auth(admin_token),
        json={
            "name": bu["name"],
            "organization_type_id": bu["organization_type_id"],
            "parent_organization_id": bg2["id"],
            "country_code": "CN",
            "status": "active",
            "effective_date": tomorrow.isoformat(),
            "command": _command(expected_version=1),
        },
    )
    assert scheduled.status_code == 201

    denied_apply = await business_client.post(
        f"/api/v1/organization-events/apply-due?business_date={tomorrow.isoformat()}",
        headers=_auth(restricted_token),
    )
    assert denied_apply.status_code == 403
    assert denied_apply.json()["code"] == "PERMISSION_DENIED"

    applied = await business_client.post(
        f"/api/v1/organization-events/apply-due?business_date={tomorrow.isoformat()}",
        headers=_auth(admin_token),
    )
    assert applied.status_code == 200
    assert applied.json()["applied_count"] == 1

    historical = await business_client.get(
        f"/api/v1/organizations/{bu['id']}?effective_at={today.isoformat()}",
        headers=_auth(admin_token),
    )
    effective = await business_client.get(
        f"/api/v1/organizations/{bu['id']}?effective_at={tomorrow.isoformat()}",
        headers=_auth(admin_token),
    )
    assert historical.json()["parent_organization_code"] == bg1["code"]
    assert historical.json()["version"] == 1
    assert effective.json()["parent_organization_code"] == bg2["code"]
    assert effective.json()["version"] == 2

    second = await business_client.post(
        f"/api/v1/organizations/{bu['id']}/versions",
        headers=_auth(admin_token),
        json={
            "name": "合成事业部新名称",
            "organization_type_id": bu["organization_type_id"],
            "parent_organization_id": bg2["id"],
            "country_code": "CN",
            "status": "active",
            "effective_date": day_after.isoformat(),
            "command": _command(expected_version=2),
        },
    )
    assert second.status_code == 201

    cancelled = await business_client.post(
        f"/api/v1/organization-events/{second.json()['id']}/cancel",
        headers=_auth(admin_token),
        json=_command(expected_version=3),
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    # Requirement: ORG-PROT-002 — 组织详情的变更记录必须同时呈现创建、已生效和已取消事件。
    change_history = await business_client.get(
        f"/api/v1/organizations/{bu['id']}/events",
        headers=_auth(restricted_token),
    )
    assert change_history.status_code == 200
    assert change_history.json()["total"] == 3
    history_by_id = {item["id"]: item for item in change_history.json()["items"]}
    assert history_by_id[scheduled.json()["id"]]["status"] == "applied"
    assert history_by_id[second.json()["id"]]["status"] == "cancelled"
    assert any(item["event_type"] == "CREATE" for item in change_history.json()["items"])

    event = await db_session.scalar(
        select(OrganizationEvent).where(
            OrganizationEvent.id == UUID(scheduled.json()["id"])
        )
    )
    apply_audit = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "organization.version.apply",
            AuditLog.object_id == UUID(str(bu["id"])),
        )
    )
    outbox = await db_session.scalar(
        select(OutboxEvent).where(
            OutboxEvent.event_type == "organization.version.applied",
            OutboxEvent.aggregate_id == UUID(str(bu["id"])),
        )
    )
    assert event is not None and event.status == "applied"
    assert apply_audit is not None
    assert apply_audit.trace_id == applied.headers["X-Trace-ID"]
    assert outbox is not None
    assert set(outbox.payload) == {"organization_id", "event_id", "version"}


async def test_organization_version_rejects_inactive_parent(
    business_client: AsyncClient,
    admin_token: str,
) -> None:
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    tomorrow = today + timedelta(days=1)
    day_after = today + timedelta(days=2)
    organization_type = await _create_type(
        business_client,
        admin_token,
        "INACTIVE_PARENT_TEST",
        "停用上级测试类型",
    )
    parent = await _create_organization(
        business_client,
        admin_token,
        name="合成待停用上级",
        organization_type_id=str(organization_type["id"]),
        effective_from=today.isoformat(),
    )
    child = await _create_organization(
        business_client,
        admin_token,
        name="合成下级",
        organization_type_id=str(organization_type["id"]),
        effective_from=today.isoformat(),
    )
    deactivate_parent = await business_client.post(
        f"/api/v1/organizations/{parent['id']}/versions",
        headers=_auth(admin_token),
        json={
            "name": parent["name"],
            "organization_type_id": parent["organization_type_id"],
            "country_code": "CN",
            "status": "inactive",
            "effective_date": tomorrow.isoformat(),
            "command": _command(expected_version=1),
        },
    )
    assert deactivate_parent.status_code == 201, deactivate_parent.text

    rejected = await business_client.post(
        f"/api/v1/organizations/{child['id']}/versions",
        headers=_auth(admin_token),
        json={
            "name": child["name"],
            "organization_type_id": child["organization_type_id"],
            "parent_organization_id": parent["id"],
            "country_code": "CN",
            "status": "active",
            "effective_date": day_after.isoformat(),
            "command": _command(expected_version=1),
        },
    )
    assert rejected.status_code == 422, rejected.text
    assert rejected.json()["code"] == "ORGANIZATION_PARENT_NOT_ACTIVE"
