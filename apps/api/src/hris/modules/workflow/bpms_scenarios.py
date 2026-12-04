# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-SCENARIOS-20261201: HR composition catalog, outside the reusable BPMS core."""
from hris.modules.bpms.schemas import BPMSDefinition, FormField, FlowNode, FlowEdge, Condition, ConditionRule, FieldOption


def field(key: str, label: str, kind: str = "text", required: bool = True, **kwargs) -> FormField:
    return FormField(key=key, label=label, type=kind, required=required, **kwargs)


PERSON = field("person_id", "员工／自然人", "person")
DATE = field("effective_date", "生效日期", "date")
REASON = field("reason", "申请原因", "textarea")
EMPLOYMENT = field("employment_id", "雇佣关系", "employment")
ORG = field("organization_id", "任职部门", "department")
JOB = field("job_id", "职位", "position")
END = field("effective_to", "结束日期（留空为长期）", "date", False)
TYPE = field("employee_type_code", "目标员工类型", "employee_type")
LEGAL = field("contract_legal_entity_id", "劳动合同法人", "legal_entity")
LEGAL_OPTIONS = [field(key, label, "legal_entity", False) for key, label in [
    ("payroll_legal_entity_id", "发薪法人（默认同合同法人）"),
    ("social_insurance_legal_entity_id", "社保法人（默认同合同法人）"),
    ("tax_legal_entity_id", "个税法人（默认同合同法人）"),
]]


def conversion_fields() -> list[FormField]:
    fields = [PERSON, field("source_relation_type", "原用工关系类型", "select", options=[
        FieldOption(label="雇佣关系", value="employment"), FieldOption(label="协议关系", value="agreement"),
    ])]
    for key, kind, value, label in [("employment_id", "employment", "employment", "原雇佣关系"),
                                  ("agreement_relationship_id", "agreement", "agreement", "原协议关系")]:
        fields.append(field(key, label, kind, visible_when=Condition(rules=[ConditionRule(field="source_relation_type", operator="eq", value=value)])))
    return [*fields, TYPE, ORG, JOB, LEGAL, *LEGAL_OPTIONS, DATE,
            field("probation_end_date", "新关系试用期结束日", "date", False), REASON]


