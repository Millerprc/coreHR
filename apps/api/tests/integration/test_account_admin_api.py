# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from uuid import UUID

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hris.modules.platform.models import UserAccount
from hris.modules.workforce.models import AuditLog, Person


pytestmark = pytest.mark.asyncio


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_initial_password_blocks_business_and_revokes_all_sessions(business_client, admin_token, db_session):
    from hris.modules.platform.security import hash_password

    account = UserAccount(username="synthetic.initial", display_name="合成账号",
                          password_hash=hash_password("123456"), must_change_password=True)
    db_session.add(account)
    await db_session.flush()
    login = {"username": account.username, "password": "123456"}
    first, second = [(await business_client.post("/api/v1/auth/login", json=login)).json() for _ in range(2)]
    token = _auth(first["access_token"])
    assert first["user"]["must_change_password"]
    assert (await business_client.get("/api/v1/auth/me", headers=token)).json()["must_change_password"]
    mine = "/api/v1/lifecycle/resume-screenings/mine"
    assert (await business_client.get(mine, headers=token)).json()["code"] == "PASSWORD_CHANGE_REQUIRED"
    endpoint = "/api/v1/auth/change-initial-password"
    assert (await business_client.post(endpoint, headers=token, json={"new_password": "123456"})).status_code == 422
    replacement = {"new_password": "new-synthetic-password"}
    assert (await business_client.post(endpoint, headers=token, json=replacement)).status_code == 204
    for auth in [token, _auth(second["access_token"])]:
        assert (await business_client.get("/api/v1/auth/me", headers=auth)).status_code == 401
    assert (await business_client.post("/api/v1/auth/login", json=login)).status_code == 401
    fresh = (await business_client.post("/api/v1/auth/login", json={**login,"password":replacement["new_password"]})).json()
    assert not fresh["user"]["must_change_password"]
    assert (await business_client.get(mine, headers=_auth(fresh["access_token"]))).status_code == 200


async def test_two_sessions_can_only_complete_initial_password_change_once(test_engine):
    import asyncio
    from datetime import UTC, datetime, timedelta
    from uuid import uuid4

    from sqlalchemy import delete
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from hris.core.errors import ApiError
    from hris.modules.platform.models import UserSession
    from hris.modules.platform.service import AuthService

    make_session = async_sessionmaker(test_engine, expire_on_commit=False)
    user_id, sids = uuid4(), [uuid4(), uuid4()]
    now = datetime.now(UTC)
    async with make_session.begin() as db:
        db.add(UserAccount(id=user_id, username=f"init-{user_id}", display_name="并发测试",
                           password_hash="unused", must_change_password=True))
        await db.flush()
        db.add_all(UserSession(id=sid, user_id=user_id, token_hash=sid.hex, last_seen_at=now,
                               expires_at=now+timedelta(minutes=1)) for sid in sids)
    barrier = asyncio.Barrier(2)

    async def change(sid):
        try:
            async with make_session.begin() as db:
                row = await db.get(UserSession, sid)
                row.last_seen_at = datetime.now(UTC)
                await barrier.wait()
                await AuthService(db).change_initial_password(user_id, "synthetic-secure-password")
            return "changed"
        except ApiError as exc:
            return exc.code

    try:
        results = await asyncio.wait_for(asyncio.gather(*(change(sid) for sid in sids)), timeout=15)
        assert sorted(results) == ["PASSWORD_ALREADY_CHANGED", "changed"]
    finally:
        async with make_session.begin() as db:
            await db.execute(delete(UserSession).where(UserSession.user_id == user_id))
            await db.execute(delete(UserAccount).where(UserAccount.id == user_id))


