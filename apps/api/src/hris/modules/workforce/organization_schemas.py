# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from hris.core.concurrency import VersionCommand


class OrganizationRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class EffectivePeriod(OrganizationRequest):
    effective_from: date
    effective_to: date | None = None

    @model_validator(mode="after")
    def validate_period(self) -> "EffectivePeriod":
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("effective_to不能早于effective_from")
        return self


class OrganizationTypeCreate(OrganizationRequest):
    # ORG-TYPE-CODE-20261118: mixed-case identifiers are preserved, never uppercased.
    code: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,49}$")
    name: str = Field(min_length=1, max_length=100)
    sort_order: int = Field(default=0, ge=0)


class OrganizationTypeUpdate(OrganizationRequest):
    # EDIT-UNUSED-20261126: editable business code, never the internal primary key.
    code: str | None = Field(default=None, pattern=r"^[A-Za-z][A-Za-z0-9_]{0,49}$")
    name: str | None = Field(default=None, min_length=1, max_length=100)
    sort_order: int | None = Field(default=None, ge=0)
    is_active: bool | None = None
    # ORG-EDIT-REASON-20261118: direct edits still audit; the default is explicitly system-authored.
    change_reason: str = Field(default="直接编辑（系统记录）", min_length=1, max_length=500)

    @model_validator(mode="after")
    def require_change(self) -> "OrganizationTypeUpdate":
        if not ({"code", "name", "sort_order", "is_active"} & self.model_fields_set):
            raise ValueError("至少提供一个组织类型修改字段")
        if "is_active" in self.model_fields_set and "change_reason" not in self.model_fields_set:
            raise ValueError("启用或禁用仍须填写原因")
        if "code" in self.model_fields_set and self.code is None:
            raise ValueError("编号不能为空")
        return self


class OrganizationTypeView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    sort_order: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class OrganizationCreate(EffectivePeriod):
    hrg_person_ids: list[UUID] | None = Field(default=None, max_length=3)
    legal_entity_ids: list[UUID] | None = None
    leader_person_ids: list[UUID] | None = Field(default=None, max_length=3)
    name: str = Field(min_length=1, max_length=200)
    organization_type_id: UUID
    parent_organization_id: UUID | None = None
    country_code: str | None = Field(default=None, pattern=r"^[A-Z]{2,3}$")
    command: VersionCommand


class OrganizationVersionCreate(OrganizationRequest):
    hrg_person_ids: list[UUID] | None = Field(default=None, max_length=3)
    # ORG-DRAG-20261118: optional snapshot guard for reparenting; keep existing clients compatible.
    edit_token: str | None = Field(default=None, min_length=1)
    legal_entity_ids: list[UUID] | None = None
    leader_person_ids: list[UUID] | None = Field(default=None, max_length=3)
    name: str = Field(min_length=1, max_length=200)
    organization_type_id: UUID
    parent_organization_id: UUID | None = None
    country_code: str | None = Field(default=None, pattern=r"^[A-Z]{2,3}$")
    status: Literal["active", "inactive"] = "active"
    effective_date: date
    command: VersionCommand


class OrganizationEditCommand(VersionCommand):
    # ORG-EDIT-REASON-20261118: editing needs no user reason; retain an explicit system audit marker.
    change_reason: str = Field(default="直接编辑（系统记录）", min_length=1, max_length=500)


class OrganizationEdit(OrganizationRequest):
    hrg_person_ids: list[UUID] | None = Field(default=None, max_length=3)
    # 2026-11-18：纠错不移动生效日期，快照令牌保护同一版本的并发编辑。
    target_version: int = Field(ge=1)
    edit_token: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=200)
    organization_type_id: UUID
    parent_organization_id: UUID | None = None
    country_code: str | None = Field(default=None, pattern=r"^[A-Z]{2,3}$")
    legal_entity_ids: list[UUID] | None = None
    leader_person_ids: list[UUID] | None = Field(default=None, max_length=3)
    command: OrganizationEditCommand


class OrganizationEventView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    event_type: str
    effective_date: date
    status: str
    payload: dict[str, object]
    expected_version: int
    idempotency_key: UUID
    change_reason: str
    applied_at: datetime | None
    cancelled_at: datetime | None


class OrganizationEventPage(BaseModel):
    items: list[OrganizationEventView]
    total: int
    limit: int
    offset: int


