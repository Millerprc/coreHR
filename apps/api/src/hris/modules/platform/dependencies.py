# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import UTC, datetime
from typing import Annotated, Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.database import get_db
from hris.core.errors import ApiError
from hris.modules.platform.models import (
    Permission,
    Role,
    RolePermission,
    UserAccount,
    UserRole,
    UserSession,
)
from hris.modules.platform.security import token_digest


bearer_scheme = HTTPBearer(auto_error=False)
DbSession = Annotated[AsyncSession, Depends(get_db)]
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


async def get_current_session(
    credentials: BearerCredentials,
    db: DbSession,
) -> tuple[UserAccount, UserSession]:
    if credentials is None or credentials.scheme.casefold() != "bearer":
        raise ApiError(status_code=401, code="AUTHENTICATION_REQUIRED", message="需要登录")
    now = datetime.now(UTC)
    row = (
        await db.execute(
            select(UserAccount, UserSession)
            .join(UserSession, UserSession.user_id == UserAccount.id)
            .where(
                UserSession.token_hash == token_digest(credentials.credentials),
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
                UserAccount.status == "active",
            )
        )
    ).one_or_none()
    if row is None:
        raise ApiError(status_code=401, code="SESSION_INVALID", message="登录状态无效或已过期")
    user, session = row
    if user.demo_phone_digest:
        from hris.modules.platform.roster_demo import demo_account_eligible

        if not await demo_account_eligible(db, user):
            raise ApiError(status_code=401, code="SESSION_INVALID", message="员工演示登录不可用")
    session.last_seen_at = now
    return user, session


# 初始口令只能访问账号资料、改密和退出；业务路由默认继续使用受保护的 CurrentSession。
PasswordSetupSession = Annotated[tuple[UserAccount, UserSession], Depends(get_current_session)]


async def require_ready_session(current: PasswordSetupSession) -> tuple[UserAccount, UserSession]:
    if current[0].must_change_password:
        raise ApiError(status_code=403, code="PASSWORD_CHANGE_REQUIRED", message="请先修改初始密码")
    return current


CurrentSession = Annotated[tuple[UserAccount, UserSession], Depends(require_ready_session)]


async def granted_permission_codes(
    user: UserAccount,
    db: AsyncSession,
) -> set[str]:
    return set(
        (
            await db.scalars(
                select(Permission.code)
                .join(RolePermission, RolePermission.permission_id == Permission.id)
                .join(Role, Role.id == RolePermission.role_id)
                .join(UserRole, UserRole.role_id == Role.id)
                .where(UserRole.user_id == user.id, Role.is_active.is_(True))
            )
        ).all()
    )


async def ensure_permissions(
    user: UserAccount,
    db: AsyncSession,
    *required_codes: str,
) -> None:
    granted_codes = await granted_permission_codes(user, db)
    if "*" not in granted_codes and not set(required_codes).issubset(granted_codes):
        raise ApiError(status_code=403, code="PERMISSION_DENIED", message="没有执行此操作的权限")


def require_permissions(*required_codes: str) -> Callable[..., UserAccount]:
    if not required_codes:
        raise ValueError("at least one permission code is required")

    async def dependency(current: CurrentSession, db: DbSession) -> UserAccount:
        user, _ = current
        granted_codes = await granted_permission_codes(user, db)
        if "*" not in granted_codes and not set(required_codes).issubset(granted_codes):
            raise ApiError(status_code=403, code="PERMISSION_DENIED", message="没有执行此操作的权限")
        return user

    return dependency


def require_permission(permission_code: str) -> Callable[..., UserAccount]:
    return require_permissions(permission_code)


def require_any_permission(*permission_codes: str) -> Callable[..., UserAccount]:
    """按「任一权限码命中即放行」判定，用于读端点放宽。

    Requirement: P-13 / P-14 — 读端点放宽必须用并集语义（只放宽、不收窄）：
    持有原写权限码的角色不会因为读权限放宽而失去读取能力，
    只读角色则获得原本被写权限挡住的读取能力。

    取舍说明：权限码覆盖守卫（apps/api/tests/integration/test_permission_code_coverage.py）
    只识别 require_permission / require_permissions / ensure_permissions 三个函数名，
    本函数的实参不在守卫扫描范围内，因此这里只允许传入已经落库的权限码。
    """
    if not permission_codes:
        raise ValueError("at least one permission code is required")

    async def dependency(current: CurrentSession, db: DbSession) -> UserAccount:
        user, _ = current
        granted_codes = await granted_permission_codes(user, db)
        if "*" not in granted_codes and not granted_codes.intersection(permission_codes):
            raise ApiError(status_code=403, code="PERMISSION_DENIED", message="没有执行此操作的权限")
        return user

    return dependency
