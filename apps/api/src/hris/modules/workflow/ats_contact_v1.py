# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""版本化的候选人联系方式口径，同时用于历史档案回填；不保存新的明文索引。"""
import re

from hris.core.config import get_settings
from hris.core.personnel_security import protector_from_settings


def normalize(kind, raw):
    if raw is None or raw == "":
        return None
    if not isinstance(raw, str):
        raise ValueError("联系方式格式不正确")
    value = raw.strip()
    if not value:
        return None
    if kind == "mobile":
        value = re.sub(r"[\s()\-]", "", value)
        if value.startswith("0086"):
            value = "+86" + value[4:]
        if re.fullmatch(r"\+86[0-9]{11}", value):
            value = value[3:]
        if not re.fullmatch(r"\+?[0-9]{6,15}", value):
            raise ValueError("手机号格式不正确")
    else:
        value = value.casefold()
        if len(value) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", value):
            raise ValueError("邮箱格式不正确")
    return value


def contacts(payload, bound_phone=None, bound_email=None):
    result = {}
    for kind, values in (("mobile", (payload.get("mobile"), payload.get("phone"), bound_phone)),
                         ("email", (payload.get("email"), bound_email))):
        normalized = {v for raw in values if (v := normalize(kind, raw))}
        if len(normalized) > 1:
            raise ValueError("联系方式与已有记录不一致；已绑定联系方式请通过账号验证修改")
        result[kind] = next(iter(normalized), None)
    return result


def digests(values):
    protector = protector_from_settings(get_settings())
    return {k: protector.digest(v, field_code="ats_candidate_" + k, normalizer=str)
            if v else None for k, v in values.items()}
