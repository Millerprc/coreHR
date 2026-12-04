# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ORG-LEGAL-20261201: direct corrections and reference-write serialization."""
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.config import get_settings
from hris.core.errors import ApiError
from hris.modules.platform.import_models import ImportBatch, ImportBatchRow
from hris.modules.workforce.extended_schemas import LegalEntityEdit, LegalEntityResponse
from hris.modules.workforce.models import AuditLog, HrEvent, LegalEntity
from hris.modules.workforce.organization_models import OrganizationEvent


async def ensure_legal_entity_available(session: AsyncSession, entity_id: UUID, effective_at: date) -> LegalEntity:
    # ORG-LEGAL-STATUS-20261201: shared lock serializes new references with status changes.
    await lock_legal_entities(session)
    entity = await session.get(LegalEntity, entity_id, populate_existing=True)
    today = datetime.now(ZoneInfo(get_settings().business_timezone)).date()
    if entity is None or entity.status != "active" or entity.effective_from > effective_at or (
        entity.effective_to is not None and entity.effective_to < max(today, effective_at)
    ):
        raise ApiError(status_code=422, code="LEGAL_ENTITY_NOT_EFFECTIVE", message="法人主体未启用、已失效或不覆盖关联生效日期")
    return entity


async def change_legal_entity_status(session: AsyncSession, entity_id: UUID, status: str,
                                     *, actor_id: UUID, trace_id: str) -> LegalEntity:
    await lock_legal_entities(session, exclusive=True)
    entity = await session.get(LegalEntity, entity_id, with_for_update=True, populate_existing=True)
    if entity is None:
        raise ApiError(status_code=404, code="LEGAL_ENTITY_NOT_FOUND", message="法人主体不存在")
    before = LegalEntityResponse.model_validate(entity).model_dump(mode="json")
    entity.status = status
    session.add(AuditLog(occurred_at=datetime.now(UTC), actor_id=actor_id, trace_id=trace_id,
        action="status", object_type="legal_entity", object_id=entity.id, reason="法人主体启停（系统记录）",
        before_payload=before, after_payload=LegalEntityResponse.model_validate(entity).model_dump(mode="json"), source="api"))
    await session.flush()
    return entity


async def lock_legal_entities(session: AsyncSession, *, exclusive: bool = False) -> None:
    # Reference writers use compatible shared locks, even when called under other
    # domain locks. The exclusive editor never acquires another domain lock.
    function = "pg_advisory_xact_lock" if exclusive else "pg_advisory_xact_lock_shared"
    await session.execute(text(f"SELECT {function}(hashtext('corehr:legal-entities'))"))


def contains_legal_reference(value: Any, entity: LegalEntity, *, names_only: bool = False) -> bool:
    if isinstance(value, dict):
        for key, item in value.items():
            if "legal_entity" in key:
                candidates = item if isinstance(item, list) else [item]
                values = {entity.name} if names_only else {str(entity.id), entity.code, entity.name}
                if any(str(candidate) in values for candidate in candidates):
                    return True
            if contains_legal_reference(item, entity, names_only=names_only):
                return True
    elif isinstance(value, list):
        return any(contains_legal_reference(item, entity, names_only=names_only) for item in value)
    return False


