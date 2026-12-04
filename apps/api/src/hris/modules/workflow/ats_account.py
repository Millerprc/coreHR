# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""候选人账号独立于员工账号；绑定必须证明当前手机及新联系方式，不按号码合并档案。"""
from datetime import UTC, datetime, timedelta
import json
import secrets
from typing import Literal

from fastapi import APIRouter, Depends, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text
from starlette.concurrency import run_in_threadpool

from hris.core.config import get_settings
from hris.core.licensing.guard import ensure_write_allowed
from hris.modules.platform.security import hash_password, verify_password
from hris.modules.workflow.ats_portal import DB, Me, demo_only, digest, reject
from hris.modules.workflow.ats_portal_models import PortalIdentity, PortalSecurity, ProfilePart
from hris.modules.workflow.ats_profile import save, reveal
from hris.modules.workflow.models import Candidate

router=APIRouter(prefix="/api/v1/ats/portal", dependencies=[Depends(demo_only)])


class LoginPassword(BaseModel):
    phone: str=Field(pattern=r"^(000[0-9]{8}|1[3-9][0-9]{9})$")
    password: str=Field(min_length=1,max_length=128)


class Change(BaseModel):
    model_config=ConfigDict(extra="forbid")
    kind: Literal["password","phone","email"]
    current_code: str=Field(min_length=1,max_length=128)
    value: str=Field(min_length=1,max_length=254)
    new_code: str=Field(default="",max_length=128)


def proof(accounts, target, code):
    expected=accounts.get(target)
    return bool(expected and list(accounts.values()).count(expected)==1 and
                secrets.compare_digest(digest(code),digest(expected)))


@router.post("/password-login")
async def password_login(data:LoginPassword,db:DB,response:Response):
    await ensure_write_allowed("lifecycle",session=db)
    denied=JSONResponse({"code":"INVALID_CREDENTIALS","message":"手机号或密码不正确，或账号暂时不可用"},
                        status_code=401,headers={"Cache-Control":"no-store"})
    if data.phone not in get_settings().ats_demo_accounts:
        return denied
    identity=await db.get(PortalIdentity,data.phone,with_for_update=True)
    if not identity or (await db.get(Candidate,identity.candidate_id)).status=="inactive":
        return denied
    cred=await db.get(PortalSecurity,identity.candidate_id,with_for_update=True)
    now=datetime.now(UTC)
    if not cred or not cred.password_hash or (cred.locked_until and cred.locked_until>now):
        return denied
    if not await run_in_threadpool(verify_password,data.password,cred.password_hash):
        cred.failures+=1
        if cred.failures>=5:
            cred.locked_until,cred.failures=now+timedelta(minutes=15),0
        return denied
    cred.failures,cred.locked_until=0,None
    token="ats_demo_"+secrets.token_urlsafe(32)
    identity.token_hash,identity.expires_at=digest(token),now+timedelta(hours=1)
    response.headers["Cache-Control"]="no-store"
    return {"token":token,"expires_at":identity.expires_at}


@router.get("/account")
async def account(db:DB,me:Me):
    identity=await db.scalar(select(PortalIdentity).where(PortalIdentity.candidate_id==me))
    part=await db.get(ProfilePart,(me,"bound_email"))
    email=json.loads(reveal(part)) if part else ""
    cred=await db.get(PortalSecurity,me)
    return {"phone":identity.phone[:3]+"****"+identity.phone[-4:],
            "email":(email[0]+"***@"+email.rsplit("@",1)[1]) if email else None,
            "has_password":bool(cred and cred.password_hash),"email_demo_enabled":bool(get_settings().ats_demo_emails)}


@router.put("/account",status_code=204)
async def change(data:Change,db:DB,me:Me):
    await ensure_write_allowed("lifecycle",session=db)
    cfg=get_settings()
    if data.kind=="phone":
        # 与验证码登录共用号码锁，新号不得属于另一个候选人。
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),{"key":"ats_demo:"+data.value})
    identity=await db.scalar(select(PortalIdentity).where(PortalIdentity.candidate_id==me).with_for_update())
    if not proof(cfg.ats_demo_accounts,identity.phone,data.current_code):
        reject("当前绑定手机的验证码不正确",422)
    if data.kind in {"phone", "email"}:
        from hris.modules.workflow.ats_contact_service import assign_contacts, bound_contacts
        from hris.modules.workflow.models import Candidate
        candidate = await db.get(Candidate, me, with_for_update=True)
        _, old_email = await bound_contacts(db, me)
        payload = dict(candidate.contact_payload or {})
    if data.kind=="password":
        if not 12<=len(data.value)<=128 or not data.value.strip():
            reject("密码须为 12 至 128 个字符",422)
        cred=await db.get(PortalSecurity,me)
        if not cred:
            cred=PortalSecurity(candidate_id=me)
            db.add(cred)
        cred.password_hash=await run_in_threadpool(hash_password,data.value)
        cred.failures,cred.locked_until=0,None
    elif data.kind=="phone":
        if not proof(cfg.ats_demo_accounts,data.value,data.new_code):
            reject("新手机未配置演示验证或验证码不正确",422)
        if await db.get(PortalIdentity,data.value):
            reject("新手机号不可绑定",409)
        for k in ("mobile", "phone"):
            if payload.get(k):
                payload[k] = data.value
        await assign_contacts(db, candidate, payload, data.value, old_email, public=True)
        candidate.contact_payload = payload
        identity.phone=data.value
    else:
        email=data.value.strip().lower()
        if "@" not in email or not proof(cfg.ats_demo_emails,email,data.new_code):
            reject("新邮箱未配置演示验证或验证码不正确",422)
        if payload.get("email"):
            payload["email"] = email
        await assign_contacts(db, candidate, payload, identity.phone, email, public=True)
        candidate.contact_payload = payload
        await save(db,me,"bound_email",json.dumps(email))
    identity.expires_at=datetime.now(UTC)
