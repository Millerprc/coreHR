# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.database import get_db
from hris.modules.platform.dependencies import PasswordSetupSession
from hris.modules.platform.models import UserAccount
from hris.modules.platform.schemas import (
    BootstrapAdminRequest,
    InitialPasswordChange,
    LoginRequest,
    LoginResponse,
    LogoutResponse,
    UserResponse,
)
from hris.modules.platform.service import AuthService


router = APIRouter(prefix="/api/v1/auth", tags=["platform-auth"])
DbSession = Annotated[AsyncSession, Depends(get_db)]


@router.post("/bootstrap", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def bootstrap_admin(payload: BootstrapAdminRequest, db: DbSession) -> UserResponse:
    return await AuthService(db).bootstrap_admin(payload)


@router.post("/login", response_model=LoginResponse)
async def login(payload: LoginRequest, db: DbSession) -> LoginResponse:
    return await AuthService(db).login(payload)


@router.get("/me", response_model=UserResponse)
async def me(current: PasswordSetupSession, db: DbSession) -> UserResponse:
    user, _ = current
    return await AuthService(db).user_profile(user)


@router.post("/logout", response_model=LogoutResponse)
async def logout(current: PasswordSetupSession) -> LogoutResponse:
    _, session = current
    from datetime import UTC, datetime

    session.revoked_at = datetime.now(UTC)
    return LogoutResponse()


@router.post("/change-initial-password", status_code=204)
async def change_initial_password(payload: InitialPasswordChange, current: PasswordSetupSession, db: DbSession) -> None:
    await AuthService(db).change_initial_password(current[0].id, payload.new_password)
