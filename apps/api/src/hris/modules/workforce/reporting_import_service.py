# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""REPORTING-IMPORT-20261201: validate through the shared service, all-or-nothing."""
import re
from datetime import date
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.errors import ApiError
from hris.modules.workforce.models import Person
from hris.modules.workforce.reporting_import_codec import HEADERS
from hris.modules.workforce.reporting_service import ReportingRelationService


class ImportErrorItem(BaseModel):
    row: int
    field: str
    message: str


class ImportResult(BaseModel):
    total_rows: int
    valid_rows: int
    imported_rows: int
    errors: list[ImportErrorItem]


async def import_rows(rows: list[tuple[int, dict[str, str]]], db: AsyncSession, *,
                      actor_id: UUID, trace_id: str, dry_run: bool) -> ImportResult:
    service = ReportingRelationService(db, actor_id=actor_id, trace_id=trace_id)
    await service.lock_writes()
    errors: list[ImportErrorItem] = []
    valid = 0
    batch = await db.begin_nested()
    try:
        for number, values in rows:
            field = '汇报关系'
            try:
                async with db.begin_nested():
                    people = {}
                    for key in ('manager_employee_number', 'subordinate_employee_number'):
                        field = HEADERS[key]
                        value = values.get(key, '')
                        if not re.fullmatch(r'[0-9]{6}', value):
                            raise ValueError('请填写6位工号，并将单元格设为文本以保留前导零')
                        person_id = await db.scalar(select(Person.id).where(Person.employee_number == value))
                        if person_id is None:
                            raise ValueError(f'工号{value}不存在，请先维护员工档案')
                        people[key] = person_id
                    field = HEADERS['relation_type']
                    relation_type = {'直属': 'direct', '实线': 'direct', 'direct': 'direct',
                                     '虚线': 'dotted', 'dotted': 'dotted'}.get(values.get('relation_type', '').lower())
                    if not relation_type:
                        raise ValueError('请填写直属/实线/direct或虚线/dotted')
                    dates = {}
                    for key in ('effective_from', 'effective_to'):
                        field = HEADERS[key]
                        value = values.get(key, '')
                        if key == 'effective_to' and not value:
                            dates[key] = None
                            continue
                        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                            raise ValueError('请填写YYYY-MM-DD格式的日期')
                        try:
                            dates[key] = date.fromisoformat(value)
                        except ValueError as exc:
                            raise ValueError('日期不存在，请检查年月日') from exc
                    field = '汇报关系'
                    await service.create_relation(manager_person_id=people['manager_employee_number'],
                        subordinate_person_id=people['subordinate_employee_number'], relation_type=relation_type,
                        effective_from=dates['effective_from'], effective_to=dates['effective_to'])
                    await db.flush()
                    valid += 1
            except (ApiError, ValueError) as exc:
                errors.append(ImportErrorItem(row=number, field=field, message=str(exc)))
        if dry_run or errors:
            await batch.rollback()
        else:
            await batch.commit()
    except BaseException:
        if batch.is_active:
            await batch.rollback()
        raise
    return ImportResult(total_rows=len(rows), valid_rows=valid,
                        imported_rows=valid if not dry_run and not errors else 0, errors=errors)
