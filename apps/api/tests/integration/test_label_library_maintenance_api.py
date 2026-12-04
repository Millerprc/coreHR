# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-DICT-MOVE-20261201: shared records and strict facade boundaries."""
import pytest_asyncio
from sqlalchemy import func, select, update

from hris.modules.platform.models import DataDictionary, DataDictionaryItem
from .conftest import _seed_access_token

BASE = "/api/v1/workforce/label-library-maintenance"


@pytest_asyncio.fixture(autouse=True)
async def uninitialized_library(db_session):
    # Migration seeds this dictionary. Move its code only inside the rollback-only
    # test transaction to exercise the genuinely absent initialization path.
    await db_session.execute(update(DataDictionary).where(DataDictionary.code == "PERSON_LABEL_LIBRARY")
        .values(code="TEST_PREEXISTING_LABEL_LIBRARY"))


async def _personnel_headers(db_session):
    token = await _seed_access_token(db_session, username="label-maintainer", role_code="LABEL_MAINTAINER",
        permission_code="WORKFORCE_ADMIN", raw_token="synthetic-label-maintainer")
    return {"Authorization": f"Bearer {token}"}


async def test_scoped_permissions_and_read_without_initialization(business_client, db_session, restricted_token):
    assert (await business_client.get(f"{BASE}/dictionaries")).status_code == 401
    assert (await business_client.get(f"{BASE}/dictionaries", headers={"Authorization": f"Bearer {restricted_token}"})).status_code == 403
    headers = await _personnel_headers(db_session)
    response = await business_client.get(f"{BASE}/dictionaries", headers=headers)
    assert response.status_code == 200 and response.json()["items"] == []
    assert await db_session.scalar(select(DataDictionary.id).where(DataDictionary.code == "PERSON_LABEL_LIBRARY")) is None
    assert (await business_client.get("/api/v1/configuration/dictionaries", headers=headers)).status_code == 403


async def test_shared_tree_create_edit_and_deactivate(business_client, db_session, admin_token):
    headers = await _personnel_headers(db_session)
    created = await business_client.post(f"{BASE}/dictionaries", headers=headers,
        json={"code": "PERSON_LABEL_LIBRARY", "name": "员工标签库"})
    assert created.status_code == 201, created.text
    dictionary_id = created.json()["id"]
    path = f"{BASE}/dictionaries/{dictionary_id}/items"
    parent = await business_client.post(path, headers=headers, json={"code": "ROOT", "name": "根标签"})
    assert parent.status_code == 201, parent.text
    child = await business_client.post(path, headers=headers,
        json={"code": "CHILD", "name": "子标签", "parent_item_id": parent.json()["id"]})
    assert child.status_code == 201, child.text
    item_id = child.json()["id"]
    updated = await business_client.patch(f"{BASE}/dictionary-items/{item_id}", headers=headers,
        json={"name": "修改标签", "english_name": "Changed"})
    assert updated.status_code == 200 and updated.json()["name"] == "修改标签"
    assert (await business_client.patch(f"{BASE}/dictionary-items/{item_id}", headers=headers,
        json={"sort_order": 7})).status_code == 409
    shared = await business_client.get(f"/api/v1/configuration/dictionaries/{dictionary_id}/items",
        headers={"Authorization": f"Bearer {admin_token}"})
    assert item_id in [item["id"] for item in shared.json()["items"]]
    listing = await business_client.get(path, headers=headers)
    assert listing.json()["total"] == 2
    assert (await business_client.post(f"{BASE}/dictionary-items/{parent.json()['id']}/deactivate",
        headers=headers, json={"reason": "测试"})).status_code == 409
    disabled = await business_client.post(f"{BASE}/dictionary-items/{item_id}/deactivate", headers=headers, json={"reason": "测试"})
    assert disabled.status_code == 200 and disabled.json()["is_active"] is False
    assert await db_session.scalar(select(func.count()).select_from(DataDictionary).where(DataDictionary.code == "PERSON_LABEL_LIBRARY")) == 1
    assert (await business_client.patch(f"{BASE}/dictionaries/{dictionary_id}", headers=headers,
        json={"code": "ESCAPE"})).status_code == 404


async def test_other_dictionary_and_items_and_parents_are_rejected(business_client, db_session):
    headers = await _personnel_headers(db_session)
    other = DataDictionary(code="OTHER_LABEL", name="其他")
    library = DataDictionary(code="PERSON_LABEL_LIBRARY", name="员工标签库")
    db_session.add_all([other, library]); await db_session.flush()
    alien = DataDictionaryItem(dictionary_id=other.id, code="ALIEN", name="其他标签")
    own = DataDictionaryItem(dictionary_id=library.id, code="OWN", name="标签")
    db_session.add_all([alien, own]); await db_session.flush()
    assert (await business_client.get(f"{BASE}/dictionaries/{other.id}/items", headers=headers)).status_code == 404
    assert (await business_client.post(f"{BASE}/dictionaries/{other.id}/items", headers=headers,
        json={"code": "NEW", "name": "越界"})).status_code == 404
    assert (await business_client.patch(f"{BASE}/dictionary-items/{alien.id}", headers=headers,
        json={"name": "越界"})).status_code == 404
    assert (await business_client.post(f"{BASE}/dictionary-items/{alien.id}/deactivate", headers=headers,
        json={"reason": "越界"})).status_code == 404
    assert (await business_client.post(f"{BASE}/dictionaries", headers=headers,
        json={"code": "ESCAPE", "name": "越界"})).status_code == 422
    for method, path, payload in [
        ("post", f"{BASE}/dictionaries/{library.id}/items", {"code": "NEW", "name": "越界", "parent_item_id": str(alien.id)}),
        ("patch", f"{BASE}/dictionary-items/{own.id}", {"parent_item_id": str(alien.id)}),
    ]:
        response = await getattr(business_client, method)(path, headers=headers, json=payload)
        assert response.status_code == 422, response.text
    listing = (await business_client.get(f"{BASE}/dictionaries", headers=headers)).json()
    assert listing["total"] == 1 and listing["items"][0]["id"] == str(library.id)
