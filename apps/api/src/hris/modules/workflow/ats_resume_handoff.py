# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""Build review-only workforce inputs from a structured candidate resume; no database writes."""
from datetime import date

from pydantic import BaseModel

from hris.modules.workforce.extended_schemas import PersonCreate
from hris.modules.workforce.personnel_schemas import (
    EducationRecordCreate,
    FamilyMemberCreate,
    PersonContactCreate,
    ProjectExperienceCreate,
    WorkExperienceCreate,
)
from hris.modules.workflow.ats_resume_schema import ResumeV2


class PersonSupplement(BaseModel):
    """Person columns supported by the roster but not by PersonCreate."""

    nickname: str | None = None
    first_work_date: date | None = None
    notes: str | None = None


class OnboardingResumeDraft(BaseModel):
    person: PersonCreate
    person_supplement: PersonSupplement
    contacts: list[PersonContactCreate]
    work_experiences: list[WorkExperienceCreate]
    project_experiences: list[ProjectExperienceCreate]
    education_records: list[EducationRecordCreate]
    family_members: list[FamilyMemberCreate]


def prepare_onboarding_resume(
    resume: ResumeV2, *, effective_from: date, change_reason: str,
) -> OnboardingResumeDraft:
    # 简历只预填人档。生效日、审计原因由经授权的入职环节提供；不占工号，不生成任职，
    # 不按姓名或手机号归并旧人；候选人的经历日期也不是人档的生效/失效日期。
    supplement = set(PersonSupplement.model_fields)
    context = {"effective_from": effective_from, "change_reason": change_reason}
    return OnboardingResumeDraft(
        person=PersonCreate(**resume.basic.model_dump(exclude=supplement),
                            reserve_employee_number=False, change_reason=change_reason),
        person_supplement=PersonSupplement(**resume.basic.model_dump(include=supplement)),
        contacts=[PersonContactCreate(**r.model_dump(), **context) for r in resume.contacts],
        work_experiences=[WorkExperienceCreate(**r.model_dump(), **context) for r in resume.work_experiences],
        project_experiences=[ProjectExperienceCreate(**r.model_dump(), **context) for r in resume.project_experiences],
        education_records=[EducationRecordCreate(**r.model_dump(), **context) for r in resume.education_records],
        family_members=[FamilyMemberCreate(**r.model_dump(), **context) for r in resume.family_members],
    )
