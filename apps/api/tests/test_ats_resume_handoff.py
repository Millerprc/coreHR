# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import date

import pytest
from pydantic import ValidationError

from hris.modules.workflow.ats_resume_handoff import prepare_onboarding_resume
from hris.modules.workflow.ats_resume_schema import ResumeV2


def test_candidate_fields_survive_workforce_draft_without_employment_fields():
    basic = dict(legal_name="合成甲", display_name="合成别名", former_name="合成乙", nickname="甲",
                 birth_date="2000-01-01", first_work_date="2022-06-01", notes="虚构示例",
                 gender_code="U", nationality_code="CN", country_code="CN", ethnicity_code="X",
                 marital_status_code="X", political_status_code="X")
    resume = ResumeV2.model_validate(dict(
        schema_version=2, basic=basic,
        contacts=[dict(contact_type="personal_email", contact_value="demo@example.invalid", is_primary=True)],
        work_experiences=[dict(employer_name="示例单位", job_title="助理", job_description="示例职责",
                               work_start_date="2022-06-01", work_end_date="2024-01-01")],
        project_experiences=[dict(project_name="示例项目", project_responsibilities="测试",
                                  project_start_date="2023-01-01", project_end_date=None)],
        education_records=[dict(institution_name="示例学校", major_name="计算机", education_level_code="本科",
                                education_description="示例经历", study_start_date="2018-09-01", study_end_date="2022-06-01")],
        family_members=[dict(relationship_code="OTHER", name="示例家人", phone="00000000000",
                             occupation="示例职业", notes="示例说明", is_emergency_contact=b)
                        for b in (True,False)],
    ))
    effective = date(2026, 12, 2)
    draft = prepare_onboarding_resume(resume, effective_from=effective, change_reason="示例入职审核")
    assert draft.person.employee_number is None
    assert not draft.person.reserve_employee_number
    mapped = draft.person.model_dump(mode="json") | draft.person_supplement.model_dump(mode="json")
    # 每增加一个候选人基础字段都必须明确它在人事档案的落点。
    assert {k:mapped[k] for k in type(resume.basic).model_fields} == resume.basic.model_dump(mode="json")
    assert set(type(draft).model_fields) == {"person", "person_supplement", "contacts", "work_experiences",
                                       "project_experiences", "education_records", "family_members"}
    for key in ("contacts","work_experiences","project_experiences","education_records","family_members"):
        source = [r.model_dump() for r in getattr(resume,key)]
        result = [r.model_dump(exclude={"effective_from","effective_to","change_reason"}) for r in getattr(draft,key)]
        assert result == source
        assert all(r.effective_from == effective and r.effective_to is None and r.change_reason == "示例入职审核"
                   for r in getattr(draft,key))


def test_pure_conversion_does_not_invent_data_or_reserve_employee_number():
    resume = ResumeV2.model_validate({"schema_version":2,"basic":{"legal_name":"示例"}})
    draft = prepare_onboarding_resume(resume, effective_from=date(2026,12,2), change_reason="示例审核")
    assert draft.contacts == []
    assert draft.person.display_name == "示例"  # 与员工建档本身的默认显示名一致。
    with pytest.raises(ValidationError):
        prepare_onboarding_resume(resume, effective_from=date(2026,12,2), change_reason="")
