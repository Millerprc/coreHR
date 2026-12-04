# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ATS 字典种子与招聘权限、类别边界、编辑、启停的隔离库验收。"""
import pytest


@pytest.mark.asyncio
async def test_ats_dictionary_contract(business_client, lifecycle_admin_token):
    path = "/api/v1/ats/dictionaries/"
    headers = {"Authorization": f"Bearer {lifecycle_admin_token}"}
    for code, expected in (("RECRUITMENT_TYPE", 4), ("RECRUITMENT_STAGE", 5), ("RECRUITMENT_SOURCE", 4)):
        page = await business_client.get(path + code + "/items", headers=headers)
        assert page.status_code == 200
        assert len(page.json()["items"]) >= expected
    source = path + "RECRUITMENT_SOURCE/items"
    assert (await business_client.get(source)).status_code == 401
    assert (await business_client.get(path + "EMPLOYEE_TYPE/items", headers=headers)).status_code == 422
    added = await business_client.post(source, headers=headers, json={"code":"SYNTH_FAIR","name":"合成招聘会"})
    assert added.status_code == 201, added.text
    item_id = added.json()["id"]
    assert (await business_client.patch(path + f"RECRUITMENT_TYPE/items/{item_id}", headers=headers,
                                        json={"is_active":False})).status_code == 404
    updated = await business_client.patch(source + "/" + item_id, headers=headers,
                                          json={"name":"测试会场","code":"SYNTH_NEW","is_active":False})
    assert updated.status_code == 200 and not updated.json()["is_active"]
    enabled = await business_client.patch(source + "/" + item_id, headers=headers, json={"is_active":True})
    assert enabled.json()["is_active"]
