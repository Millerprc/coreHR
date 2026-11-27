# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""ORG-IMPORT-20261118: transactional organization Excel batch service."""
from uuid import uuid4
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from hris.core.concurrency import VersionCommand
from hris.core.errors import ApiError
from hris.modules.workforce.models import Organization, OrganizationType
from hris.modules.workforce.organization_schemas import OrganizationCreate
from hris.modules.workforce.organization_service import OrganizationService
from hris.modules.workforce.organization_excel_codec import invalid


async def import_rows(rows: list[tuple[int, dict[str, str]]], db: AsyncSession,
                      org_service: OrganizationService, *, dry_run: bool) -> dict:
    await org_service.lock_hierarchy()
    errors = []
    codes = [row["组织编号"] for _, row in rows]
    for number, row in rows:
        if not row["组织编号"] or codes.count(row["组织编号"]) > 1:
            errors.append({"row": number, "message": "组织编号为空或文件内重复"})
    if errors:
        return {"total": len(rows), "valid": len(rows) - len(errors), "errors": errors, "committed": False}
    batch = await db.begin_nested()
    try:
        known = {o.code: o.id for o in (await db.scalars(select(Organization))).all()}
        types = {t.code: t.id for t in (await db.scalars(select(OrganizationType).where(OrganizationType.is_active.is_(True)))).all()}
        pending = list(rows)
        while pending:
            progressed = False
            for number, row in list(pending):
                parent_code = row["上级部门编号"]
                if parent_code and parent_code not in known and parent_code in codes:
                    continue
                pending.remove((number, row))
                progressed = True
                try:
                    async with db.begin_nested():
                        if row["组织编号"] in known:
                            raise invalid("组织编号已存在；仅支持新增")
                        if parent_code and parent_code not in known:
                            raise invalid("上级部门编号不存在")
                        if not parent_code and known:
                            raise invalid("除空库首个根组织外必须填写上级部门编号")
                        if row["部门类型代码"] not in types:
                            raise invalid("部门类型代码不存在或未启用")
                        payload = OrganizationCreate(name=row["部门名称"], organization_type_id=types[row["部门类型代码"]],
                            parent_organization_id=known.get(parent_code), effective_from=row["生效日期"],
                            country_code=row["国家代码"] or None,
                            command=VersionCommand(expected_version=1, idempotency_key=uuid4(), change_reason=row["变更原因"]))
                        created = await org_service.create(payload, imported_code=row["组织编号"])
                        known[row["组织编号"]] = created.id
                except (ApiError, ValidationError) as exc:
                    message = exc.message if isinstance(exc, ApiError) else "; ".join(e["msg"] for e in exc.errors())
                    errors.append({"row": number, "message": message})
            if not progressed:
                errors.extend({"row": n, "message": "父级存在循环或父级行校验失败"} for n, _ in pending)
                break
        if dry_run or errors:
            await batch.rollback()
        else:
            await batch.commit()
    except BaseException:
        if batch.is_active:
            await batch.rollback()
        raise
    return {"total": len(rows), "valid": len(rows) - len(errors), "errors": errors, "committed": not dry_run and not errors}
