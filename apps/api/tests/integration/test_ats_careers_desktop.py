# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
from io import BytesIO
from zipfile import ZipFile

import pytest

from hris.core.config import get_settings
from .test_personnel_record_api import _configure_synthetic_keys

BASE="/api/v1/ats/portal"


@pytest.mark.asyncio
async def test_public_browse_private_actions_and_account_lifecycle(business_client,monkeypatch):
    client=business_client
    _configure_synthetic_keys(monkeypatch)
    cfg=get_settings()
    accounts={"00011110001":"111111","00011110002":"222222","00011110003":"333333"}
    for key,value in {"app_env":"test","ats_demo_enabled":True,"ats_demo_accounts":accounts,
                      "ats_demo_emails":{"demo@example.invalid":"444444"}}.items():
        monkeypatch.setattr(cfg,key,value)
    for path in ["/jobs","/jobs?search_mode=natural&q=北京","/campus-batches","/home-content?channel=social","/discovery"]:
        res=await client.get(BASE+path)
        assert res.status_code==200,res.text
    for path in ["/account","/resume-files","/profile","/messages","/applications"]:
        assert (await client.get(BASE+path)).status_code==401
    async def otp(phone):
        res=await client.post(BASE+"/login",json={"phone":phone,"code":accounts[phone]})
        return {"Authorization":"Bearer "+res.json()["token"]}
    a,b=await otp("00011110001"),await otp("00011110002")
    root=BASE+"/resume-files"
    async def upload(name,data,mime):
        return await client.post(root,params={"name":name},content=data,headers={**a,"Content-Type":mime})
    first=await upload("一.pdf",b"%PDF-1.4\n%%EOF","application/pdf")
    assert first.status_code==201,first.text
    buf=BytesIO()
    with ZipFile(buf,"w") as z:
        for n in ["[Content_Types].xml","word/document.xml","_rels/.rels"]:
            z.writestr(n,"<x/>")
    second=await upload("备用.docx",buf.getvalue(),"application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    assert second.status_code==201,second.text
    path=root+"/"+second.json()["id"]
    assert (await client.get(path,headers=b)).status_code==404
    assert (await client.get(path,headers=a)).content==buf.getvalue()
    assert (await client.post(path+"/default",headers=a)).status_code==204
    assert (await client.put(path,headers=a,json={"name":"新名.docx"})).status_code==200
    assert (await client.get(root,headers=a)).json()["items"][0]["name"]=="新名.docx"
    assert (await client.delete(path,headers=a)).status_code==204
    assert (await client.get(root,headers=a)).json()["items"][0]["is_default"]
    async def change(**kw):
        return await client.put(BASE+"/account",headers=a,json={"current_code":"111111",**kw})
    assert (await change(kind="phone",value="00011110002",new_code="222222")).status_code==409
    assert (await change(kind="email",value="demo@example.invalid",new_code="444444")).status_code==204
    assert (await client.get(BASE+"/profile",headers=a)).status_code==401
    a=await otp("00011110001")
    assert (await client.get(BASE+"/account",headers=a)).json()["email"]=="d***@example.invalid"
    password="Synthetic-Candidate-Pass!"
    assert (await change(kind="password",value=password)).status_code==204
    async def login(phone,pw):
        return await client.post(BASE+"/password-login",json={"phone":phone,"password":pw})
    assert (await login("00011110001","invalid")).status_code==401
    a={"Authorization":"Bearer "+(await login("00011110001",password)).json()["token"]}
    assert (await change(kind="phone",value="00011110003",new_code="333333")).status_code==204
    assert (await login("00011110001",password)).status_code==401
    a={"Authorization":"Bearer "+(await login("00011110003",password)).json()["token"]}
    assert len((await client.get(root,headers=a)).json()["items"])==1