class OrganizationView(BaseModel):
    edit_token: str = ""
    aggregate_version: int = 1
    id: UUID
    code: str
    name: str
    organization_type_id: UUID
    organization_type_code: str
    organization_type_name: str
    parent_organization_id: UUID | None
    parent_organization_code: str | None
    country_code: str | None
    status: str
    effective_from: date
    effective_to: date | None
    version: int
    planned_events: list[OrganizationEventView] = Field(default_factory=list)


class OrganizationTreeNode(BaseModel):
    id: UUID
    code: str
    name: str
    organization_type_code: str
    status: str
    # ORG-CONTACTS-20261201: list contacts follow the tree's effective date.
    leader_names: list[str] = Field(default_factory=list)
    hrg_names: list[str] = Field(default_factory=list)
    children: list["OrganizationTreeNode"] = Field(default_factory=list)


class OrganizationLegalEntitySet(EffectivePeriod):
    legal_entity_ids: list[UUID]
    command: VersionCommand


class OrganizationLeaderSet(EffectivePeriod):
    person_ids: list[UUID]
    command: VersionCommand


class BpMembershipCreate(EffectivePeriod):
    person_id: UUID
    bp_type: Literal["EBP", "TBP", "FBP"]
    organization_ids: list[UUID] = Field(min_length=1)
    command: VersionCommand

    @field_validator("bp_type", mode="before")
    @classmethod
    def reject_duplicate_hrg_entry(cls, value: object) -> object:
        # ORG-HRG-UNIFIED-20261201: HRG has one source, the department relationship.
        if value in ("HRBP", "HRG"):
            raise ValueError("HRBP已统一为HRG，请在部门详情的HRG字段维护，不可通过BP身份重复创建")
        return value


class BpServiceScopeSet(EffectivePeriod):
    organization_ids: list[UUID] = Field(min_length=1)
    command: VersionCommand


class RelationSetView(BaseModel):
    organization_id: UUID
    effective_from: date
    effective_to: date | None
    version: int
    related_ids: list[UUID]


class BpMembershipView(BaseModel):
    id: UUID
    person_id: UUID
    bp_type: Literal["EBP", "TBP", "FBP"]
    organization_ids: list[UUID]
    effective_from: date
    effective_to: date | None
    version: int
    status: str


class OrganizationRelationsView(BaseModel):
    hrg_person_ids: list[UUID] = Field(default_factory=list)
    hrg_version: int = 1
    effective_at: date
    legal_entity_ids: list[UUID]
    legal_entity_version: int
    leader_person_ids: list[UUID]
    leader_version: int
    bp_membership_ids: list[UUID]


class OrganizationSiblingOrder(OrganizationRequest):
    parent_organization_id: UUID
    organization_ids: list[UUID] = Field(min_length=1, max_length=10000)


class CostCenterCreate(EffectivePeriod):
    code: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{0,49}$")
    name: str = Field(min_length=1, max_length=200)
    country_code: str | None = Field(default=None, pattern=r"^[A-Z]{2,3}$")


class CostCenterEdit(CostCenterCreate):
    expected_version: int = Field(ge=1)


class CostCenterView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    country_code: str | None
    status: str
    effective_from: date
    effective_to: date | None
    version: int


class CostAllocationLine(OrganizationRequest):
    cost_center_id: UUID
    allocation_percent: Decimal = Field(gt=0, le=100, decimal_places=4)


class CostAllocationSet(EffectivePeriod):
    lines: list[CostAllocationLine] = Field(min_length=1)
    command: VersionCommand


class CostAllocationView(BaseModel):
    organization_id: UUID
    effective_at: date
    version: int
    lines: list[CostAllocationLine]


class RevenueTargetMonthInput(OrganizationRequest):
    month: int = Field(ge=1, le=12)
    amount: Decimal = Field(ge=0, decimal_places=4)


class RevenueTargetSet(OrganizationRequest):
    year: int = Field(ge=2000, le=2200)
    currency_code: str = Field(pattern=r"^[A-Z]{3}$")
    annual_amount: Decimal = Field(ge=0, decimal_places=4)
    months: list[RevenueTargetMonthInput]
    command: VersionCommand


class RevenueTargetView(BaseModel):
    id: UUID
    organization_id: UUID
    year: int
    currency_code: str
    annual_amount: Decimal
    months: list[RevenueTargetMonthInput]
    version: int


class RevenueCurrencyTotal(BaseModel):
    annual_amount: Decimal
    months: dict[int, Decimal]


class RevenueAggregationView(BaseModel):
    organization_id: UUID
    year: int
    include_descendants: bool
    targets: list[RevenueTargetView]
    totals_by_currency: dict[str, RevenueCurrencyTotal]
