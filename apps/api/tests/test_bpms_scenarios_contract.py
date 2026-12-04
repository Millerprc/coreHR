# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-SCENARIOS-20261201: declared scenes and signature paths cannot silently diverge."""
from uuid import uuid4

import pytest

from hris.modules.bpms.schemas import BPMSDefinition, FlowEdge, FlowNode
from hris.modules.bpms.validation import validate_definition, validate_values
from hris.modules.workflow.bpms_scenarios import scenario_catalog, validate_scenario_definition


def configured(code):
    definition = BPMSDefinition.model_validate(next(row["definition"] for row in scenario_catalog() if row["code"] == code))
    for node in definition.nodes:
        if node.type in {"approval", "simulated_signature"}:
            node.assignee_ids = [uuid4()]
    return definition


@pytest.mark.parametrize("code", [row["code"] for row in scenario_catalog()])
def test_every_advertised_scene_has_publishable_contract(code):
    definition = configured(code)
    validate_definition(definition)
    validate_scenario_definition(definition)


@pytest.mark.parametrize("code", ["contract_signing", "contract_renewal"])
def test_contract_cannot_bypass_simulated_signature(code):
    definition = configured(code)
    definition.nodes.append(FlowNode(id="branch", label="分支", type="condition"))
    from hris.modules.bpms.schemas import Condition, ConditionRule
    definition.edges = [FlowEdge(source="start", target="approval"), FlowEdge(source="approval", target="branch"),
        FlowEdge(source="branch", target="signature", condition=Condition(rules=[ConditionRule(field="reason", operator="eq", value="sign")])),
        FlowEdge(source="branch", target="end", is_default=True), FlowEdge(source="signature", target="end")]
    with pytest.raises(ValueError, match="每条完成路径"):
        validate_definition(definition)


def test_standard_fields_cannot_be_removed_or_hidden():
    definition = configured("preboarding")
    definition.fields = [field for field in definition.fields if field.key != "person_id"]
    with pytest.raises(ValueError, match="员工"):
        validate_scenario_definition(definition)


def test_recruitment_cannot_publish_a_branch_bypassing_approval():
    from hris.modules.bpms.schemas import Condition, ConditionRule
    definition = configured("recruitment_request")
    definition.nodes.append(FlowNode(id="branch", label="分支", type="condition"))
    definition.edges = [FlowEdge(source="start", target="branch"), FlowEdge(source="approval", target="end"),
        FlowEdge(source="branch", target="approval", condition=Condition(rules=[ConditionRule(field="reason", operator="eq", value="A")])),
        FlowEdge(source="branch", target="end", is_default=True)]
    with pytest.raises(ValueError, match="每条完成路径"):
        validate_definition(definition)


def test_legacy_transfer_reason_text_remains_supported():
    definition = configured("transfer")
    next(f for f in definition.fields if f.key == "reason").type = "text"
    validate_scenario_definition(definition)


def test_employee_type_uses_dictionary_code_not_uuid():
    definition = configured("generic")
    from hris.modules.bpms.schemas import FormField
    definition.fields = [FormField(key="employee_type_code", label="员工类型", type="employee_type", required=True)]
    assert validate_values(definition, {"employee_type_code": "REGULAR"}) == {"employee_type_code": "REGULAR"}


def test_signature_fields_cannot_be_edited_even_for_generic():
    definition = configured("contract_signing")
    definition.adapter = "generic"
    definition.nodes[2].field_permissions = {"reason": "edit"}
    with pytest.raises(ValueError, match="不支持修改"):
        validate_definition(definition)
