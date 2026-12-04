# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import json
import os
from base64 import urlsafe_b64encode
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from hris.business_main import create_business_app
from hris.core.config import get_settings
from hris.core.database import get_db
from hris.modules.platform.models import (
    Permission,
    Role,
    RolePermission,
    UserAccount,
    UserRole,
    UserSession,
)
from hris.modules.platform.security import hash_password, token_digest


@pytest.fixture
def test_database_url() -> str:
    value = os.getenv("TEST_DATABASE_URL")
    if not value:
        pytest.skip("TEST_DATABASE_URL is not configured")

    database_name = make_url(value).database or ""
    if "test" not in database_name.casefold():
        raise RuntimeError("TEST_DATABASE_URL must point to a dedicated test database")
    return value


@pytest.fixture
def synthetic_personnel_keys(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Inject a purely synthetic personnel sensitive-field key set.

    Sensitive fields (mobile numbers, IDs, …) are digested and encrypted with a key.
    Without a key, `protector_from_settings` raises `SensitiveDataError` and the
    whole test errors out — including on CI, which intentionally provides no real key.

    The key below is derived from a fixed byte sequence and is used only by tests;
    it is unrelated to any real data and must never be reused outside the test suite.
    """
    encryption_key = urlsafe_b64encode(bytes(range(32))).decode()
    search_key = urlsafe_b64encode(bytes(reversed(range(32)))).decode()
    monkeypatch.setenv(
        "COREHR_PERSONNEL_ENCRYPTION_KEYS",
        json.dumps({"synthetic-v1": encryption_key}),
    )
    monkeypatch.setenv("COREHR_PERSONNEL_ACTIVE_KEY_VERSION", "synthetic-v1")
    monkeypatch.setenv("COREHR_PERSONNEL_SEARCH_KEY", search_key)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest_asyncio.fixture
async def campus_batch_code(db_session):
    """Relative synthetic window; portal tests must also pass after the seeded demo ends."""
    from hris.modules.platform.models import DataDictionary, DataDictionaryItem
    from hris.modules.workflow.ats_campus import CampusWindow, business_day
    dictionary = await db_session.scalar(select(DataDictionary).where(DataDictionary.code == "CAMPUS_BATCH"))
    item = DataDictionaryItem(dictionary_id=dictionary.id, code="SYNTH_BATCH", name="合成校招", is_active=True)
    db_session.add(item)
    await db_session.flush()
    day = business_day()
    db_session.add(CampusWindow(item_id=item.id, season="autumn",
                                valid_from=day-timedelta(days=60), valid_to=day+timedelta(days=60)))
    await db_session.flush()
    return item.code


@pytest_asyncio.fixture
async def test_engine(test_database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(test_database_url, pool_pre_ping=True)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest_asyncio.fixture
async def db_session(test_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    async with test_engine.connect() as connection:
        transaction = await connection.begin()
        session = AsyncSession(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield session
        finally:
            await session.close()
            if transaction.is_active:
                await transaction.rollback()


@pytest_asyncio.fixture
async def business_client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    app = create_business_app()

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


async def _seed_access_token(
    db_session: AsyncSession,
    *,
    username: str,
    role_code: str,
    permission_code: str,
    raw_token: str,
) -> str:
    now = datetime.now(UTC)
    permission = await db_session.scalar(
        select(Permission).where(Permission.code == permission_code)
    )
    if permission is None:
        permission = Permission(
            code=permission_code,
            name=f"Synthetic {permission_code}",
            module_code="TEST",
        )
        db_session.add(permission)
    role = await db_session.scalar(select(Role).where(Role.code == role_code))
    if role is None:
        role = Role(
            code=role_code,
            name=f"Synthetic {role_code}",
            is_system=False,
            is_active=True,
        )
    user = UserAccount(
        username=username,
        display_name=f"Synthetic {username}",
        password_hash=hash_password("synthetic-test-password"),
        status="active",
        failed_attempts=0,
    )
    db_session.add_all([role, user])
    await db_session.flush()
    role_permission = await db_session.scalar(
        select(RolePermission).where(
            RolePermission.role_id == role.id,
            RolePermission.permission_id == permission.id,
        )
    )
    records = [
        UserRole(user_id=user.id, role_id=role.id),
        UserSession(
            user_id=user.id,
            token_hash=token_digest(raw_token),
            expires_at=now + timedelta(hours=1),
            last_seen_at=now,
        ),
    ]
    if role_permission is None:
        records.append(RolePermission(role_id=role.id, permission_id=permission.id))
    db_session.add_all(records)
    await db_session.flush()
    return raw_token


@pytest_asyncio.fixture
async def admin_token(db_session: AsyncSession) -> str:
    return await _seed_access_token(
        db_session,
        username="synthetic-admin",
        role_code="SYSTEM_ADMIN",
        permission_code="*",
        raw_token="synthetic-admin-token",
    )


@pytest_asyncio.fixture
async def restricted_token(db_session: AsyncSession) -> str:
    return await _seed_access_token(
        db_session,
        username="synthetic-viewer",
        role_code="SYNTHETIC_VIEWER",
        permission_code="ORGANIZATION_VIEW",
        raw_token="synthetic-viewer-token",
    )


@pytest_asyncio.fixture
async def ssc_token(db_session: AsyncSession) -> str:
    return await _seed_access_token(
        db_session,
        username="synthetic-ssc",
        role_code="SSC_ADMIN",
        permission_code="ONBOARDING_INITIATE",
        raw_token="synthetic-ssc-token",
    )


@pytest_asyncio.fixture
async def lifecycle_admin_token(db_session: AsyncSession) -> str:
    return await _seed_access_token(
        db_session,
        username="synthetic-lifecycle-admin",
        role_code="SYNTHETIC_LIFECYCLE_ADMIN",
        permission_code="LIFECYCLE_ADMIN",
        raw_token="synthetic-lifecycle-admin-token",
    )
