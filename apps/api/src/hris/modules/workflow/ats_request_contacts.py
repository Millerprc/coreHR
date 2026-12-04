# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ATS-CONTACTS：只提供姓名、工号和自然人 ID，不开放花名册详情。"""
from uuid import UUID

from sqlalchemy import func, or_, select

from hris.core.errors import ApiError
from hris.modules.workforce.models import Employment, Person
from hris.modules.workflow.ats_campus import business_day
from hris.modules.workflow.extended_schemas import RecruitmentRequestResponse, RequestPerson

CONTACT_FIELDS = ("leader_person_ids", "hrg_person_ids")


def active_person():
    day = business_day()
    return select(Employment.id).where(
        Employment.person_id == Person.id, Employment.status == "active",
        func.coalesce(Employment.actual_start_date, Employment.planned_start_date) <= day,
        or_(Employment.end_date.is_(None), Employment.end_date >= day),
    ).exists()


def person_fields():
    return select(Person.id, Person.display_name.label("name"), Person.employee_number)


async def person_options(db, query, limit, offset):
    rows = person_fields().where(Person.status == "active", active_person())
    if needle := (query or "").strip():
        rows = rows.where(or_(*(col.icontains(needle, autoescape=True) for col in
                              (Person.display_name, Person.legal_name, Person.employee_number))))
    total = await db.scalar(select(func.count()).select_from(rows.subquery()))
    page = await db.execute(rows.order_by(Person.employee_number, Person.id).limit(limit).offset(offset))
    return {"items": page.mappings().all(), "total": total, "limit": limit, "offset": offset}


def keep_omitted(payload, existing):
    # 兼容旧客户端和迁移前已提交的提案：缺键不是清空，显式 [] 才移除。
    return payload.model_copy(update={key: getattr(existing, key) for key in CONTACT_FIELDS
                                      if key not in payload.model_fields_set})


async def validate_contacts(db, proposed, existing=None):
    # 已离职历史人员可继续回显，不能新选入（含改挂到另一个角色）。
    added = set().union(*(set(getattr(proposed, key)) - set(getattr(existing, key, ()) or ())
                          for key in CONTACT_FIELDS))
    if added:
        eligible = set(await db.scalars(select(Person.id).where(Person.id.in_(added),
                                                    Person.status == "active", active_person())))
        if eligible != added:
            raise ApiError(status_code=422, code="ATS_CONTACT_NOT_ACTIVE", message="上级领导和 HRG 只能新增在职花名册人员")


async def request_views(db, requests):
    ids = {pid for row in requests for key in CONTACT_FIELDS for pid in getattr(row, key)}
    people = {}
    if ids:
        results = await db.execute(person_fields().where(Person.id.in_(ids)))
        people = {r["id"]: RequestPerson(**r) for r in results.mappings()}
    return [RecruitmentRequestResponse.model_validate(row).model_copy(update={
        key.replace("_ids", "s"): [people[pid] for pid in getattr(row, key) if pid in people]
        for key in CONTACT_FIELDS
    }) for row in requests]


async def change_contact_labels(db, proposed, template_fields):
    # 只给已有申请详情权限的办理人看提案；模板显式定义该角色时交还节点字段权限处理。
    visible = {key: proposed[key] for key in CONTACT_FIELDS if key in proposed and not
               ({key, key.replace("_ids", "_names"), key.replace("_ids", "s")} & template_fields)}
    ids = {UUID(pid) for values in visible.values() for pid in values}
    names = {}
    if ids:
        names = {str(pid): name for pid, name in await db.execute(
            select(Person.id, Person.display_name).where(Person.id.in_(ids)))}
    return {key.replace("_ids", "_names"): [names.get(pid, "人员档案不可用") for pid in values]
            for key, values in visible.items()}
