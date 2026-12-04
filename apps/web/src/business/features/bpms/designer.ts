// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-20261201: definitions are generated from the backend schema; helpers never execute scripts.
import type { BPMSDefinition, FormField, FlowNode, Condition } from "./generated"

export const fieldLabels: Record<FormField["type"], string> = {
  text: "单行文本", textarea: "多行文本", number: "数字", date: "日期", select: "单选", multiselect: "多选",
  switch: "开关", attachment: "附件", person: "员工", department: "部门", position: "职位", legal_entity: "法人", dictionary: "基础资料",
  employment: "雇佣关系", agreement: "协议关系", contract: "合同", employee_type: "员工类型",
}
export const nodeLabels: Record<FlowNode["type"], string> = { start: "开始", approval: "审批", simulated_signature: "模拟签署", condition: "条件分支", cc: "抄送", end: "结束" }
// BPMS-ACTIVATE-20261201: directory access is admin-only; approval must not imply whole-directory access.
export function canEditApprovalField(adapter: BPMSDefinition["adapter"], field: FormField): boolean {
  if (field.readonly || ["person", "department", "position", "legal_entity", "employment", "agreement", "contract", "employee_type"].includes(field.type)) return false
  if (["current_organization", "current_position"].includes(field.key)) return false
  // BPMS-ACTIVATE-20261201: transfer binds all submitted values to its HR event; match server publication rules.
  // BPMS-SCENARIOS-20261201: business snapshots are immutable throughout approval, across all adapters.
  return adapter === "generic"
}
export function emptyDefinition(): BPMSDefinition {
  return { schema_version: 1, code: "", name: "", adapter: "generic", groups: [], fields: [], nodes: [newNode("start", "start"), newNode("end", "end")], edges: [{ source: "start", target: "end", condition: null, is_default: true }] }
}
export function newNode(type: FlowNode["type"], id: string = `node_${crypto.randomUUID().replaceAll("-", "")}`): FlowNode {
  return { id, label: nodeLabels[type], type, assignee_kind: "fixed", assignee_ids: [], sign_mode: "all", field_permissions: {}, position: null }
}
export function newField(type: FormField["type"]): FormField {
  return { key: `field_${crypto.randomUUID().replaceAll("-", "").slice(0, 10)}`, label: fieldLabels[type], type, required: false, readonly: false, group: null, span: 2, options: [], min_length: null, max_length: null, minimum: null, maximum: null, visible_when: null }
}
export function transferDefinition(): BPMSDefinition {
  const field = (key: string, label: string, type: FormField["type"], readonly = false): FormField => ({ ...newField(type), key, label, readonly, required: !readonly })
  return {
    ...emptyDefinition(), code: "transfer", name: "调岗申请", adapter: "transfer",
    fields: [field("person_id", "员工", "person"), field("current_organization", "原部门", "text", true), field("current_position", "原职位", "text", true), field("organization_id", "新部门", "department"), field("job_id", "新职位", "position"), field("effective_date", "生效日期", "date"), field("reason", "调岗原因", "textarea")],
    nodes: [newNode("start", "start"), { ...newNode("approval", "manager"), label: "部门负责人审批", assignee_kind: "department_head" }, { ...newNode("approval", "hrg"), label: "HRG 审批", assignee_kind: "hrg" }, newNode("end", "end")],
    edges: [{source:"start",target:"manager",condition:null,is_default:true},{source:"manager",target:"hrg",condition:null,is_default:true},{source:"hrg",target:"end",condition:null,is_default:true}],
  }
}
export function moveItem<T>(items: T[], from: number, to: number): T[] {
  if (from < 0 || to < 0 || from >= items.length || to >= items.length) return items
  const result = [...items]; const [item] = result.splice(from, 1); result.splice(to, 0, item); return result
}
export function renameField(definition: BPMSDefinition, from: string, to: string): BPMSDefinition {
  if (!/^[A-Za-z][A-Za-z0-9_]{0,79}$/.test(to) || definition.fields.some(f=>f.key===to && f.key!==from)) return definition
  const renameCondition = (condition: Condition | null) => condition ? {...condition,rules:condition.rules.map(rule=>({...rule,field:rule.field===from?to:rule.field}))} : null
  return {...definition,fields:definition.fields.map(field=>({...field,key:field.key===from?to:field.key,visible_when:renameCondition(field.visible_when)})),nodes:definition.nodes.map(node=>({...node,field_permissions:Object.fromEntries(Object.entries(node.field_permissions).map(([key,permission])=>[key===from?to:key,permission]))})),edges:definition.edges.map(edge=>({...edge,condition:renameCondition(edge.condition)}))}
}
export function normalizeValues(values:Record<string,unknown>):Record<string,unknown> {
  return Object.fromEntries(Object.entries(values).filter(([,value])=>value!==undefined&&value!==null&&value!==""&&!(Array.isArray(value)&&value.length===0)))
}
export function matches(condition: Condition | null, values: Record<string, unknown>): boolean {
  if (!condition) return true
  const results = condition.rules.map(rule => {
    const actual = values[rule.field], expected = rule.value
    if(rule.operator==="exists")return Object.hasOwn(values,rule.field)
    if(!Object.hasOwn(values,rule.field))return false
    const comparable=(a:unknown,b:unknown)=>(typeof a==="number"&&typeof b==="number")||(typeof a==="string"&&typeof b==="string")
    const compatible=Array.isArray(expected)?expected.filter(item=>item===actual||comparable(item,actual)):[]
    switch (rule.operator) {
      case "eq": return actual === expected
      case "ne": return comparable(actual,expected) && actual !== expected
      case "in": return compatible.length>0 && compatible.includes(actual as never)
      case "not_in": return compatible.length>0 && !compatible.includes(actual as never)
      case "gt": return typeof actual === "number" && typeof expected === "number" && actual > expected
      case "gte": return typeof actual === "number" && typeof expected === "number" && actual >= expected
      case "lt": return typeof actual === "number" && typeof expected === "number" && actual < expected
      case "lte": return typeof actual === "number" && typeof expected === "number" && actual <= expected
      default: return false
    }
  })
  return condition.mode === "all" ? results.every(Boolean) : results.some(Boolean)
}
