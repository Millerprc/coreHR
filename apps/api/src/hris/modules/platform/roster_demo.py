# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""仅供本地开发：按当前在职人员的主要手机建立最小权限演示账号。"""
import argparse
import asyncio
import json
import os
import re
from collections import Counter, defaultdict

from sqlalchemy import func, or_, select

from hris.core.business_calendar import business_date
from hris.core.config import get_settings
from hris.core.personnel_security import normalize_phone, protector_from_settings
from hris.modules.platform.models import Role, RolePermission, UserAccount, UserRole
from hris.modules.platform.security import hash_password
from hris.modules.workforce.models import Employment, Person, PersonContact as Contact

ROLE = "RESUME_REVIEWER"
PHONE = re.compile(r"\+?[0-9]{5,20}")


def enabled():
    # 默认环境值不能开启弱初始口令。登录和已有会话也必须受此限制。
    return (os.environ.get("APP_ENV") == "development" and get_settings().app_env == "development"
            and os.environ.get("COREHR_ROSTER_DEMO_ENABLED", "").lower() == "true")


def phone_digest(phone):
    return protector_from_settings(get_settings()).digest(
        phone, field_code="personal_phone", normalizer=normalize_phone)


def employees(day):
    active = select(Employment.id).where(
        Employment.person_id == Person.id, Employment.status == "active",
        func.coalesce(Employment.actual_start_date, Employment.planned_start_date) <= day,
        or_(Employment.end_date.is_(None), Employment.end_date >= day)).exists()
    return select(Person.id, Person.display_name).where(Person.status == "active", active)


def current_contacts(day):
    return select(Contact.person_id, Contact.contact_value_digest).where(
        Contact.contact_type == "personal_phone", Contact.is_primary.is_(True), Contact.effective_from <= day,
        or_(Contact.effective_to.is_(None), Contact.effective_to >= day))


async def safe_role(db):
    return await db.scalar(select(Role.id).where(Role.code == ROLE, Role.is_active.is_(True),
        ~select(RolePermission.id).where(RolePermission.role_id == Role.id).exists()))


async def resolve_phone_account(db, phone: str) -> UserAccount | None:
    # 只把明确的手机号视为别名；数字夹杂字母的普通账号不能规范化成他人手机。
    if not enabled() or not PHONE.fullmatch(phone):
        return None
    if await db.scalar(select(UserAccount.id).where(UserAccount.username == phone)):
        return None
    row = await db.scalar(select(UserAccount).where(UserAccount.demo_phone_digest == phone_digest(phone)))
    return row if row and await demo_account_eligible(db, row) else None


async def demo_account_eligible(db, user) -> bool:
    if not enabled() or not user.demo_phone_digest or not user.person_id or user.status != "active":
        return False
    day = business_date()
    if user.username != f"roster-demo-{user.person_id}" or not await db.scalar(
            employees(day).where(Person.id == user.person_id)):
        return False
    current = current_contacts(day)
    same_phone = (await db.execute(current.where(Contact.contact_value_digest == user.demo_phone_digest))).all()
    own = (await db.execute(current.where(Contact.person_id == user.person_id))).all()
    if same_phone != [(user.person_id, user.demo_phone_digest)] or same_phone != own:
        return False
    role = await safe_role(db)
    assigned = (await db.scalars(select(UserRole.role_id).where(UserRole.user_id == user.id))).all()
    return bool(role and assigned == [role])


async def provision(db, *, apply=False):
    if not enabled():
        raise ValueError("必须显式指定 APP_ENV=development 和 COREHR_ROSTER_DEMO_ENABLED=true")
    role = await safe_role(db)
    if not role:
        raise ValueError("简历评估人角色缺失、已禁用或含全局权限")
    day = business_date()
    people = employees(day).order_by(Person.id)
    # 与已有账号绑定操作使用同一人员行锁；并行重复执行也不覆盖任何账号。
    if apply:
        people = people.with_for_update(of=Person)
    rows = (await db.execute(people)).all()
    contacts = defaultdict(list)
    counts = Counter()
    for pid, digest in (await db.execute(current_contacts(day))).all():
        contacts[pid].append(digest)
        counts[digest] += 1
    used_people, used_names, used_digests = set(), set(), set()
    for pid, name, digest in (await db.execute(select(
            UserAccount.person_id, UserAccount.username, UserAccount.demo_phone_digest))).all():
        used_people.add(pid)
        used_names.add(name)
        used_digests.add(digest)
        if PHONE.fullmatch(name):
            used_digests.add(phone_digest(name))
    result = dict(active=len(rows), no_phone=0, ambiguous=0, existing=0, eligible=0, created=0)
    for pid, name in rows:
        values = contacts[pid]
        if not values:
            result["no_phone"] += 1
            continue
        if len(values) != 1 or counts[values[0]] != 1:
            result["ambiguous"] += 1
            continue
        username = f"roster-demo-{pid}"
        if pid in used_people or values[0] in used_digests or username in used_names:
            result["existing"] += 1
            continue
        result["eligible"] += 1
        if apply:
            account = UserAccount(username=username, display_name=name, person_id=pid,
                demo_phone_digest=values[0], must_change_password=True, password_hash=hash_password("123456"))
            db.add(account)
            await db.flush()
            db.add(UserRole(user_id=account.id, role_id=role))
            result["created"] += 1
    if apply:
        await db.flush()
    return result


async def run(apply):
    from hris.core.database import session_factory

    async with session_factory.begin() as db:
        return await provision(db, apply=apply)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="实际创建；默认仅显示预检数量")
    try:
        print(json.dumps(asyncio.run(run(parser.parse_args().apply)), ensure_ascii=False))
    except Exception:
        # 数据库异常文本可能含绑定参数；命令只报告整体失败。
        raise SystemExit("预检或同步失败；请检查显式开发环境、数据库迁移和评估人角色。") from None
