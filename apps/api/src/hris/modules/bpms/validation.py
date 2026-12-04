# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-20261201: server-side graph, conditional visibility and value policy."""
from datetime import date
import math
from uuid import UUID
from .schemas import BPMSDefinition, Condition


def matches(condition: Condition | None, values: dict) -> bool:
    if condition is None:
        return True
    results = []
    def equal(a, b):
        return (type(a) is type(b) or (type(a) in {int, float} and type(b) in {int, float})) and a == b
    def comparable(a, b):
        return (type(a) in {int, float} and type(b) in {int, float}) or (isinstance(a, str) and isinstance(b, str))
    for rule in condition.rules:
        left, right = values.get(rule.field), rule.value
        op = rule.operator
        if op == "exists":
            result = rule.field in values
        elif rule.field not in values:
            result = False
        elif op in {"eq", "ne"}:
            result = equal(left, right) if op == "eq" else comparable(left, right) and not equal(left, right)
        elif op in {"in", "not_in"}:
            compatible = [item for item in right if equal(left, item) or comparable(left, item)]
            found = any(equal(left, item) for item in compatible)
            result = bool(compatible) and (found if op == "in" else not found)
        else:
            if type(left) not in {int, float} or type(right) not in {int, float}:
                result = False
            else:
                result = {"gt": left > right, "gte": left >= right, "lt": left < right, "lte": left <= right}[op]
        results.append(result)
    return all(results) if condition.mode == "all" else any(results)


def validate_definition(definition: BPMSDefinition, supported_nodes=None) -> None:
    supported_nodes = supported_nodes if supported_nodes is not None else {"start", "approval", "simulated_signature", "condition", "cc", "end"}
    fields = {field.key: field for field in definition.fields}
    nodes = {node.id: node for node in definition.nodes}
    groups = {group.id for group in definition.groups}
    if len(fields) != len(definition.fields) or len(nodes) != len(definition.nodes) or len(groups) != len(definition.groups):
        raise ValueError("字段、分组或节点标识重复")
    conditions = [field.visible_when for field in definition.fields] + [edge.condition for edge in definition.edges]
    for condition in conditions:
        if condition and any(rule.field not in fields for rule in condition.rules):
            raise ValueError("条件引用不存在的字段")
        if condition:
            for rule in condition.rules:
                field = fields[rule.field]
                candidates = rule.value if isinstance(rule.value, list) else [rule.value]
                if field.type in {"multiselect", "attachment"}:
                    raise ValueError("多选和附件不能作为首版路由变量")
                if rule.operator in {"gt", "gte", "lt", "lte"} and field.type != "number":
                    raise ValueError("大小比较仅支持数字字段")
                if rule.operator != "exists":
                    for candidate in candidates:
                        if candidate is None:
                            continue
                        valid_type = (type(candidate) in {int, float} if field.type == "number" else type(candidate) is bool if field.type == "switch" else isinstance(candidate, str))
                        if not valid_type:
                            raise ValueError("条件比较值与字段类型不一致")
    # Visibility is ordered: rules may only reference preceding fields.
    preceding = set()
    for field in definition.fields:
        if field.visible_when and any(rule.field not in preceding for rule in field.visible_when.rules):
            raise ValueError("条件显示只能引用前面的字段，禁止循环依赖")
        preceding.add(field.key)
        if field.group is not None and field.group not in groups:
            raise ValueError("字段引用不存在的分组")
        if field.minimum is not None and field.maximum is not None and field.minimum > field.maximum:
            raise ValueError("最小值不能大于最大值")
        if field.min_length is not None and field.max_length is not None and field.min_length > field.max_length:
            raise ValueError("最短长度不能大于最长长度")
        if len({option.value for option in field.options}) != len(field.options):
            raise ValueError("选项值重复")
        if field.type in {"select", "multiselect"} and not field.options:
            raise ValueError("选择字段必须配置选项")
    starts = [node.id for node in definition.nodes if node.type == "start"]
    ends = [node.id for node in definition.nodes if node.type == "end"]
    if len(starts) != 1 or len(ends) != 1:
        raise ValueError("必须且只能有一个开始和结束")
    outgoing = {key: [] for key in nodes}
    incoming = {key: [] for key in nodes}
    pairs = set()
    for edge in definition.edges:
        if edge.source not in nodes or edge.target not in nodes or (edge.source, edge.target) in pairs:
            raise ValueError("连线引用无效或重复")
        pairs.add((edge.source, edge.target))
        outgoing[edge.source].append(edge)
        incoming[edge.target].append(edge)
    if incoming[starts[0]] or outgoing[ends[0]]:
        raise ValueError("开始不能有入线，结束不能有出线")
    for node in definition.nodes:
        if node.type not in supported_nodes:
            raise ValueError(f"节点尚不支持发布：{node.type}")
        if set(node.field_permissions) - fields.keys():
            raise ValueError("节点权限引用不存在的字段")
        # BPMS-ACTIVATE-20261201: directory pickers remain admin-only. Reject unsupported
        # approval edits at publication rather than broadening lookup access for approvers.
        if node.type in {"approval", "simulated_signature"}:
            for key, permission in node.field_permissions.items():
                if permission != "edit":
                    continue
                field = fields[key]
                if definition.adapter != "generic" or node.type == "simulated_signature":
                    raise ValueError("人事申请审批阶段不支持修改业务字段，请使用只读或隐藏权限")
                if field.readonly or field.type in {"person", "department", "position", "legal_entity", "employment", "agreement", "contract", "employee_type"}:
                    raise ValueError(f"{field.label}在审批阶段仅支持只读或隐藏权限")
        if node.type in {"approval", "simulated_signature", "cc"} and node.assignee_kind == "fixed" and not node.assignee_ids:
            raise ValueError("固定审批人/抄送人不能为空")
        edges = outgoing[node.id]
        if node.type == "condition":
            if len(edges) < 2 or sum(edge.is_default for edge in edges) != 1:
                raise ValueError("条件分支需要至少两条线及唯一默认分支")
            if any((edge.is_default and edge.condition is not None) or (not edge.is_default and edge.condition is None) for edge in edges):
                raise ValueError("默认分支不能有条件，其余分支必须有条件")
        elif node.type != "end" and (len(edges) != 1 or edges[0].condition is not None):
            raise ValueError("非条件节点只能有一条无条件出线")
    visited, active = set(), set()
    def visit(key):
        if key in active:
            raise ValueError("首版不支持循环")
        if key in visited:
            return
        active.add(key)
        for edge in outgoing[key]:
            visit(edge.target)
        active.remove(key)
        visited.add(key)
    visit(starts[0])
    if visited != nodes.keys():
        raise ValueError("存在不可达节点")
    # BPMS-SCENARIOS-20261201: every successful contract path must include simulated signing.
    if definition.adapter in {"contract_signing", "contract_renewal", "recruitment_request"}:
        # ATS: 即使自定义了条件分支，所有路径也必须经人工审批。
        required_node = "approval" if definition.adapter == "recruitment_request" else "simulated_signature"
        unsigned = [starts[0]]
        seen = set()
        while unsigned:
            key = unsigned.pop()
            if key in seen or nodes[key].type == required_node:
                continue
            seen.add(key)
            if key == ends[0]:
                if required_node == "approval":
                    raise ValueError("招聘需求每条完成路径都必须经过审批节点")
                raise ValueError("合同流程的每条完成路径都必须经过模拟电子签节点")
            unsigned.extend(edge.target for edge in outgoing[key])


