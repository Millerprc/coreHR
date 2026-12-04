# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from sqlalchemy import or_, select, text
from hris.core.errors import ApiError
from hris.core.personnel_security import SensitiveDataError
from hris.modules.workflow.ats_contact_v1 import contacts, digests
from hris.modules.workflow.models import Candidate


async def assign_contacts(db, candidate, payload, phone=None, email=None, *, public=False):
    """HR、首次登录及换绑共用同一把键锁；校验命中绝不等于获得对方的账号。"""
    try:
        values = contacts(payload, phone, email)
        if not any(values.values()):
            raise ValueError("请至少填写手机号或邮箱")
        keys = digests(values)
    except ValueError as exc:
        raise ApiError(status_code=422, code="ATS_CONTACT_INVALID", message=str(exc)) from None
    except SensitiveDataError:
        raise ApiError(status_code=503, code="ATS_CONTACT_UNAVAILABLE", message="候选人查重暂不可用") from None
    predicates = []
    for kind, key in sorted(keys.items()):
        if key:
            await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"), {"key": key})
            predicates.append(getattr(Candidate, kind + "_digest") == key)
    query = select(Candidate.candidate_number).where(or_(*predicates))
    if candidate.id:
        query = query.where(Candidate.id != candidate.id)
    owners = set(await db.scalars(query))
    if owners:
        message = ("联系方式不可用于此操作" if public else "手机号和邮箱分别属于不同候选人，请人工核实"
                   if len(owners)>1 else f"联系方式已存在，请使用已有候选人档案：{next(iter(owners))}")
        raise ApiError(status_code=409, code="ATS_CONTACT_CONFLICT", message=message)
    candidate.mobile_digest, candidate.email_digest = keys["mobile"], keys["email"]


async def bound_contacts(db, candidate_id):
    import json
    from hris.modules.workflow.ats_portal_models import PortalIdentity, ProfilePart
    from hris.modules.workflow.ats_profile import reveal

    phone = await db.scalar(select(PortalIdentity.phone).where(PortalIdentity.candidate_id == candidate_id))
    part = await db.get(ProfilePart, (candidate_id, "bound_email"))
    return phone, json.loads(reveal(part)) if part else None
