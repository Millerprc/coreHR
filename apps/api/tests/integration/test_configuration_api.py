# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from uuid import UUID, uuid4

from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from hris.modules.workforce.models import AuditLog


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_dictionary(
    client: AsyncClient,
    token: str,
    *,
    code: str,
    name: str,
) -> dict[str, object]:
    response = await client.post(
        "/api/v1/configuration/dictionaries",
        headers=_auth(token),
        json={"code": code, "name": name},
    )
    assert response.status_code == 201
    return response.json()


async def test_dictionary_create_and_list(
    business_client: AsyncClient,
    admin_token: str,
) -> None:
    created = await _create_dictionary(
        business_client,
        admin_token,
        code="EMPLOYEE_TYPE",
        name="人员类型",
    )

    response = await business_client.get(
        "/api/v1/configuration/dictionaries",
        headers=_auth(admin_token),
    )

    assert response.status_code == 200
    items = response.json()["items"]
    # 断言不依赖"库里没有预置字典"这个前提：迁移种子（员工标签库）与用例新建的字典共存。
    assert response.json()["total"] == len(items)
    assert any(item["id"] == created["id"] for item in items)
    assert any(item["code"] == created["code"] for item in items)


async def test_dictionary_conflicts_parent_rules_and_safe_deactivation(
    business_client: AsyncClient,
    admin_token: str,
    db_session: AsyncSession,
) -> None:
    first = await _create_dictionary(
        business_client,
        admin_token,
        code="JOB_LEVEL",
        name="职级",
    )
    second = await _create_dictionary(
        business_client,
        admin_token,
        code="JOB_GRADE",
        name="职等",
    )

    duplicate = await business_client.post(
        "/api/v1/configuration/dictionaries",
        headers=_auth(admin_token),
        json={"code": "JOB_LEVEL", "name": "重复"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "DICTIONARY_CODE_CONFLICT"

    parent = await business_client.post(
        f"/api/v1/configuration/dictionaries/{first['id']}/items",
        headers=_auth(admin_token),
        json={"code": "LEVEL_6", "name": "六级"},
    )
    assert parent.status_code == 201

    duplicate_item = await business_client.post(
        f"/api/v1/configuration/dictionaries/{first['id']}/items",
        headers=_auth(admin_token),
        json={"code": "LEVEL_6", "name": "重复"},
    )
    assert duplicate_item.status_code == 409
    assert duplicate_item.json()["code"] == "DICTIONARY_ITEM_CODE_CONFLICT"

    invalid_parent = await business_client.post(
        f"/api/v1/configuration/dictionaries/{second['id']}/items",
        headers=_auth(admin_token),
        json={
            "code": "GRADE_2",
            "name": "二级",
            "parent_item_id": parent.json()["id"],
        },
    )
    assert invalid_parent.status_code == 422
    assert invalid_parent.json()["code"] == "DICTIONARY_ITEM_PARENT_INVALID"

    child = await business_client.post(
        f"/api/v1/configuration/dictionaries/{first['id']}/items",
        headers=_auth(admin_token),
        json={
            "code": "LEVEL_6_PRO",
            "name": "六级专业总",
            "parent_item_id": parent.json()["id"],
        },
    )
    assert child.status_code == 201
    assert child.json()["level"] == 1

    in_use = await business_client.post(
        f"/api/v1/configuration/dictionary-items/{parent.json()['id']}/deactivate",
        headers=_auth(admin_token),
        json={"reason": "合成数据验证"},
    )
    assert in_use.status_code == 409
    assert in_use.json()["code"] == "DICTIONARY_ITEM_IN_USE"

    deactivated = await business_client.post(
        f"/api/v1/configuration/dictionary-items/{child.json()['id']}/deactivate",
        headers=_auth(admin_token),
        json={"reason": "合成数据验证"},
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False

    audit = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "configuration.item.deactivate",
            AuditLog.object_id == UUID(child.json()["id"]),
        )
    )
    assert audit is not None
    assert audit.reason == "合成数据验证"
    assert audit.trace_id == deactivated.headers["X-Trace-ID"]
    assert audit.before_payload["is_active"] is True
    assert audit.after_payload["is_active"] is False


async def test_configuration_routes_deny_unknown_scope_and_physical_delete(
    business_client: AsyncClient,
    admin_token: str,
    restricted_token: str,
) -> None:
    dictionary = await _create_dictionary(
        business_client,
        admin_token,
        code="EMPLOYEE_STATUS",
        name="人员状态",
    )

    denied = await business_client.get(
        "/api/v1/configuration/dictionaries",
        headers=_auth(restricted_token),
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "PERMISSION_DENIED"

    no_delete = await business_client.delete(
        f"/api/v1/configuration/dictionaries/{dictionary['id']}?request_id={uuid4()}",
        headers=_auth(admin_token),
    )
    assert no_delete.status_code == 405


async def test_dictionary_reparent_updates_descendant_levels_and_rejects_cycles(
    business_client: AsyncClient,
    admin_token: str,
) -> None:
    dictionary = await _create_dictionary(
        business_client,
        admin_token,
        code="JOB_FAMILY",
        name="职类",
    )

    ids: list[str] = []
    parent_id: str | None = None
    for code, name in (
        ("TECH", "技术"),
        ("BACKEND", "后端"),
        ("PYTHON", "Python"),
    ):
        response = await business_client.post(
            f"/api/v1/configuration/dictionaries/{dictionary['id']}/items",
            headers=_auth(admin_token),
            json={"code": code, "name": name, "parent_item_id": parent_id},
        )
        assert response.status_code == 201
        ids.append(response.json()["id"])
        parent_id = response.json()["id"]

    moved = await business_client.patch(
        f"/api/v1/configuration/dictionary-items/{ids[1]}",
        headers=_auth(admin_token),
        json={"parent_item_id": None},
    )
    # EDIT-UNUSED-20261126: a child reference now protects structural edits.
    assert moved.status_code == 409

    listed = await business_client.get(
        f"/api/v1/configuration/dictionaries/{dictionary['id']}/items",
        headers=_auth(admin_token),
    )
    levels = {item["id"]: item["level"] for item in listed.json()["items"]}
    assert levels[ids[2]] == 2

    cycle = await business_client.patch(
        f"/api/v1/configuration/dictionary-items/{ids[1]}",
        headers=_auth(admin_token),
        json={"parent_item_id": ids[2]},
    )
    assert cycle.status_code == 422
    assert cycle.json()["code"] == "DICTIONARY_ITEM_PARENT_INVALID"

    leaf_move = await business_client.patch(f"/api/v1/configuration/dictionary-items/{ids[2]}", headers=_auth(admin_token), json={"parent_item_id": None})
    assert leaf_move.status_code == 200
    assert leaf_move.json()["level"] == 0


async def test_unused_dictionary_and_item_codes_are_editable(business_client, admin_token, restricted_token):
    dictionary = await _create_dictionary(business_client, admin_token, code="CUSTOM_UNUSED", name="自定义")
    path = f"/api/v1/configuration/dictionaries/{dictionary['id']}"
    denied = await business_client.patch(path, headers=_auth(restricted_token), json={"name": "禁止"})
    assert denied.status_code == 403
    changed = await business_client.patch(path, headers=_auth(admin_token), json={"code": "CUSTOM_RENAMED", "description": "修改说明"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["code"] == "CUSTOM_RENAMED"
    row = await business_client.post(path+"/items", headers=_auth(admin_token), json={"code": "OLD", "name": "原项目"})
    item_path = f"/api/v1/configuration/dictionary-items/{row.json()['id']}"
    edited = await business_client.patch(item_path, headers=_auth(admin_token), json={"code": "NEW", "name": "新项目"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["code"] == "NEW"
    protected = await business_client.patch(path, headers=_auth(admin_token), json={"code": "NO_MORE"})
    assert protected.status_code == 409
    description = await business_client.patch(path, headers=_auth(admin_token), json={"name": "仍可改名称"})
    assert description.status_code == 200
    duplicate = await business_client.post(path+"/items", headers=_auth(admin_token), json={"code": "DUP", "name": "重复"})
    conflict = await business_client.patch(item_path, headers=_auth(admin_token), json={"code": "DUP"})
    assert duplicate.status_code == 201 and conflict.status_code == 409


async def test_reserved_dictionary_identity_but_unused_employee_type_can_be_renamed(business_client, admin_token):
    dictionary = await _create_dictionary(business_client, admin_token, code="EMPLOYEE_TYPE", name="人员类型")
    path = f"/api/v1/configuration/dictionaries/{dictionary['id']}"
    changed = await business_client.patch(path, headers=_auth(admin_token), json={"code": "UNSAFE"})
    assert changed.status_code == 409
    row = await business_client.post(path+"/items", headers=_auth(admin_token), json={"code": "STAFF", "name": "正式员工"})
    item_path = f"/api/v1/configuration/dictionary-items/{row.json()['id']}"
    # PEOPLE-DICT-20261201: protect the dictionary identity, not every unused item.
    renamed = await business_client.patch(item_path, headers=_auth(admin_token), json={"code": "UNSAFE"})
    assert renamed.status_code == 200
    assert renamed.json()["code"] == "UNSAFE"
    assert (await business_client.patch(item_path, headers=_auth(admin_token), json={"name": "正式"})).status_code == 200


async def test_validated_import_protects_dictionary_codes(business_client, admin_token, db_session):
    dictionary = await _create_dictionary(business_client, admin_token, code="IMPORT_REF", name="导入引用")
    path = f"/api/v1/configuration/dictionaries/{dictionary['id']}"
    validated = await business_client.post(
        "/api/v1/governance/import-batches/validate", headers=_auth(admin_token),
        json={"entity_type": "dictionary_item", "source_system": "synthetic",
              "source_table": "edit_reference", "idempotency_key": str(uuid4()),
              "rows": [{"source_record_id": "one", "data": {
                  "dictionary_code": "IMPORT_REF", "code": "ONE", "name": "合成项目"}}]},
    )
    assert validated.status_code == 201, validated.text
    assert validated.json()["valid_rows"] == 1
    # EDIT-UNUSED-20261126: validation must lock reference reads, not just execution writes.
    locks = await db_session.scalars(text(
        "SELECT relation::regclass::text FROM pg_locks WHERE pid = pg_backend_pid() "
        "AND mode = 'ShareRowExclusiveLock' AND granted"
    ))
    assert {"data_dictionaries", "data_dictionary_items"} <= set(locks)
    blocked = await business_client.patch(path, headers=_auth(admin_token), json={"code": "RENAMED"})
    assert blocked.status_code == 409
    executed = await business_client.post(
        f"/api/v1/governance/import-batches/{validated.json()['id']}/execute",
        headers=_auth(admin_token), json={"reason": "合成测试"},
    )
    assert executed.status_code == 200, executed.text
    assert executed.json()["imported_rows"] == 1
