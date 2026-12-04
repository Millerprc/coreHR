# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ATS 我的档案：仅用当前候选人身份，不使用员工档案接口或公网文件链接。"""
import base64
import json
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from starlette.concurrency import run_in_threadpool

from hris.core.config import get_settings
from hris.core.licensing.guard import ensure_write_allowed
from hris.core.personnel_security import ProtectedValue, SensitiveDataError, protector_from_settings
from hris.modules.workflow.ats_portal import DB, Me, demo_only, reject
from hris.modules.workflow.ats_portal_models import PortalIdentity, ProfilePart
from hris.modules.workflow.ats_resume_schema import CandidateResumeInput, ResumeContact, ResumeV2
from hris.modules.workflow.models import Candidate
from hris.modules.workforce.person_avatar_service import MAX_BYTES, prepare_avatar
from hris.modules.workforce.person_attachment_service import validate_content

router = APIRouter(prefix="/api/v1/ats/portal/profile", dependencies=[Depends(demo_only)])
HEADERS = {"Cache-Control":"no-store", "X-Content-Type-Options":"nosniff"}


class LegacyResume(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    target: str = Field(default="", max_length=150)
    education: str = Field(default="", max_length=3000)
    experience: str = Field(default="", max_length=3000)
    skills: str = Field(default="", max_length=2000)


async def save(db, me, kind, value):
    await ensure_write_allowed("lifecycle", session=db)
    await db.get(Candidate, me, with_for_update=True)
    try:
        encrypted = protector_from_settings(get_settings()).protect(value, field_code="ats_profile_"+kind,
            record_id=me, normalizer=lambda s:s, masker=lambda s:"")
    except SensitiveDataError:
        reject("档案加密服务不可用", 503)
    part = await db.get(ProfilePart, (me, kind))
    if part is None:
        part = ProfilePart(candidate_id=me, kind=kind)
        db.add(part)
    part.key_version, part.nonce, part.ciphertext = encrypted.key_version, encrypted.nonce, encrypted.ciphertext
    await db.flush()


def reveal(part):
    try:
        return protector_from_settings(get_settings()).reveal(
            ProtectedValue(part.key_version, part.nonce, part.ciphertext, "", ""),
            field_code="ats_profile_"+part.kind, record_id=part.candidate_id)
    except SensitiveDataError:
        reject("档案暂时无法读取", 503)


def unpack_resume(part: ProfilePart) -> ResumeV2 | LegacyResume:
    raw = json.loads(reveal(part))
    if "schema_version" in raw:
        return ResumeV2.model_validate(raw)
    return LegacyResume.model_validate(raw)


def resume_display_name(resume: ResumeV2 | LegacyResume | None) -> str | None:
    if isinstance(resume, ResumeV2):
        return resume.basic.display_name or resume.basic.legal_name
    return resume.name if resume else None


async def read_resume_v2(db, candidate_id: UUID) -> ResumeV2 | None:
    """供已鉴权的入职命令使用；没有结构化版本就不生成员工记录。"""
    part = await db.get(ProfilePart, (candidate_id, "resume"))
    resume = unpack_resume(part) if part else None
    if not isinstance(resume, ResumeV2):
        return None
    # 简历手机号唯一来源是绑定身份；旧版手填号码留在加密存档，不作为入职电话。
    phone = await db.scalar(select(PortalIdentity.phone).where(PortalIdentity.candidate_id == candidate_id))
    if not phone:
        reject("未绑定候选人手机号，无法预填入职联系方式", 409)
    return resume.model_copy(update={"contacts":[ResumeContact(
        contact_type="personal_phone", contact_value=phone, is_primary=True)]})


@router.get("")
async def profile(db: DB, me: Me):
    phone = await db.scalar(select(PortalIdentity.phone).where(PortalIdentity.candidate_id == me))
    kinds = set(await db.scalars(select(ProfilePart.kind).where(ProfilePart.candidate_id == me)))
    part = await db.get(ProfilePart,(me,"resume")) if "resume" in kinds else None
    stored = unpack_resume(part) if part else None
    resume = stored if isinstance(stored, ResumeV2) else None
    legacy = stored if isinstance(stored, LegacyResume) else None
    if "legacy" in kinds:
        history = await db.get(ProfilePart,(me,"legacy"))
        if history:
            legacy = LegacyResume.model_validate_json(reveal(history))
    name = resume_display_name(resume or legacy)
    return {"display_name":name or (await db.get(Candidate,me)).display_name,
            "phone":phone[:3]+"****"+phone[-4:],
            "resume":resume.model_dump(exclude={"contacts"}) if resume else None, "legacy_resume":legacy,
            "has_avatar":"avatar" in kinds, "has_file":"file" in kinds or any(k.startswith("cv") for k in kinds)}


@router.put("/resume", status_code=204)
async def save_resume(data: CandidateResumeInput | LegacyResume, db: DB, me: Me):
    await db.get(Candidate, me, with_for_update=True)
    current = await db.get(ProfilePart,(me,"resume"))
    previous = unpack_resume(current) if current else None
    if isinstance(previous, ResumeV2) and isinstance(data, LegacyResume):
        reject("简历表单已升级，请刷新页面后再保存。", 409)
    if isinstance(previous, LegacyResume) and isinstance(data, CandidateResumeInput):
        # 加密上下文含资料类型，升级必须重新加密原文，不能直接复制密文或丢弃旧栏。
        await save(db,me,"legacy",previous.model_dump_json())
    stored = (ResumeV2(**data.model_dump(), contacts=previous.contacts if isinstance(previous, ResumeV2) else [])
              if isinstance(data, CandidateResumeInput) else data)
    await save(db,me,"resume",stored.model_dump_json())


@router.put("/{kind}", status_code=204)
async def upload(kind: Literal["avatar","file"], request: Request, db: DB, me: Me):
    mime = request.headers.get("content-type","").split(";")[0].lower()
    if mime not in ({"image/png","image/jpeg"} if kind=="avatar" else {"application/pdf"}):
        reject("头像仅支持 JPG、PNG；简历附件仅支持 PDF",422)
    data = bytearray()
    limit = MAX_BYTES if kind=="avatar" else 4*1024*1024
    async for chunk in request.stream():
        if len(data)+len(chunk)>limit:
            reject("文件超过大小限制",413)
        data.extend(chunk)
    raw = bytes(data)
    if kind=="avatar":
        raw = await run_in_threadpool(prepare_avatar,raw,mime)
    else:
        validate_content(raw,".pdf")
        from hris.modules.workflow.ats_resume_files import store_validated
        await store_validated(db,me,"我的简历.pdf",raw,"legacy_pdf")
        return
    await save(db,me,kind,base64.b64encode(raw).decode("ascii"))


@router.get("/{kind}")
async def download(kind: Literal["avatar","file"], db: DB, me: Me):
    key = kind
    if kind=="file":
        from hris.modules.workflow.ats_resume_files import manifest
        key=next((i["id"] for i in await manifest(db,me) if i.get("source")=="legacy_pdf"),kind)
    part = await db.get(ProfilePart,(me,key))
    if not part:
        reject("文件不存在",404)
    return Response(base64.b64decode(reveal(part)),media_type="image/png" if kind=="avatar" else "application/pdf",
        headers={**HEADERS,**({"Content-Disposition":'attachment; filename="resume.pdf"'} if kind=="file" else {})})


@router.delete("/{kind}", status_code=204)
async def remove(kind: Literal["avatar","resume","file"], db: DB, me: Me):
    await ensure_write_allowed("lifecycle", session=db)
    await db.get(Candidate,me,with_for_update=True)
    kinds = ("resume","legacy") if kind == "resume" else (kind,)
    if kind=="file":
        from hris.modules.workflow.ats_resume_files import manifest, persist
        items=await manifest(db,me)
        key=next((i["id"] for i in items if i.get("source")=="legacy_pdf"),"file")
        await db.execute(delete(ProfilePart).where(ProfilePart.candidate_id==me,ProfilePart.kind==key))
        await persist(db,me,[i for i in items if i["id"]!=key])
        return
    await db.execute(delete(ProfilePart).where(ProfilePart.candidate_id==me,ProfilePart.kind.in_(kinds)))
