# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from base64 import b64encode

import pytest
from hris.core.config import get_settings

pytestmark = pytest.mark.asyncio
ADMIN = "/api/v1/lifecycle/candidates"
PORTAL = "/api/v1/ats/portal"


@pytest.fixture
def identity_settings(monkeypatch):
    settings = get_settings()
    for k, v in {
        "personnel_encryption_keys": {"fixture":b64encode(bytes(range(32))).decode()},
        "personnel_active_key_version":"fixture",
        "personnel_search_key":b64encode(bytes(reversed(range(32)))).decode(),
        "ats_demo_enabled":True,"app_env":"test",
        "ats_demo_accounts":{"13600001111":"000000","13600002222":"111111"},
        "ats_demo_emails":{"fixture@example.org":"222222"},
    }.items():
        monkeypatch.setattr(settings,k,v)


async def test_hr_dedup_and_login_boundary(business_client,admin_token,identity_settings):
    client=business_client
    headers={"Authorization":"Bearer "+admin_token}
    async def create(**contact):
        return await client.post(ADMIN,headers=headers,json={"display_name":"合成档案","contact_payload":contact})
    async def login(phone,code):
        return await client.post(PORTAL+"/login",json={"phone":phone,"code":code})
    assert (await create()).status_code==422
    a=await create(email=" Fixture@EXAMPLE.org ")
    assert a.status_code==201,a.text
    assert (await create(email="fixture@example.org")).status_code==409
    b=await create(phone="+86 136-0000-1111")
    assert b.status_code==201,b.text
    conflict=await create(email="fixture@example.org", mobile="13600001111")
    assert conflict.status_code==409 and "分别属于" in conflict.text
    assert (await login("13600001111","000000")).status_code==409
    session=await login("13600002222","111111")
    assert session.status_code==200,session.text
    user={"Authorization":"Bearer "+session.json()["token"]}
    assert (await create(mobile="13600002222")).status_code==409
    assert (await client.put(PORTAL+"/account",headers=user,json={
        "kind":"email","value":"fixture@example.org","current_code":"111111","new_code":"222222"})).status_code==409
    assert (await client.patch(ADMIN+"/"+a.json()["id"],headers=headers,json={
        "contact_payload":{"email":"new@example.org"},"change_reason":"合成修正"})).status_code==200
    assert (await client.put(PORTAL+"/account",headers=user,json={
        "kind":"email","value":"fixture@example.org","current_code":"111111","new_code":"222222"})).status_code==204
    assert (await create(email="FIXTURE@example.org")).status_code==409


async def test_admin_candidate_reads_current_resume_and_bound_phone(business_client, admin_token, identity_settings):
    client = business_client
    admin = {"Authorization": "Bearer " + admin_token}
    phone = "13600002222"
    session = await client.post(PORTAL + "/login", json={"phone": phone, "code": "111111"})
    user = {"Authorization": "Bearer " + session.json()["token"]}
    hr = await client.post(ADMIN, headers=admin, json={
        "display_name": "HR录入", "contact_payload": {"phone": "13600003333"}})
    assert hr.status_code == 201
    items = (await client.get(ADMIN, headers=admin)).json()["items"]
    assert any(r["display_name"] == "HR录入" and r["contact_payload"]["mobile"] == "13600003333" for r in items)
    demo = next(r for r in items if r["contact_payload"].get("mobile") == phone)
    detail = ADMIN + "/" + demo["id"]
    for resume, expected in [
        ({"name": "旧版姓名"}, "旧版姓名"),
        ({"schema_version": 2, "basic": {"legal_name": "证件姓名", "display_name": "显示姓名"}}, "显示姓名"),
        ({"schema_version": 2, "basic": {"legal_name": "更新姓名"}}, "更新姓名"),
    ]:
        assert (await client.put(PORTAL + "/profile/resume", headers=user, json=resume)).status_code == 204
        row = (await client.get(detail, headers=admin)).json()
        page = (await client.get(ADMIN, headers=admin)).json()["items"]
        assert row in page and row["display_name"] == expected and row["contact_payload"]["mobile"] == phone
    assert (await client.delete(PORTAL + "/profile/resume", headers=user)).status_code == 204
    row = (await client.get(detail, headers=admin)).json()
    assert row["display_name"] == demo["display_name"] and row["contact_payload"]["mobile"] == phone


@pytest.mark.parametrize("duplicate",[False, True])
async def test_contact_migration_legacy_rows(db_session, identity_settings, duplicate):
    """只用测试事务内的临时表检验存量回填，不读取或改写实际候选人。"""
    import importlib.util
    from pathlib import Path
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import text
    migration_file = Path(__file__).resolve().parents[2]/"alembic/versions/a71200000014_candidate_contact_keys.py"
    spec = importlib.util.spec_from_file_location("contact_migration_v1", migration_file)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    def check(conn):
        for sql in ("CREATE TEMP TABLE candidates(id uuid,contact_payload json)",
                    "CREATE TEMP TABLE ats_demo_identities(candidate_id uuid,phone text)",
                    "CREATE TEMP TABLE ats_profile_parts(candidate_id uuid,kind text,key_version text,nonce bytea,ciphertext bytea)"):
            conn.exec_driver_sql(sql)
        conn.exec_driver_sql("""INSERT INTO candidates VALUES (gen_random_uuid(),'{"email":"Alice@Example.Org"}'), (gen_random_uuid(),'{}')""")
        if duplicate:
            conn.exec_driver_sql("""INSERT INTO candidates VALUES (gen_random_uuid(),'{"email":"alice@example.org"}')""")
        with Operations.context(MigrationContext.configure(conn)):
            if duplicate:
                with pytest.raises(RuntimeError,match="多个候选人"):
                    migration.upgrade()
            else:
                migration.upgrade()
                assert conn.scalar(text("SELECT count(*) FROM candidates WHERE email_digest IS NOT NULL"))==1
    await (await db_session.connection()).run_sync(check)
