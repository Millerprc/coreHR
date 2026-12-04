# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-20261201: executable definition and value contract."""
import pytest
from hris.modules.bpms.schemas import BPMSDefinition
from hris.modules.bpms.validation import validate_definition, validate_values


def definition(**changes):
    return BPMSDefinition.model_validate({"code": "test", "name": "合成申请", "fields": [{"key": "amount", "label": "金额", "type": "number", "required": True}], "nodes": [{"id": "start", "label": "开始", "type": "start"}, {"id": "end", "label": "结束", "type": "end"}], "edges": [{"source": "start", "target": "end"}], **changes})


def test_valid_definition_and_values():
    value = definition()
    validate_definition(value)
    assert validate_values(value, {"amount": 12}) == {"amount": 12}


@pytest.mark.parametrize("kind,readonly,adapter", [
    ("person", False, "generic"), ("department", False, "generic"),
    ("position", False, "generic"), ("legal_entity", False, "generic"),
    ("text", True, "generic"), ("text", False, "transfer"),
])
def test_publication_rejects_unsupported_approval_edits(kind, readonly, adapter):
    """BPMS-ACTIVATE-20261201: do not advertise edits requiring broader directory access."""
    from uuid import uuid4
    value = definition(
        adapter=adapter,
        fields=[{"key": "value", "label": "字段", "type": kind, "readonly": readonly}],
        nodes=[{"id": "start", "label": "开始", "type": "start"}, {"id": "approve", "label": "审批", "type": "approval", "assignee_ids": [str(uuid4())], "field_permissions": {"value": "edit"}}, {"id": "end", "label": "结束", "type": "end"}],
        edges=[{"source": "start", "target": "approve"}, {"source": "approve", "target": "end"}],
    )
    with pytest.raises(ValueError, match="审批"):
        validate_definition(value)
    for permission in ("readonly", "hidden"):
        value.nodes[1].field_permissions["value"] = permission
        validate_definition(value)


@pytest.mark.parametrize("values", [{}, {"amount": True}, {"amount": "12"}, {"amount": 12, "injected": 1}, {"amount": float("nan")}, {"amount": 10 ** 400}])
def test_reject_invalid_number(values):
    with pytest.raises(ValueError):
        validate_values(definition(), values)


def test_reject_cycle():
    value = definition(edges=[{"source": "start", "target": "start"}, {"source": "start", "target": "end"}])
    with pytest.raises(ValueError):
        validate_definition(value)


def test_readonly_cannot_be_forged():
    value = definition(fields=[{"key": "snapshot", "label": "原任职", "type": "text", "readonly": True}])
    with pytest.raises(ValueError):
        validate_values(value, {"snapshot": "伪造"})
    assert validate_values(value, {}, trusted_values={"snapshot": "原职位"}) == {"snapshot": "原职位"}


def test_hidden_required_not_required_and_forgery_rejected():
    value = definition(fields=[{"key": "flag", "label": "开关", "type": "switch"}, {"key": "note", "label": "说明", "type": "text", "required": True, "visible_when": {"rules": [{"field": "flag", "operator": "eq", "value": True}]}}])
    assert validate_values(value, {"flag": False}) == {"flag": False}
    with pytest.raises(ValueError):
        validate_values(value, {"flag": False, "note": "伪造"})


def test_approval_permission_preserves_previous_readonly():
    assert validate_values(definition(), {}, previous={"amount": 8}, permissions={"amount": "readonly"}) == {"amount": 8}
    with pytest.raises(ValueError):
        validate_values(definition(), {"amount": 9}, previous={"amount": 8}, permissions={"amount": "readonly"})


def test_empty_approval_permissions_deny_edits():
    with pytest.raises(ValueError):
        validate_values(definition(), {"amount": 9}, previous={"amount": 8}, permissions={})


@pytest.mark.parametrize("nodes,edges", [
    ([{"id": "start", "type": "start", "label": "开始"}, {"id": "a", "type": "approval", "label": "审批"}, {"id": "end", "type": "end", "label": "结束"}], [{"source": "start", "target": "a"}, {"source": "a", "target": "end"}]),
    ([{"id": "start", "type": "start", "label": "开始"}, {"id": "a", "type": "condition", "label": "条件"}, {"id": "end", "type": "end", "label": "结束"}], [{"source": "start", "target": "end"}, {"source": "a", "target": "end"}]),
])
def test_empty_assignees_and_unreachable_nodes_rejected(nodes, edges):
    with pytest.raises(ValueError):
        validate_definition(definition(nodes=nodes, edges=edges))


def test_no_hr_dependency_in_contract_core():
    import ast
    from pathlib import Path
    from hris.modules.bpms import schemas, validation
    for module in (schemas, validation):
        tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith(("hris.modules.workforce", "hris.modules.workflow"))


def test_generated_contract_is_current():
    from pathlib import Path
    from hris.modules.bpms.export_contract import render
    root = Path(__file__).resolve().parents[3]
    ts, schema = render()
    assert (root / "apps/web/src/business/features/bpms/generated.ts").read_text(encoding="utf-8") == ts
    assert (root / "docs/requirements/BPMS/definition.schema.json").read_text(encoding="utf-8") == schema


@pytest.mark.parametrize("condition", [
    {"rules": [{"field": "missing", "operator": "eq", "value": 1}]},
    {"rules": [{"field": "amount", "operator": "gt", "value": "10"}]},
])
def test_bad_condition_variables_and_types_rejected(condition):
    value = definition(fields=[{"key": "amount", "label": "金额", "type": "number"}, {"key": "note", "label": "说明", "type": "text", "visible_when": condition}])
    with pytest.raises(ValueError):
        validate_definition(value)


def test_reference_values_never_accept_paths():
    value = definition(fields=[{"key": "file", "label": "附件", "type": "attachment"}])
    with pytest.raises(ValueError):
        validate_values(value, {"file": "C:/private/file.txt"})


def test_multiselect_unhashable_value_rejected_cleanly():
    value = definition(fields=[{"key": "choices", "label": "多选", "type": "multiselect", "options": [{"label": "一", "value": "one"}]}])
    with pytest.raises(ValueError):
        validate_values(value, {"choices": [{"bad": "input"}]})


@pytest.mark.parametrize("operator,expected,values", [("ne", "x", {}), ("eq", None, {}), ("in", [1.0], {"amount": 1}), ("not_in", [None], {"amount": "x"}), ("exists", None, {"amount": None}), ("ne", True, {"amount": False})])
def test_condition_semantics_match_runtime(operator, expected, values):
    runtime = pytest.importorskip("corehr_enterprise.workflow.conditions")
    from hris.modules.bpms.schemas import Condition
    from hris.modules.bpms.validation import matches
    rule = {"field": "amount", "operator": operator, "value": expected}
    condition = Condition.model_validate({"rules": [rule]})
    runtime_rule = {"path": "amount", "operator": operator, "value": expected}
    assert matches(condition, values) == runtime.evaluate_workflow_rule(runtime_rule, values)
