# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""EMP-IMPORT-20261130: bounded initialization commands, not lifecycle events."""
from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class EmployeeImportRow(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    employee_number: str = Field(pattern=r"^[0-9]{6}$")
    legal_name: str = Field(min_length=1, max_length=200)
    organization: str = Field(min_length=1, max_length=200)
    job: str = Field(min_length=1, max_length=200)
    legal_entity: str = Field(min_length=1, max_length=300)
    employee_type: str = Field(min_length=1, max_length=200)
    employment_status: Literal["pending_start", "active", "terminated"]
    is_primary: Literal["true"] = "true"
    operation: Literal["initialize"] = "initialize"
    change_type: Literal["initialize"] = "initialize"
    change_reason: str = Field(default="员工初始化", max_length=500)
    national_id: str | None = Field(default=None, pattern=r"^[0-9]{17}[0-9Xx]$")
    passport_number: str | None = Field(default=None, max_length=255)
    passport_country: str | None = Field(default=None, pattern=r"^[A-Z]{2,3}$")
    gender_code: Literal["M", "F", "U"] | None = None
    birth_date: date | None = None
    hire_date: date
    first_work_date: date | None = None
    level: str | None = Field(default=None, max_length=200)
    grade: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=1000)
    effective_from: date
    end_date: date | None = None
    phone: str | None = Field(default=None, max_length=320)
    nickname: str | None = Field(default=None, max_length=200)
    display_name: str | None = Field(default=None, max_length=200)

    @model_validator(mode="before")
    @classmethod
    def empty_cells(cls, data: dict) -> dict:
        return {key: value for key, value in data.items() if value != ""}


class EmployeeImportError(BaseModel):
    row: int
    field: str | None = None
    message: str


class EmployeeImportResult(BaseModel):
    total: int
    valid: int
    errors: list[EmployeeImportError]
    committed: bool
