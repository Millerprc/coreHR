# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""任职工作地独立生效；主职和兼岗保持各自原有任职边界。"""
from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select

from hris.core.business_calendar import business_date
from hris.core.errors import ApiError
from hris.modules.workforce.models import (
    AssignmentWorkLocation as L, Employment, EmploymentAssignment as A, OrganizationPersonRelation as C,
)


class LocationWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    relation_type: Literal["primary", "concurrent"]
    relation_id: UUID
    effective_from: date
    work_location_code: str | None = Field(max_length=100)


def relations(person_id, day, primary):
    model = A if primary else C
    query = select(model)
    if primary:
        query = query.join(Employment).where(Employment.person_id == person_id,
            func.coalesce(Employment.actual_start_date, Employment.planned_start_date) <= day,
            or_(Employment.end_date.is_(None), Employment.end_date >= day))
    else:
        query = query.where(C.person_id == person_id)
    return query.where(model.relation_type == ("primary" if primary else "concurrent"),
        model.effective_from <= day, or_(model.effective_to.is_(None),
            model.effective_to >= day if primary else model.effective_to > day))


async def codes_at(db, primary_ids, concurrent_ids, day):
    if not primary_ids and not concurrent_ids:
        return {}
    rows = await db.scalars(select(L).where(or_(L.assignment_id.in_(primary_ids), L.concurrent_id.in_(concurrent_ids)),
        L.effective_from <= day).order_by(L.effective_from.desc()))
    result = {}
    for row in rows:
        result.setdefault((row.assignment_id is not None, row.assignment_id or row.concurrent_id), row.work_location_code)
    return result


async def panel(db, person_id, day):
    from hris.modules.platform.work_locations import location_options
    from hris.modules.workforce.concurrent_positions_service import ConcurrentPositionService
    from hris.modules.workforce.historical_roster_service import HistoricalRosterService
    primary = (await db.scalars(relations(person_id, day, True).order_by(A.effective_from, A.id))).all()
    concurrent = (await db.scalars(relations(person_id, day, False).order_by(C.effective_from, C.id))).all()
    codes = await codes_at(db, [r.id for r in primary], [r.id for r in concurrent], day)
    options = dict((await db.execute(location_options())).all())
    names = dict((await db.execute(location_options(active_only=False))).all())
    jobs = {r.id:r.job_id for r in primary}
    for r in concurrent:
        try:
            jobs[r.id] = UUID(str(ConcurrentPositionService._decode_note(r.note).get("job_id")))
        except ValueError:
            jobs[r.id] = None
    history = HistoricalRosterService(db)
    orgs = await history._organization_names({r.organization_id for r in [*primary, *concurrent]}, as_of=day)
    titles = await history._job_names({v for v in jobs.values() if v}, as_of=day)
    items = []
    for r in [*primary, *concurrent]:
        code = codes.get((isinstance(r, A), r.id))
        items.append(dict(id=r.id, relation_type=r.relation_type, organization=orgs.get(r.organization_id),
            job=titles.get(jobs[r.id]), work_location_code=code, work_location_name=names.get(code,code)))
    return {"items":items, "options":[{"value":k,"label":v} for k,v in options.items()]}


async def set_location(db, service, person_id, cmd):
    from hris.modules.platform.work_locations import validate_work_locations
    if cmd.effective_from < business_date():
        raise ApiError(status_code=422, code="LOCATION_HISTORY_READONLY", message="不能修改历史日期的工作地")
    primary = cmd.relation_type == "primary"
    model = A if primary else C
    target = await db.scalar(relations(person_id,cmd.effective_from,primary).where(model.id == cmd.relation_id).with_for_update(of=model))
    if target is None:
        raise ApiError(status_code=404, code="LOCATION_ASSIGNMENT_NOT_FOUND", message="此员工在该日期没有这条任职")
    if cmd.work_location_code is not None:
        await validate_work_locations(db,[cmd.work_location_code])
    fk = L.assignment_id if primary else L.concurrent_id
    row = await db.scalar(select(L).where(fk == target.id, L.effective_from == cmd.effective_from))
    before = (await codes_at(db,[target.id] if primary else [],[] if primary else [target.id],cmd.effective_from)).get((primary,target.id))
    if row is None:
        row = L(**{fk.key:target.id},effective_from=cmd.effective_from)
        db.add(row)
    row.work_location_code = cmd.work_location_code
    await db.flush()
    service._audit(action="assignment.work_location",object_type="assignment_work_location",object_id=row.id,
        reason="维护任职工作地",before={"work_location_code":before},after=cmd.model_dump(mode="json"))


async def people_location_referenced(db, code, historical=False):
    if historical:
        return bool(await db.scalar(select(L.id).where(L.work_location_code==code).limit(1)))
    today = business_date()
    # 后继记录开始后旧值不再占用字典，但保留原始任职历史。
    periods = select(L.assignment_id, L.concurrent_id,L.effective_from,L.work_location_code,
        func.lead(L.effective_from).over(partition_by=(L.assignment_id,L.concurrent_id),order_by=L.effective_from).label("until")).subquery()
    p=periods.c
    query=select(p.work_location_code).outerjoin(A,A.id==p.assignment_id).outerjoin(Employment,Employment.id==A.employment_id).outerjoin(C,C.id==p.concurrent_id).where(
        p.work_location_code==code,or_(p.until.is_(None),p.until>today),
        or_(p.assignment_id.is_not(None) & (or_(A.effective_to.is_(None),A.effective_to>=func.greatest(today,p.effective_from))) &
            or_(Employment.end_date.is_(None),Employment.end_date>=func.greatest(today,p.effective_from)),
            p.concurrent_id.is_not(None) & or_(C.effective_to.is_(None),C.effective_to>func.greatest(today,p.effective_from))))
    return bool(await db.scalar(query.limit(1)))
