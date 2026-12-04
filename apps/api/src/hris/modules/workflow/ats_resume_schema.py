# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""Candidate-owned resume fields, using the employee record vocabulary without HR/system fields."""
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from hris.modules.workforce.personnel_schemas import ContactType


class ResumeFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ResumeBasic(ResumeFields):
    legal_name: str = Field(min_length=1, max_length=200)
    display_name: str | None = Field(None, min_length=1, max_length=200)
    former_name: str | None = Field(None, max_length=200)
    gender_code: str | None = Field(None, max_length=30)
    birth_date: date | None = None
    first_work_date: date | None = None
    nickname: str | None = Field(None, max_length=200)
    notes: str | None = Field(None, max_length=1000)
    nationality_code: str | None = Field(None, min_length=2, max_length=3)
    country_code: str | None = Field(None, min_length=2, max_length=3)
    ethnicity_code: str | None = Field(None, max_length=50)
    marital_status_code: str | None = Field(None, max_length=50)
    political_status_code: str | None = Field(None, max_length=50)


class ResumeContact(ResumeFields):
    contact_type: ContactType
    contact_value: str = Field(min_length=1, max_length=320)
    is_primary: bool = False

    @model_validator(mode="after")
    def nonempty_phone(self):
        if self.contact_type.endswith("_phone") and not any(c.isdigit() for c in self.contact_value):
            raise ValueError("联系方式需要包含电话号码")
        return self


def check_period(start: date, end: date | None):
    if end is not None and end < start:
        raise ValueError("结束日期不能早于开始日期")


class ResumeWork(ResumeFields):
    employer_name: str = Field(min_length=1, max_length=300)
    job_title: str = Field(min_length=1, max_length=200)
    job_description: str = Field(min_length=1, max_length=3000)
    work_start_date: date
    work_end_date: date | None = None

    @model_validator(mode="after")
    def dates(self):
        check_period(self.work_start_date, self.work_end_date)
        return self


class ResumeProject(ResumeFields):
    project_name: str = Field(min_length=1, max_length=300)
    project_responsibilities: str = Field(min_length=1, max_length=3000)
    project_start_date: date
    project_end_date: date | None = None

    @model_validator(mode="after")
    def dates(self):
        check_period(self.project_start_date, self.project_end_date)
        return self


class ResumeEducation(ResumeFields):
    institution_name: str = Field(min_length=1, max_length=300)
    education_level_code: str = Field(min_length=1, max_length=50)
    major_name: str = Field(min_length=1, max_length=200)
    education_description: str = Field(min_length=1, max_length=3000)
    study_start_date: date
    study_end_date: date | None = None

    @model_validator(mode="after")
    def dates(self):
        check_period(self.study_start_date, self.study_end_date)
        return self


class ResumeFamily(ResumeFields):
    relationship_code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    phone: str | None = Field(None, min_length=1, max_length=50)
    occupation: str | None = Field(None, min_length=1, max_length=200)
    notes: str | None = Field(None, min_length=1, max_length=3000)
    is_emergency_contact: bool = False


class CandidateResumeInput(ResumeFields):
    # 一次应聘可有多段经历；不从「工作与项目经历」旧文本猜测任一子记录。
    schema_version: Literal[2]
    basic: ResumeBasic
    work_experiences: list[ResumeWork] = Field(default_factory=list, max_length=100)
    project_experiences: list[ResumeProject] = Field(default_factory=list, max_length=100)
    education_records: list[ResumeEducation] = Field(default_factory=list, max_length=100)
    family_members: list[ResumeFamily] = Field(default_factory=list, max_length=100)


class ResumeV2(CandidateResumeInput):
    # 内部存档/交接可携带联系方式；候选人提交的表单不接收此字段。
    contacts: list[ResumeContact] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def primary_contact_per_type(self):
        types = [c.contact_type for c in self.contacts if c.is_primary]
        if len(types) != len(set(types)):
            raise ValueError("每种联系方式最多一条首选记录")
        return self
