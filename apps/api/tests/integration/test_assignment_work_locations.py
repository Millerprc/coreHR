# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
from datetime import timedelta
from uuid import uuid4

import pytest

from hris.core.business_calendar import business_date
from hris.modules.workforce.assignment_work_locations import people_location_referenced
from hris.modules.workforce.models import OrganizationPersonRelation
from .test_lifecycle_scenarios import add_employment, seed


@pytest.mark.asyncio
async def test_separate_locations_and_timepoint(business_client,db_session,admin_token,restricted_token):
    today=business_date()
    tomorrow=today+timedelta(days=1)
    _,person,values=await seed(db_session,admin_token)
    _,primary=await add_employment(db_session,person,values,today-timedelta(days=5))
    concurrent=OrganizationPersonRelation(person_id=person.id, organization_id=primary.organization_id,
        relation_type="concurrent",effective_from=today,effective_to=tomorrow)
    db_session.add(concurrent)
    await db_session.flush()
    headers={"Authorization":"Bearer "+admin_token}
    path=f"/api/v1/workforce/persons/{person.id}/assignment-work-locations"
    async def get(day):
        response=await business_client.get(path,params={"effective_at":day.isoformat()},headers=headers)
        assert response.status_code==200,response.text
        return {i["relation_type"]:i["work_location_name"] for i in response.json()["items"]}
    async def save(relation,day,city,**kw):
        return await business_client.put(path,headers=headers,json={
            "relation_id":str(relation.id),"relation_type":relation.relation_type,
            "effective_from":day.isoformat(),"work_location_code":city,**kw})
    assert await get(today)=={"primary":None,"concurrent":None}
    assert (await save(primary,today,"BEIJING")).status_code==204
    assert (await save(concurrent,today,"SHENZHEN")).status_code==204
    assert (await save(primary,tomorrow,"SHANGHAI")).status_code==204
    assert await get(today)=={"primary":"北京","concurrent":"深圳"}
    assert await get(tomorrow)=={"primary":"上海"}
    assert (await save(primary,today-timedelta(days=1),None)).status_code==422
    assert (await save(primary,today,"HYPOTHETICAL")).status_code==422
    assert (await save(primary,today,"BEIJING",relation_id=str(uuid4()))).status_code==404
    assert (await business_client.get(path,headers={"Authorization":"Bearer "+restricted_token})).status_code==403
    for day,name in [(today,"北京"),(tomorrow,"上海")]:
        result=await business_client.get("/api/v1/workforce/people/roster-history",headers=headers,
            params={"as_of":day.isoformat(),"person_id":str(person.id)})
        assert result.json()["items"][0]["work_location_name"]==name
    assert await people_location_referenced(db_session,"BEIJING")
    assert await people_location_referenced(db_session,"SHANGHAI")
    assert (await save(primary,tomorrow,None)).status_code==204
    assert not await people_location_referenced(db_session,"SHANGHAI")