async def edit_legal_entity(session: AsyncSession, entity_id: UUID, payload: LegalEntityEdit,
                            *, actor_id: UUID, trace_id: str) -> LegalEntity:
    await lock_legal_entities(session, exclusive=True)
    entity = await session.get(LegalEntity, entity_id, with_for_update=True, populate_existing=True)
    if entity is None:
        raise ApiError(status_code=404, code="LEGAL_ENTITY_NOT_FOUND", message="法人主体不存在")
    today = datetime.now(ZoneInfo(get_settings().business_timezone)).date()
    if entity.effective_to is not None and entity.effective_to < today:
        raise ApiError(status_code=409, code="LEGAL_ENTITY_HISTORY_READONLY", message="历史法人主体不可编辑")
    changes = payload.model_dump(exclude_unset=True)
    start = changes.get("effective_from", entity.effective_from)
    end = changes.get("effective_to", entity.effective_to)
    if end is not None and end < start:
        raise ApiError(status_code=422, code="LEGAL_ENTITY_PERIOD_INVALID", message="结束日期不能早于开始日期")
    structural = any(key not in {"name", "registered_name"} and value != getattr(entity, key)
                     for key, value in changes.items())
    if structural:
        for table in LegalEntity.metadata.tables.values():
            for column in table.columns:
                if any(fk.target_fullname == "legal_entities.id" for fk in column.foreign_keys):
                    if await session.scalar(select(column).where(column == entity.id).limit(1)):
                        raise ApiError(status_code=409, code="LEGAL_ENTITY_REFERENCED", message="法人主体已被引用，仅允许编辑名称和注册名称")
    rename = changes.get("name", entity.name) != entity.name
    if structural or rename:
        query = select(ImportBatchRow.payload, ImportBatchRow.target_id, ImportBatch.entity_type, ImportBatch.status).join(
            ImportBatch, ImportBatch.id == ImportBatchRow.batch_id)
        if not structural:
            query = query.where(ImportBatch.status.notin_({"completed", "completed_with_errors"}))
        rows = await session.stream(query.execution_options(yield_per=100))
        try:
            async for data, target_id, kind, status in rows:
                if rename and status not in {"completed", "completed_with_errors"} and contains_legal_reference(data, entity, names_only=True):
                    raise ApiError(status_code=409, code="LEGAL_ENTITY_NAME_REFERENCED", message="法人名称已有导入引用，不能直接修改")
                if structural and (target_id == entity.id or contains_legal_reference(data, entity)
                                   or (kind == "legal_entity" and data.get("code") == entity.code)):
                    raise ApiError(status_code=409, code="LEGAL_ENTITY_REFERENCED", message="法人主体已有导入引用，仅允许编辑名称和注册名称")
        finally:
            await rows.close()
    if structural:
        events = await session.stream(select(HrEvent.object_type, HrEvent.object_id, HrEvent.planned_payload,
            HrEvent.before_payload, HrEvent.actual_payload).execution_options(yield_per=100))
        try:
            async for object_type, object_id, planned, before_data, actual in events:
                if (object_type in {"legal_entity", "legal_entities"} and object_id == entity.id) or any(
                    contains_legal_reference(data, entity) for data in (planned, before_data, actual)
                ):
                    raise ApiError(status_code=409, code="LEGAL_ENTITY_REFERENCED", message="法人主体已被人事事件引用，仅允许编辑名称和注册名称")
        finally:
            await events.close()
        events = await session.stream_scalars(select(OrganizationEvent.payload).execution_options(yield_per=100))
        try:
            async for data in events:
                if contains_legal_reference(data, entity):
                    raise ApiError(status_code=409, code="LEGAL_ENTITY_REFERENCED", message="法人主体已被组织事件引用，仅允许编辑名称和注册名称")
        finally:
            await events.close()
    code = changes.get("code", entity.code)
    if code != entity.code and await session.scalar(select(LegalEntity.id).where(LegalEntity.code == code, LegalEntity.id != entity.id)):
        raise ApiError(status_code=409, code="LEGAL_ENTITY_CODE_EXISTS", message="业务编码已存在")
    before = LegalEntityResponse.model_validate(entity).model_dump(mode="json")
    for key, value in changes.items():
        setattr(entity, key, value)
    after = LegalEntityResponse.model_validate(entity).model_dump(mode="json")
    session.add(AuditLog(occurred_at=datetime.now(UTC), actor_id=actor_id, trace_id=trace_id,
        action="edit", object_type="legal_entity", object_id=entity.id,
        reason="直接编辑（系统记录）", before_payload=before, after_payload=after, source="api"))
    await session.flush()
    return entity
