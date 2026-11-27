# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""EDIT-UNUSED-20261126: code correction is guarded, descriptive edits remain available."""
from datetime import date
from uuid import uuid4

from .test_organization_api import _auth, _command, _create_organization, _create_type


async def test_unused_type_code_edit_and_used_type_protection(business_client, admin_token, restricted_token):
    item = await _create_type(business_client, admin_token, "EDIT_UNUSED", "原名称")
    path = f"/api/v1/organization-types/{item['id']}"
    denied = await business_client.patch(path, headers=_auth(restricted_token), json={"code": "RENAMED"})
    assert denied.status_code == 403
    changed = await business_client.patch(path, headers=_auth(admin_token), json={"code": "RENAMED", "name": "新名称"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["code"] == "RENAMED"
    await _create_type(business_client, admin_token, "DUPLICATE", "重复")
    duplicate = await business_client.patch(path, headers=_auth(admin_token), json={"code": "DUPLICATE"})
    assert duplicate.status_code == 409
    await _create_organization(business_client, admin_token, name="引用组织", organization_type_id=item["id"], effective_from=date.today().isoformat())
    used = await business_client.patch(path, headers=_auth(admin_token), json={"code": "REJECTED"})
    assert used.status_code == 409
    renamed = await business_client.patch(path, headers=_auth(admin_token), json={"name": "可改显示名"})
    assert renamed.status_code == 200
    assert renamed.json()["code"] == "RENAMED"


async def test_cost_center_edit_guards_version_and_references(business_client, admin_token):
    fields = dict(code="COST_UNUSED", name="成本中心", country_code="CN", effective_from="2026-01-01")
    created = await business_client.post("/api/v1/cost-centers", headers=_auth(admin_token), json=fields)
    assert created.status_code == 201, created.text
    center = created.json()
    path = f"/api/v1/cost-centers/{center['id']}"
    changed = await business_client.patch(path, headers=_auth(admin_token), json={**fields, "code": "COST_EDITED", "expected_version": 1})
    assert changed.status_code == 200, changed.text
    stale = await business_client.patch(path, headers=_auth(admin_token), json={**fields, "expected_version": 1})
    assert stale.status_code == 409
    kind = await _create_type(business_client, admin_token, "COST_TYPE", "类型")
    org = await _create_organization(business_client, admin_token, name="分摊组织", organization_type_id=kind["id"], effective_from="2026-01-01")
    allocation = await business_client.put(f"/api/v1/organizations/{org['id']}/cost-allocation", headers=_auth(admin_token), json={"effective_from": "2026-01-01", "command": _command(), "lines": [{"cost_center_id": center["id"], "allocation_percent": "100.0000"}]})
    assert allocation.status_code == 200, allocation.text
    blocked = await business_client.patch(path, headers=_auth(admin_token), json={**fields, "expected_version": 2})
    assert blocked.status_code == 409
    renamed = await business_client.patch(path, headers=_auth(admin_token), json={**fields, "code": "COST_EDITED", "name": "显示名", "expected_version": 2})
    assert renamed.status_code == 200, renamed.text


async def test_validated_organization_import_protects_type_code(business_client, admin_token):
    item = await _create_type(business_client, admin_token, "IMPORT_TYPE", "类型")
    response = await business_client.post("/api/v1/governance/import-batches/validate", headers=_auth(admin_token), json={
        "entity_type": "organization", "source_system": "synthetic", "source_table": "org_edit_ref",
        "idempotency_key": str(uuid4()), "rows": [{"source_record_id": "org", "data": {
            "code": "IMPORT_ROOT", "name": "合成根组织", "organization_type_code": "IMPORT_TYPE", "effective_from": "2026-01-01",
        }}],
    })
    assert response.status_code == 201, response.text
    assert response.json()["valid_rows"] == 1
    blocked = await business_client.patch(f"/api/v1/organization-types/{item['id']}", headers=_auth(admin_token), json={"code": "RENAMED"})
    assert blocked.status_code == 409, blocked.text
    executed = await business_client.post(f"/api/v1/governance/import-batches/{response.json()['id']}/execute", headers=_auth(admin_token), json={"reason": "synthetic"})
    assert executed.status_code == 200, executed.text
    assert executed.json()["imported_rows"] == 1
