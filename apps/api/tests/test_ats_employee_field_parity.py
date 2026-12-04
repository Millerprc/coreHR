# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""员工字段改名、必填性或长度变化时，不能静默破坏简历交接。"""
import pytest

from hris.modules.workforce.extended_schemas import PersonCreate
from hris.modules.workforce.personnel_schemas import (
    EducationRecordCreate, FamilyMemberCreate, PersonContactCreate, ProjectExperienceCreate,
    WorkExperienceCreate,
)
from hris.modules.workflow.ats_resume_handoff import PersonSupplement
from hris.modules.workflow.ats_resume_schema import (
    ResumeBasic, ResumeContact, ResumeEducation, ResumeFamily, ResumeProject, ResumeWork,
)


@pytest.mark.parametrize(("candidate", "employee"), [
    (ResumeContact, PersonContactCreate), (ResumeWork, WorkExperienceCreate),
    (ResumeProject, ProjectExperienceCreate), (ResumeEducation, EducationRecordCreate),
    (ResumeFamily, FamilyMemberCreate),
])
def test_candidate_fields_match_the_employee_write_contract(candidate, employee):
    hr_fields = {"effective_from", "effective_to", "change_reason"}
    archive = employee.model_json_schema()
    resume = candidate.model_json_schema()
    assert resume["properties"] == {
        key: schema for key, schema in archive["properties"].items() if key not in hr_fields
    }
    assert set(resume["required"]) == set(archive["required"]) - hr_fields


def test_person_fields_exclude_hr_commands_but_include_roster_supplements():
    hr_fields = {"change_reason", "employee_number", "reserve_employee_number"}
    assert set(ResumeBasic.model_fields) == (
        (set(PersonCreate.model_fields) - hr_fields) | set(PersonSupplement.model_fields)
    )