async def test_only_admin_can_bind_review_account_to_exact_roster_number(
    business_client, admin_token, restricted_token, db_session,
):
    person = Person(employee_number="910853", legal_name="测试评估员", display_name="测试评估员")
    db_session.add(person)
    await db_session.flush()
    body = dict(username="review.synthetic", display_name="不是花名册姓名",
                password="synthetic-password-123", role_codes=["SSC_ADMIN"],
                employee_number=person.employee_number, reason="绑定测试")
    url = "/api/v1/platform/users"
    assert (await business_client.post(url, headers=_auth(restricted_token), json=body)).status_code == 403
    result = await business_client.post(url, headers=_auth(admin_token), json=body)
    assert result.status_code == 201, result.text
    account = result.json()
    assert (account["person_id"], account["employee_number"]) == (str(person.id), "910853")
    assert account["display_name"] == person.display_name
    duplicate = await business_client.post(url, headers=_auth(admin_token), json={**body, "username": "other.review"})
    assert duplicate.json()["code"] == "ACCOUNT_PERSON_IN_USE"
    edit = f"{url}/{account['id']}"
    invalid = await business_client.patch(edit, headers=_auth(admin_token), json={"employee_number": "910854", "reason": "校验"})
    assert invalid.status_code == 422
    preserved = await business_client.patch(edit, headers=_auth(admin_token), json={"display_name": "改名", "reason": "校验"})
    assert preserved.status_code == 422
    assert preserved.json()["code"] == "ACCOUNT_NAME_FROM_PERSON"
    session = (await business_client.post("/api/v1/auth/login", json={
        "username": body["username"], "password": body["password"]
    })).json()["access_token"]
    removed = await business_client.patch(edit, headers=_auth(admin_token), json={"employee_number": None, "reason": "取消绑定"})
    assert removed.json()["person_id"] is None
    assert (await business_client.get("/api/v1/auth/me", headers=_auth(session))).status_code == 401


async def test_bound_account_name_follows_roster_without_changing_access(business_client, admin_token, db_session):
    person = Person(employee_number="910857", legal_name="合成法定名", display_name="合成显示名")
    db_session.add(person)
    await db_session.flush()
    accounts = "/api/v1/platform/users"
    auth = _auth(admin_token)
    credentials = {"username": "name.sync.test", "password": "synthetic-password-for-test"}
    request = {**credentials, "role_codes": ["SSC_ADMIN"], "reason": "合成绑定测试"}
    missing_name = await business_client.post(accounts, headers=auth, json=request)
    assert missing_name.status_code == 422
    created = await business_client.post(accounts, headers=auth, json={**request, "employee_number": person.employee_number})
    assert created.status_code == 201, created.text
    assert created.json()["display_name"] == person.display_name
    account_id = created.json()["id"]
    account = await db_session.get(UserAccount, UUID(account_id))
    # 模拟老账号：本地存有复制来的旧名，但公开结果始终以绑定档案为准。
    account.display_name = "历史账号显示名"
    await db_session.flush()
    login = await business_client.post("/api/v1/auth/login", json=credentials)
    assert login.status_code == 200
    profile = login.json()["user"]
    assert profile["display_name"] == person.display_name
    employee_auth = _auth(login.json()["access_token"])
    new_name = "合成新显示名"
    renamed = await business_client.patch(f"/api/v1/workforce/persons/{person.id}", headers=auth,
                                          json={"display_name": new_name, "change_reason": "更正显示姓名"})
    assert renamed.status_code == 200, renamed.text
    current = await business_client.get("/api/v1/auth/me", headers=employee_auth)
    assert current.status_code == 200
    assert current.json() == {**profile, "display_name": new_name}
    listed = await business_client.get(accounts, headers=auth, params={"limit": 200})
    row = next(u for u in listed.json()["items"] if u["id"] == account_id)
    assert row["display_name"] == new_name and row["roles"] == profile["roles"]
    detached = await business_client.patch(f"{accounts}/{account_id}", headers=auth,
        json={"employee_number": None, "display_name": "独立账号", "reason": "解绑"})
    assert detached.status_code == 200, detached.text
    assert detached.json()["person_id"] is None and detached.json()["display_name"] == "独立账号"
    fresh = await business_client.post("/api/v1/auth/login", json=credentials)
    assert fresh.json()["user"]["display_name"] == "独立账号"