def validate_values(definition: BPMSDefinition, values: dict, *, previous=None, permissions=None, trusted_values=None, server_defaults=None) -> dict:
    approval_mode = permissions is not None
    previous, permissions, trusted_values = previous or {}, permissions or {}, trusted_values or {}
    fields = {field.key: field for field in definition.fields}
    if set(values) - fields.keys():
        raise ValueError("提交包含未定义字段")
    result = {}
    server_defaults = server_defaults or {}
    for field in definition.fields:
        key = field.key
        permission = permissions.get(key, "readonly" if approval_mode else "edit")
        visible = permission != "hidden" and matches(field.visible_when, result)
        readonly = field.readonly or permission == "readonly"
        if not visible or readonly:
            canonical = trusted_values.get(key, previous.get(key, server_defaults.get(key) if visible else None))
            if key in values and (not visible or values[key] != canonical or type(values[key]) is not type(canonical)):
                raise ValueError(f"{field.label}不允许修改")
            if canonical is not None:
                result[key] = canonical
            continue
        value = values.get(key, previous.get(key, server_defaults.get(key)))
        if value is None or value == "" or value == []:
            if field.required:
                raise ValueError(f"{field.label}为必填项")
            continue
        if field.type == "number":
            try:
                finite = type(value) in {int, float} and math.isfinite(value)
            except OverflowError:
                finite = False
            if not finite:
                raise ValueError(f"{field.label}必须是有限数值")
            if (field.minimum is not None and value < field.minimum) or (field.maximum is not None and value > field.maximum):
                raise ValueError(f"{field.label}超出数值范围")
        elif field.type == "switch":
            if type(value) is not bool:
                raise ValueError(f"{field.label}必须是布尔值")
        elif field.type == "multiselect":
            allowed = {option.value for option in field.options}
            if not isinstance(value, list) or any(not isinstance(item, str) or item not in allowed for item in value) or len(set(value)) != len(value):
                raise ValueError(f"{field.label}包含无效选项")
        else:
            if not isinstance(value, str) or len(value) > 10000:
                raise ValueError(f"{field.label}必须是有效文本")
            if field.type == "date":
                try:
                    parsed = date.fromisoformat(value)
                    if parsed.isoformat() != value:
                        raise ValueError()
                except ValueError:
                    raise ValueError(f"{field.label}日期格式无效") from None
            if field.type in {"attachment", "person", "department", "position", "legal_entity", "dictionary", "employment", "agreement", "contract"}:
                try:
                    UUID(value)
                except ValueError:
                    raise ValueError(f"{field.label}必须是有效引用ID") from None
            if field.type == "select" and value not in {option.value for option in field.options}:
                raise ValueError(f"{field.label}选项无效")
            if (field.min_length is not None and len(value) < field.min_length) or (field.max_length is not None and len(value) > field.max_length):
                raise ValueError(f"{field.label}长度不符合要求")
        result[key] = value
    return result