SCENARIOS = {
    "recruitment_request": ("招聘需求审批", "recruitment", "从招聘需求发起，表单带入需求单内容。批准后由 HR 单独发布。", [
        field("request_number", "需求编号"), ORG, JOB, field("position_title", "招聘职位名称"),
        field("requested_count", "招聘人数", "number"), field("recruitment_type_code", "招聘类型编码"),
        field("valid_from", "有效开始日", "date"), field("valid_to", "截止日期", "date"),
        field("jd", "职位描述", "textarea"), field("salary_min", "薪酬下限", "number"),
        field("salary_max", "薪酬上限", "number"), field("currency", "币种"), field("salary_period", "薪酬周期"), REASON,
    ]),
    "generic": ("通用申请", "platform", "只记录申请和审批，不自动变更人事、考勤或薪酬。", [field("reason", "申请说明", "textarea")]),
    "preboarding": ("预入职", "lifecycle", "批准后建立待入职关系与计划主任职；需先维护自然人及已核验证件。到岗另行确认。", [PERSON, TYPE, field("planned_start_date", "计划入职日期", "date"), ORG, JOB, LEGAL, *LEGAL_OPTIONS, field("probation_end_date", "试用期结束日期", "date", False), REASON]),
    "onboarding": ("到岗确认", "lifecycle", "将所选待入职关系转为在职，记录实际到岗日期。", [PERSON, EMPLOYMENT, DATE, REASON]),
    "confirmation": ("转正", "lifecycle", "确认所选在职关系的试用期结束；不用于实习／外包转正式。", [PERSON, EMPLOYMENT, DATE, REASON]),
    "intern_conversion": ("实习生转正式", "lifecycle", "生效时结束原关系，同人同工号建立新的正式在职关系，保留历史。", conversion_fields()),
    "outsource_conversion": ("外包转正式", "lifecycle", "生效时结束选定的原协议或雇佣关系，再建立正式在职关系；保留自然人、工号与历史。", conversion_fields()),
    "transfer": ("调动", "lifecycle", "按生效日期关闭旧主任职、建立新主任职。", [PERSON, ORG, JOB, DATE, REASON]),
    "secondment": ("借调", "lifecycle", "保留主任职，按生效日期新增借调任职。", [PERSON, EMPLOYMENT, ORG, JOB, DATE, END, REASON]),
    "concurrent_assignment": ("兼岗", "lifecycle", "保留主任职，新增独立兼岗关系。", [PERSON, EMPLOYMENT, ORG, JOB, DATE, END, REASON]),
    "termination": ("离职", "lifecycle", "按生效日期结束选定雇佣关系；不强制要求离职交接完成。", [PERSON, EMPLOYMENT, DATE, field("end_reason_code", "离职原因代码"), REASON]),
    "handover": ("离职交接", "lifecycle", "独立确认交接清单，每行一项；最终办理人通过即确认整体交接，不修改离职日期或状态。", [PERSON, EMPLOYMENT, field("handover_items", "交接清单（每行一项）", "textarea"), field("handover_notes", "交接说明", "textarea", False), DATE, REASON]),
    "contract_signing": ("合同／协议签订", "lifecycle", "必须经过模拟电子签；保留模拟签署记录，最终通过后按生效日期建立合同，不接真实电子签。", [PERSON, field("employment_id", "关联雇佣关系（二选一）", "employment", False), field("agreement_relationship_id", "关联协议关系（二选一）", "agreement", False), field("contract_type_code", "合同／协议类型代码"), field("contract_number", "合同／协议编号"), field("legal_entity_id", "签订法人", "legal_entity"), DATE, END, REASON]),
    "contract_renewal": ("合同续签", "lifecycle", "选择原合同，经模拟电子签后按生效日期续签，保留前后版本关联。", [PERSON, field("contract_id", "原合同", "contract"), field("contract_number", "新合同编号"), field("legal_entity_id", "签订法人", "legal_entity"), DATE, END, REASON]),
}


def scenario_catalog() -> list[dict]:
    items = []
    for code, (name, domain, description, fields) in SCENARIOS.items():
        nodes = [FlowNode(id="start", label="开始", type="start"), FlowNode(id="approval", label="审批", type="approval")]
        if code in {"contract_signing", "contract_renewal"}:
            nodes.append(FlowNode(id="signature", label="模拟电子签（非真实签署）", type="simulated_signature"))
        nodes.append(FlowNode(id="end", label="结束", type="end"))
        definition = BPMSDefinition(code="NEW_" + code.upper(), name=name, adapter=code, fields=fields,
                                    nodes=nodes, edges=[FlowEdge(source=a.id, target=b.id) for a, b in zip(nodes, nodes[1:])])
        items.append({"code": code, "name": name, "domain": domain, "description": description,
                      "definition": definition.model_dump(mode="json")})
    return items


def validate_scenario_definition(definition: BPMSDefinition) -> None:
    """A configurable form cannot remove, hide or change the types of business inputs."""
    if definition.adapter == "generic":
        return
    canonical = {field.key: field for field in SCENARIOS[definition.adapter][3]}
    actual = {field.key: field for field in definition.fields}
    if not any(node.type == "approval" for node in definition.nodes):
        raise ValueError("业务流程必须配置审批节点")
    for key, expected in canonical.items():
        found = actual.get(key)
        if found is None and not expected.required:
            continue
        compatible_type = found is not None and (found.type == expected.type or (key == "reason" and found.type in {"text", "textarea"}))
        if not compatible_type or found.readonly or (expected.required and not found.required):
            raise ValueError(f"场景标准字段 {expected.label} 缺失或配置不正确")
        if found.visible_when != expected.visible_when:
            raise ValueError(f"场景标准字段 {expected.label} 的显示条件不能改变")
