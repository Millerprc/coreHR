# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ORG-HRG-UNIFIED-20261201: duplicate entry rejection and non-destructive migration."""
import importlib.util
from datetime import date
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text

from hris.modules.workforce.models import Person


@pytest.mark.parametrize("bp_type", ["HRBP", "HRG"])
async def test_duplicate_hrg_identity_is_rejected(business_client, admin_token, bp_type):
    response = await business_client.post("/api/v1/bp-memberships", headers={"Authorization": f"Bearer {admin_token}"}, json={
        "person_id": str(uuid4()), "bp_type": bp_type, "organization_ids": [str(uuid4())],
        "effective_from": date.today().isoformat(),
        "command": {"expected_version": 1, "idempotency_key": str(uuid4()), "change_reason": "合成测试"},
    })
    assert response.status_code == 422
    assert any("部门详情的HRG字段维护" in item["message"] for item in response.json()["details"])


@pytest.mark.parametrize("bp_type", ["HRBP", "HRG"])
async def test_migration_stops_without_deleting_legacy_identity(db_session, monkeypatch, bp_type):
    # Recreate a legacy installation in this rollback-only dedicated test DB.
    await db_session.execute(text("ALTER TABLE person_bp_memberships DROP CONSTRAINT ck_person_bp_memberships_bp_type_allowed"))
    person = Person(legal_name="合成旧身份", display_name="合成旧身份", status="active")
    db_session.add(person)
    await db_session.flush()
    identity_id = uuid4()
    await db_session.execute(text(
        "INSERT INTO person_bp_memberships (id, person_id, bp_type, effective_from, version, status) "
        "VALUES (:id, :person, :kind, CURRENT_DATE, 1, 'active')"
    ), {"id": identity_id, "person": person.id, "kind": bp_type})
    path = Path.cwd() / "alembic/versions/f3a000000008_unify_hrg_entry.py"
    spec = importlib.util.spec_from_file_location("hrg_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    def run_migration(connection):
        monkeypatch.setattr(module, "op", Operations(MigrationContext.configure(connection)))
        with pytest.raises(RuntimeError, match="人工确认迁移"):
            module.upgrade()
    await (await db_session.connection()).run_sync(run_migration)
    assert await db_session.scalar(text("SELECT bp_type FROM person_bp_memberships WHERE id=:id"), {"id": identity_id}) == bp_type
