# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""EMP-IMPORT-20261130: permission-gated, bounded CSV transport."""
from typing import Annotated
from fastapi import APIRouter, Depends, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from hris.modules.platform.dependencies import require_permissions
from hris.modules.platform.models import UserAccount
from hris.modules.workforce.extended_api import DbSession
from hris.modules.workforce.employee_import_codec import MAX_FILE, invalid, read_rows, excel_template_bytes
from hris.modules.workforce.employee_template_options import employee_template_options
from hris.modules.workforce.employee_import_schemas import EmployeeImportResult
from hris.modules.workforce.employee_import_service import import_rows

router = APIRouter(prefix="/api/v1/employee-import", tags=["employee-import"])
ImportAdmin = Annotated[UserAccount, Depends(require_permissions("WORKFORCE_ADMIN", "PERSON_VIEW", "PERSON_EDIT_BASIC", "PERSON_SENSITIVE_VIEW"))]


@router.get("/template")
async def template(user: ImportAdmin, db: DbSession) -> Response:
    # EXCEL-OPTIONS-20261201: existing import authorization also gates reference downloads.
    options, labels = await employee_template_options(db, user.id)
    content = await run_in_threadpool(excel_template_bytes, options, labels)
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": 'attachment; filename="employee-template.xlsx"', "Cache-Control": "no-store"})


@router.post("/import", response_model=EmployeeImportResult)
async def import_employees(request: Request, db: DbSession, user: ImportAdmin, dry_run: bool = Query(default=True)) -> EmployeeImportResult:
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_FILE:
            raise invalid("文件不能超过4MiB")
        content.extend(chunk)
    rows = await run_in_threadpool(read_rows, bytes(content))
    return await import_rows(rows, db, actor_id=user.id, trace_id=str(request.state.trace_id), dry_run=dry_run)