async def test_system_admin_creates_ssc_account_and_manages_access(
    business_client: AsyncClient,
    admin_token: str,
    restricted_token: str,
    db_session: AsyncSession,
) -> None:
    denied = await business_client.get(
        "/api/v1/platform/users",
        headers=_auth(restricted_token),
    )
    assert denied.status_code == 403, denied.text
    assert denied.json()["code"] == "PERMISSION_DENIED"

    roles = await business_client.get(
        "/api/v1/platform/roles",
        headers=_auth(admin_token),
    )
    assert roles.status_code == 200, roles.text
    assert "SSC_ADMIN" in {item["code"] for item in roles.json()["items"]}

    created = await business_client.post(
        "/api/v1/platform/users",
        headers=_auth(admin_token),
        json={
            "username": "SSC.SYNTHETIC",
            "display_name": "  合成SSC管理员  ",
            "password": "synthetic-password-123",
            "role_codes": ["ssc_admin", "SSC_ADMIN"],
            "reason": "  创建合成SSC测试账号  ",
        },
    )
    assert created.status_code == 201, created.text
    user = created.json()
    assert user["username"] == "ssc.synthetic"
    assert user["display_name"] == "合成SSC管理员"
    assert user["roles"] == ["SSC_ADMIN"]
    assert user["status"] == "active"
    assert "password" not in user

    duplicate = await business_client.post(
        "/api/v1/platform/users",
        headers=_auth(admin_token),
        json={
            "username": "ssc.synthetic",
            "display_name": "重复账号",
            "password": "synthetic-password-456",
            "role_codes": ["SSC_ADMIN"],
            "reason": "重复账号验证",
        },
    )
    assert duplicate.status_code == 409, duplicate.text
    assert duplicate.json()["code"] == "USER_USERNAME_EXISTS"

    initial_login = await business_client.post(
        "/api/v1/auth/login",
        json={"username": "ssc.synthetic", "password": "synthetic-password-123"},
    )
    assert initial_login.status_code == 200, initial_login.text
    initial_token = initial_login.json()["access_token"]

    updated = await business_client.patch(
        f"/api/v1/platform/users/{user['id']}",
        headers=_auth(admin_token),
        json={
            "status": "inactive",
            "role_codes": ["SSC_ADMIN"],
            "reason": "暂停合成SSC账号",
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "inactive"

    login = await business_client.post(
        "/api/v1/auth/login",
        json={"username": "ssc.synthetic", "password": "synthetic-password-123"},
    )
    assert login.status_code == 401, login.text

    reactivated = await business_client.patch(
        f"/api/v1/platform/users/{user['id']}",
        headers=_auth(admin_token),
        json={"status": "active", "reason": "恢复合成SSC账号"},
    )
    assert reactivated.status_code == 200, reactivated.text
    old_session = await business_client.get(
        "/api/v1/auth/me",
        headers=_auth(initial_token),
    )
    assert old_session.status_code == 401, old_session.text

    account = await db_session.get(UserAccount, UUID(user["id"]))
    audit_rows = list(
        (
            await db_session.scalars(
                select(AuditLog)
                .where(
                    AuditLog.object_type == "user_account",
                    AuditLog.object_id == UUID(user["id"]),
                )
                .order_by(AuditLog.occurred_at)
            )
        ).all()
    )
    assert account is not None
    assert account.status == "active"
    assert [item.action for item in audit_rows] == [
        "account.create",
        "account.update",
        "account.update",
    ]
    assert audit_rows[0].reason == "创建合成SSC测试账号"
    assert audit_rows[1].before_payload["status"] == "active"
    assert audit_rows[1].after_payload["status"] == "inactive"
    assert audit_rows[2].before_payload["status"] == "inactive"
    assert audit_rows[2].after_payload["status"] == "active"
    assert "password" not in audit_rows[0].after_payload


async def test_account_admin_preserves_current_and_last_system_admin(
    business_client: AsyncClient,
    admin_token: str,
) -> None:
    users = await business_client.get(
        "/api/v1/platform/users?limit=200&offset=0",
        headers=_auth(admin_token),
    )
    assert users.status_code == 200, users.text
    admin = next(item for item in users.json()["items"] if item["username"] == "synthetic-admin")

    self_deactivation = await business_client.patch(
        f"/api/v1/platform/users/{admin['id']}",
        headers=_auth(admin_token),
        json={"status": "inactive", "reason": "不允许停用自己"},
    )
    assert self_deactivation.status_code == 409, self_deactivation.text
    assert self_deactivation.json()["code"] == "CANNOT_DEACTIVATE_CURRENT_USER"

    remove_last_admin_role = await business_client.patch(
        f"/api/v1/platform/users/{admin['id']}",
        headers=_auth(admin_token),
        json={"role_codes": ["SSC_ADMIN"], "reason": "不允许移除最后主管理员"},
    )
    assert remove_last_admin_role.status_code == 409, remove_last_admin_role.text
    assert remove_last_admin_role.json()["code"] == "LAST_SYSTEM_ADMIN_REQUIRED"
