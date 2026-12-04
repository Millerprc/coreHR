# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from sqlalchemy import select
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from hris.modules.workflow.ats_portal_models import PortalIdentity, ProfilePart
from hris.modules.workflow.ats_profile import resume_display_name, unpack_resume
from hris.modules.workflow.extended_schemas import CandidateResponse
from hris.modules.workflow.models import Candidate


async def current_resume_names(db: AsyncSession, ids: set[UUID]) -> dict[UUID, str | None]:
    if not ids:
        return {}
    resumes = await db.scalars(select(ProfilePart).where(ProfilePart.candidate_id.in_(ids),
                                                         ProfilePart.kind == "resume"))
    return {part.candidate_id: resume_display_name(unpack_resume(part)) for part in resumes}


async def candidate_views(db: AsyncSession, candidates: list[Candidate]) -> list[CandidateResponse]:
    # 管理端按人展示当前简历姓名和绑定手机；仅合成响应，不覆盖 HR 原值或历史投递快照。
    if not candidates:
        return []
    ids = [c.id for c in candidates]
    phones = dict((await db.execute(select(PortalIdentity.candidate_id, PortalIdentity.phone)
                                    .where(PortalIdentity.candidate_id.in_(ids)))).all())
    names = await current_resume_names(db, set(ids))
    result = []
    for candidate in candidates:
        view = CandidateResponse.model_validate(candidate)
        view.display_name = names.get(candidate.id) or view.display_name
        mobile = phones.get(candidate.id) or view.contact_payload.get("mobile") or view.contact_payload.get("phone")
        if mobile:
            view.contact_payload = {**view.contact_payload, "mobile": mobile}
        result.append(view)
    return result
