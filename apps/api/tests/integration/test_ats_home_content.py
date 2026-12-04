# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
from datetime import date, timedelta
from uuid import UUID

import pytest
from sqlalchemy import select

from hris.core.config import get_settings
from hris.modules.platform.models import DataDictionary, DataDictionaryItem
from hris.modules.workflow import ats_home_api
from hris.modules.workflow.ats_campus import CampusWindow
from hris.modules.workforce.models import AuditLog

ADMIN = "/api/v1/ats/home-content"
PORTAL = "/api/v1/ats/portal"
pytestmark = pytest.mark.asyncio


async def test_home_admin_projection_permissions_revision_audit(
        business_client, lifecycle_admin_token, restricted_token, db_session):
    client = business_client
    headers = {"Authorization": "Bearer " + lifecycle_admin_token}
    assert (await client.get(ADMIN)).status_code == 401
    assert (await client.get(ADMIN, headers={"Authorization": "Bearer " + restricted_token})).status_code == 403
    payload = {"kind": "faq", "scope": "all", "title": "可以再次投递吗？", "body": "示例答案"}
    created = await client.post(ADMIN, headers=headers, json=payload)
    assert created.status_code == 201, created.text
    path = f"{ADMIN}/{created.json()['id']}"
    page = (await client.get(ADMIN, headers=headers)).json()
    assert page["total"] >= 1 and "body" not in page["items"][0] and "desktop_image" not in page["items"][0]
    assert (await client.get(path, headers=headers)).json()["body"] == payload["body"]
    assert (await client.put(path, params={"revision": 1}, headers=headers,
                             json={**payload, "title": "合成新标题"})).json()["revision"] == 2
    assert (await client.post(path + "/publish?revision=1", headers=headers)).status_code == 409
    assert (await client.post(path + "/publish?revision=2", headers=headers)).json()["status"] == "published"
    assert (await client.put(path + "?revision=3", headers=headers, json=payload)).status_code == 409
    assert (await client.post(path + "/offline?revision=3", headers=headers)).json()["status"] == "draft"
    entries = (await db_session.scalars(select(AuditLog).where(AuditLog.object_id == UUID(created.json()["id"])))).all()
    assert {r.action for r in entries} == {"ats_home_create", "ats_home_edit", "ats_home_publish", "ats_home_offline"}
    assert all("body" not in r.after_payload for r in entries)
    assert (await client.post(ADMIN, content=b" " * 800_000, headers={**headers, "Content-Type": "application/json"})).status_code == 413


async def test_candidate_sees_only_live_channel_and_selected_live_batch(
        business_client, db_session, lifecycle_admin_token, monkeypatch):
    client = business_client
    settings = get_settings()
    phone, secret = "00000000001", "123456"
    monkeypatch.setattr(settings, "ats_demo_enabled", True)
    monkeypatch.setattr(settings, "app_env", "test")
    monkeypatch.setattr(settings, "ats_demo_accounts", {phone: secret})
    day = date(2027, 3, 8)
    monkeypatch.setattr(ats_home_api, "business_date", lambda: day)
    admin = {"Authorization": "Bearer " + lifecycle_admin_token}
    dictionary = await db_session.scalar(select(DataDictionary).where(DataDictionary.code == "CAMPUS_BATCH"))
    batch = DataDictionaryItem(dictionary_id=dictionary.id, code="SYNTH_HOME", name="测试批次")
    db_session.add(batch)
    await db_session.flush()
    db_session.add(CampusWindow(item_id=batch.id, season="spring", valid_from=day, valid_to=day))
    await db_session.flush()
    async def add(title, publish=True, **kwargs):
        response = await client.post(ADMIN, headers=admin, json={
            "kind": "notice", "title": title, "body": "合成正文", **kwargs})
        assert response.status_code == 201, response.text
        path = ADMIN + "/" + response.json()["id"]
        if publish:
            published = await client.post(path + "/publish?revision=1", headers=admin)
            assert published.status_code == 200, published.text
        return path
    await add("草稿", False)
    await add("明日全站", starts_on=(day + timedelta(days=1)).isoformat())
    await add("全站", sort_order=5)
    await add("社招", scope="social")
    await add("校招", scope="campus", pinned=True)
    scoped = await add("批次", scope="batch", campus_batch_code=batch.code, ends_on=day.isoformat())
    url = PORTAL + "/home-content"
    guest = await client.get(url, params={"channel": "campus"})
    assert guest.status_code == 200 and {i["title"] for i in guest.json()["items"]} == {"全站", "校招"}
    login = await client.post(PORTAL + "/login", json={"phone": phone, "code": secret})
    candidate = {"Authorization": "Bearer " + login.json()["token"]}
    async def feed(channel="campus", **kwargs):
        response = await client.get(url, headers=candidate, params={"channel": channel, **kwargs})
        assert response.status_code == 200, response.text
        return response.json()["items"]
    assert [r["title"] for r in await feed(campus_batch_code=batch.code)] == ["校招", "批次", "全站"]
    assert [r["title"] for r in await feed(campus_batch_code="NO_SUCH_BATCH")] == ["校招", "全站"]
    assert [r["title"] for r in await feed("social", campus_batch_code=batch.code)] == ["社招", "全站"]
    assert all("status" not in r and "revision" not in r for r in await feed())
    batch.is_active = False
    await db_session.flush()
    assert [r["title"] for r in await feed(campus_batch_code=batch.code)] == ["校招", "全站"]
    batch.is_active = True
    await db_session.flush()
    assert (await client.post(scoped + "/offline?revision=2", headers=admin)).status_code == 200
    assert [r["title"] for r in await feed(campus_batch_code=batch.code)] == ["校招", "全站"]
    monkeypatch.setattr(ats_home_api, "business_date", lambda: day + timedelta(days=1))
    assert {r["title"] for r in await feed(campus_batch_code=batch.code)} == {"明日全站", "校招", "全站"}
