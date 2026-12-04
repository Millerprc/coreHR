# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-ACTIVATE-20261201: keep legacy endpoints outside BPMS field-policy boundaries."""
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from hris.core.errors import ApiError
from hris.modules.bpms.models import BPMSSubmission, BPMSVersion
from hris.modules.workflow.models import (
    WorkflowDefinition, WorkflowInstance, WorkflowTask, WorkflowVersion,
)


def bpms_definition_filter() -> ColumnElement[bool]:
    # Ownership comes from persisted BPMS links, never a forgeable category label.
    return select(BPMSVersion.id).where(
        BPMSVersion.runtime_definition_id == WorkflowDefinition.id,
    ).exists()


def bpms_instance_filter() -> ColumnElement[bool]:
    return or_(
        select(BPMSSubmission.id).where(
            BPMSSubmission.runtime_instance_id == WorkflowInstance.id,
        ).exists(),
        select(BPMSVersion.id).join(
            WorkflowVersion,
            WorkflowVersion.workflow_definition_id == BPMSVersion.runtime_definition_id,
        ).where(
            WorkflowVersion.id == WorkflowInstance.workflow_version_id,
        ).exists(),
    )


def bpms_task_filter() -> ColumnElement[bool]:
    return select(WorkflowInstance.id).where(
        WorkflowInstance.id == WorkflowTask.workflow_instance_id,
        bpms_instance_filter(),
    ).exists()


def _reject_bpms(found: UUID | None) -> None:
    if found is not None:
        raise ApiError(
            status_code=403,
            code="BPMS_ENTRY_REQUIRED",
            message="此流程由 BPMS 管理，请从流程与表单入口查看或办理",
        )


async def require_legacy_definition(session: AsyncSession, definition_id: UUID) -> None:
    _reject_bpms(await session.scalar(select(WorkflowDefinition.id).where(
        WorkflowDefinition.id == definition_id, bpms_definition_filter(),
    )))


async def require_legacy_instance(session: AsyncSession, instance_id: UUID) -> None:
    _reject_bpms(await session.scalar(select(WorkflowInstance.id).where(
        WorkflowInstance.id == instance_id, bpms_instance_filter(),
    )))


async def require_legacy_task(session: AsyncSession, task_id: UUID) -> None:
    _reject_bpms(await session.scalar(select(WorkflowTask.id).where(
        WorkflowTask.id == task_id, bpms_task_filter(),
    )))


async def require_legacy_business_object(
    session: AsyncSession, object_type: str, object_id: UUID,
) -> None:
    # BPMS-ACTIVATE-20261201: a legacy definition must not rebind a BPMS-owned HR event.
    # The business object's label is not enough: verify the instance's persisted BPMS owner.
    _reject_bpms(await session.scalar(select(WorkflowInstance.id).where(
        WorkflowInstance.business_object_type == object_type,
        WorkflowInstance.business_object_id == object_id,
        bpms_instance_filter(),
    ).limit(1)))
