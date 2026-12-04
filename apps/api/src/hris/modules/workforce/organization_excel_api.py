# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""ORG-IMPORT-20261118: authenticated Excel transport."""
from fastapi import APIRouter, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from hris.modules.workforce.organization_api import DbSession, OrganizationAdmin, service
from hris.modules.workforce.organization_excel_codec import MAX_FILE, invalid, read_rows, template_bytes
from hris.modules.workforce.organization_excel_service import import_rows

router = APIRouter(prefix="/api/v1/organization-excel", tags=["organization-import"])


@router.get("/template")
async def download_template(request: Request, db: DbSession, user: OrganizationAdmin) -> Response:
    # EXCEL-OPTIONS-20261201: download current enabled reference data, never cache across users.
    org_service = service(db, user, request)
    types = {item.code: item.name for item in await org_service.list_types(active_only=True)}
    parents = await org_service.template_organization_options()
    return Response(await run_in_threadpool(template_bytes, types, parents), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="organization-template.xlsx"', "Cache-Control": "no-store"})


@router.post("/import")
async def import_excel(request: Request, db: DbSession, user: OrganizationAdmin,
                       dry_run: bool = Query(default=True)) -> dict:
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > MAX_FILE:
            raise invalid("文件不能超过4MiB")
    rows = await run_in_threadpool(read_rows, bytes(content))
    return await import_rows(rows, db, service(db, user, request), dry_run=dry_run)
