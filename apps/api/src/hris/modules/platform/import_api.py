# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from hris.modules.platform.import_excel import MAX_FILE, invalid, excel_to_csv, template_bytes, template_options

from hris.core.database import get_db
from hris.modules.platform.dependencies import ensure_permissions, require_permission
from hris.modules.platform.import_models import ImportBatch, ImportBatchRow
from hris.modules.platform.import_schemas import (
    ExportEntityType,
    ImportBatchExecute,
    ImportBatchListResponse,
    ImportBatchResponse,
    ImportBatchRowResponse,
    ImportBatchSummaryResponse,
    ImportBatchValidate,
    ImportEntityType,
    ImportTemplateResponse,
)
from hris.modules.platform.import_service import ImportService
from hris.modules.platform.master_data_export import MasterDataExportService
from hris.modules.platform.models import UserAccount


router = APIRouter(prefix="/api/v1/governance", tags=["phase-1-data-governance"])
DbSession = Annotated[AsyncSession, Depends(get_db)]
GovernanceViewer = Annotated[
    UserAccount,
    Depends(require_permission("DATA_GOVERNANCE_VIEW")),
]
GovernanceAdmin = Annotated[
    UserAccount,
    Depends(require_permission("DATA_GOVERNANCE_ADMIN")),
]


def _service(db: AsyncSession, user: UserAccount, request: Request) -> ImportService:
    return ImportService(
        db,
        actor_id=user.id,
        trace_id=str(request.state.trace_id),
    )


def _detail(batch: ImportBatch, rows: list[ImportBatchRow]) -> ImportBatchResponse:
    summary = ImportBatchSummaryResponse.model_validate(batch).model_dump()
    return ImportBatchResponse(
        **summary,
        rows=[ImportBatchRowResponse.model_validate(row) for row in rows],
    )


@router.get("/exports/{entity_type}")
async def export_current_master_data(
    entity_type: ExportEntityType,
    db: DbSession,
    user: GovernanceViewer,
    request: Request,
) -> Response:
    if entity_type == "person_basic":
        await ensure_permissions(user, db, "PERSON_EXPORT")
    content, filename, row_count = await MasterDataExportService(
        db,
        actor_id=user.id,
        trace_id=str(request.state.trace_id),
    ).export(entity_type)
    return Response(
        content=content,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Export-Row-Count": str(row_count),
        },
    )


@router.get(
    "/import-templates/{entity_type}",
    response_model=ImportTemplateResponse,
)
async def get_import_template(
    entity_type: ImportEntityType,
    db: DbSession,
    user: GovernanceViewer,
    request: Request,
) -> ImportTemplateResponse:
    columns, required = _service(db, user, request).template(entity_type)
    return ImportTemplateResponse(
        entity_type=entity_type,
        columns=columns,
        required_columns=required,
    )


@router.get("/import-templates/{entity_type}/excel")
async def download_excel_template(entity_type: ImportEntityType, db: DbSession, user: GovernanceViewer, request: Request) -> Response:
    # EXCEL-OPTIONS-20261201: retain metadata endpoint and existing governance authorization.
    columns, _ = _service(db, user, request).template(entity_type)
    options = await template_options(db, columns, user.id, str(request.state.trace_id), entity_type)
    content = await run_in_threadpool(template_bytes, columns, options, entity_type)
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{entity_type}-template.xlsx"', "Cache-Control": "no-store"})


@router.post("/import-templates/{entity_type}/read-excel")
async def read_excel_template(entity_type: ImportEntityType, db: DbSession, user: GovernanceAdmin, request: Request) -> dict[str, str]:
    if entity_type == "person_basic":
        await ensure_permissions(user, db, "PERSON_IMPORT")
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_FILE:
            raise invalid("文件不能超过4MiB")
        content.extend(chunk)
    columns, _ = _service(db, user, request).template(entity_type)
    return {"csv": await run_in_threadpool(excel_to_csv, bytes(content), columns)}


@router.post(
    "/import-batches/validate",
    response_model=ImportBatchResponse,
    status_code=status.HTTP_201_CREATED,
)
async def validate_import_batch(
    payload: ImportBatchValidate,
    db: DbSession,
    user: GovernanceAdmin,
    request: Request,
) -> ImportBatchResponse:
    if payload.entity_type == "person_basic":
        await ensure_permissions(user, db, "PERSON_IMPORT")
    batch, rows = await _service(db, user, request).validate_batch(payload)
    return _detail(batch, rows)


@router.get(
    "/import-batches",
    response_model=ImportBatchListResponse,
)
async def list_import_batches(
    db: DbSession,
    user: GovernanceViewer,
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> ImportBatchListResponse:
    items, total = await _service(db, user, request).list_batches(
        limit=limit,
        offset=offset,
    )
    return ImportBatchListResponse(
        items=[ImportBatchSummaryResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/import-batches/{batch_id}",
    response_model=ImportBatchResponse,
)
async def get_import_batch(
    batch_id: UUID,
    db: DbSession,
    user: GovernanceViewer,
    request: Request,
) -> ImportBatchResponse:
    batch, rows = await _service(db, user, request).get_batch(batch_id)
    return _detail(batch, rows)


@router.post(
    "/import-batches/{batch_id}/execute",
    response_model=ImportBatchResponse,
)
async def execute_import_batch(
    batch_id: UUID,
    payload: ImportBatchExecute,
    db: DbSession,
    user: GovernanceAdmin,
    request: Request,
) -> ImportBatchResponse:
    batch_record = await db.get(ImportBatch, batch_id)
    if batch_record is not None and batch_record.entity_type == "person_basic":
        await ensure_permissions(user, db, "PERSON_IMPORT")
    batch, rows = await _service(db, user, request).execute_batch(
        batch_id,
        reason=payload.reason,
    )
    return _detail(batch, rows)
