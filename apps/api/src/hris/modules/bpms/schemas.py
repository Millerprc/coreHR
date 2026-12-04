# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-20261201: canonical, bounded, declarative contracts; no HR imports."""
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, model_validator

Scalar = str | int | float | bool | None


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ConditionRule(Contract):
    field: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,79}$")
    operator: Literal["eq", "ne", "gt", "gte", "lt", "lte", "in", "not_in", "exists"]
    value: Scalar | list[Scalar] = None

    @model_validator(mode="after")
    def check_value(self):
        if isinstance(self.value, list) and len(self.value) > 200:
            raise ValueError("条件值列表最多200项")
        if self.operator == "exists" and self.value is not None:
            raise ValueError("存在性条件不能指定比较值")
        if self.operator != "exists" and "value" not in self.model_fields_set:
            raise ValueError("比较条件必须指定值")
        if self.operator in {"in", "not_in"} and (not isinstance(self.value, list) or not self.value):
            raise ValueError("包含条件需要非空列表")
        if self.operator not in {"in", "not_in"} and isinstance(self.value, list):
            raise ValueError("当前比较不支持列表")
        return self


class Condition(Contract):
    mode: Literal["all", "any"] = "all"
    rules: list[ConditionRule] = Field(min_length=1, max_length=20)


class FieldOption(Contract):
    label: str = Field(min_length=1, max_length=200)
    value: str = Field(min_length=1, max_length=200)


class FormGroup(Contract):
    id: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,79}$")
    label: str = Field(min_length=1, max_length=200)
    columns: Literal[1, 2] = 1


class FormField(Contract):
    key: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,79}$")
    label: str = Field(min_length=1, max_length=200)
    type: Literal["text", "textarea", "number", "date", "select", "multiselect", "switch", "attachment", "person", "department", "position", "legal_entity", "dictionary", "employment", "agreement", "contract", "employee_type"]
    required: bool = False
    readonly: bool = False
    group: str | None = None
    span: Literal[1, 2] = 1
    options: list[FieldOption] = Field(default_factory=list, max_length=200)
    min_length: int | None = Field(default=None, ge=0, le=10000)
    max_length: int | None = Field(default=None, ge=0, le=10000)
    minimum: float | None = None
    maximum: float | None = None
    visible_when: Condition | None = None


class CanvasPosition(Contract):
    # BPMS-CANVAS-20261201: presentation-only, finite bounded coordinates; never executable expressions.
    x: float = Field(strict=True, ge=-100000, le=100000)
    y: float = Field(strict=True, ge=-100000, le=100000)


class FlowNode(Contract):
    id: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,79}$")
    label: str = Field(min_length=1, max_length=200)
    # BPMS-SCENARIOS-20261201: an explicit manual substitute, never a real e-signature.
    type: Literal["start", "approval", "simulated_signature", "condition", "cc", "end"]
    assignee_kind: Literal["fixed", "department_head", "hrg"] = "fixed"
    assignee_ids: list[UUID] = Field(default_factory=list, max_length=100)
    sign_mode: Literal["all", "any"] = "all"
    field_permissions: dict[str, Literal["hidden", "readonly", "edit"]] = Field(default_factory=dict)
    # Older published definitions have no coordinates and retain their execution semantics.
    position: CanvasPosition | None = None


class FlowEdge(Contract):
    source: str
    target: str
    condition: Condition | None = None
    is_default: bool = False


class BPMSDefinition(Contract):
    schema_version: Literal[1] = 1
    code: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,79}$")
    name: str = Field(min_length=1, max_length=200)
    adapter: Literal["generic", "transfer", "preboarding", "onboarding", "confirmation", "intern_conversion", "outsource_conversion", "secondment", "concurrent_assignment", "termination", "handover", "contract_signing", "contract_renewal", "recruitment_request"] = "generic"
    groups: list[FormGroup] = Field(default_factory=list, max_length=50)
    fields: list[FormField] = Field(default_factory=list, max_length=200)
    nodes: list[FlowNode] = Field(min_length=2, max_length=100)
    edges: list[FlowEdge] = Field(min_length=1, max_length=200)
