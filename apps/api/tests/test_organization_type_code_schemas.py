# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""ORG-TYPE-CODE-20261118 / ORG-EDIT-REASON-20261118 contract regressions."""

import pytest
from pydantic import ValidationError

from hris.modules.platform.import_schemas import OrganizationImport, OrganizationVersionImport
from hris.modules.workforce.organization_schemas import OrganizationTypeCreate, OrganizationTypeUpdate


@pytest.mark.parametrize("code", ["Corp001", "corp_001", "GROUP", "a", "A" * 50])
def test_department_type_code_round_trips_through_all_contracts(code):
    assert OrganizationTypeCreate(code=code, name="集团").code == code
    fields = dict(name="部门", organization_type_code=code, effective_from="2026-01-01")
    assert OrganizationImport(code="DEP001", **fields).organization_type_code == code
    assert OrganizationVersionImport(organization_code="DEP001", change_reason="test", **fields).organization_type_code == code


@pytest.mark.parametrize("code", ["", "1Corp", "Corp 001", "Corp/001", "集团", "A" * 51])
def test_invalid_department_type_codes_remain_rejected(code):
    with pytest.raises(ValidationError):
        OrganizationTypeCreate(code=code, name="集团")
    with pytest.raises(ValidationError):
        OrganizationImport(code="DEP001", name="部门", organization_type_code=code, effective_from="2026-01-01")


def test_direct_edit_has_system_audit_reason_but_status_change_requires_reason():
    assert OrganizationTypeUpdate(name="新名称").change_reason == "直接编辑（系统记录）"
    with pytest.raises(ValidationError):
        OrganizationTypeUpdate(is_active=False)
    assert OrganizationTypeUpdate(is_active=False, change_reason="停用原因").change_reason == "停用原因"
