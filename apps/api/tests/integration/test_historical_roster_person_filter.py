# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-LIST-20261201: exact-person time-point lookup preserves roster semantics."""
from datetime import date
from uuid import uuid4

from .conftest import _seed_access_token
from .test_historical_roster_api import _person, _employment, _auth


async def test_exact_person_filter_matches_roster_row_and_avoids_homonyms(business_client, db_session, admin_token, restricted_token):
    people = [await _person(db_session, employee_number=f"88200{i}", display_name="同名合成人员") for i in range(3)]
    for person in people:
        await _employment(db_session, person=person, start_date=date(2026, 1, 1))
    path = "/api/v1/workforce/people/roster-history?as_of=2026-05-01"
    page = await business_client.get(path+"&limit=2", headers=_auth(admin_token))
    assert page.status_code == 200 and page.json()["total"] == 3
    target = people[-1]
    filtered_path = path+f"&person_id={target.id}&limit=1"
    exact = await business_client.get(filtered_path, headers=_auth(admin_token))
    assert exact.status_code == 200, exact.text
    assert exact.json()["total"] == 1
    assert exact.json()["items"][0]["person_id"] == str(target.id)
    full_page = await business_client.get(path+"&limit=3", headers=_auth(admin_token))
    assert exact.json()["items"][0] == full_page.json()["items"][2]
    assert exact.json()["field_history_note"] == full_page.json()["field_history_note"]
    missing = await business_client.get(path+f"&person_id={uuid4()}", headers=_auth(admin_token))
    assert missing.status_code == 200 and missing.json()["items"] == [] and missing.json()["total"] == 0
    assert (await business_client.get(filtered_path)).status_code == 401
    assert (await business_client.get(filtered_path, headers=_auth(restricted_token))).status_code == 403
    token = await _seed_access_token(db_session, username="roster-only-viewer", role_code="ROSTER_ONLY_VIEWER",
        permission_code="PERSON_VIEW", raw_token="synthetic-roster-view-only")
    assert (await business_client.get(filtered_path, headers=_auth(token))).status_code == 200
    assert (await business_client.get(path+"&person_id=invalid", headers=_auth(admin_token))).status_code == 422
