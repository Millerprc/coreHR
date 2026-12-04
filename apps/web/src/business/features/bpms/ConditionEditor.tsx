// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-20261201: bounded structured conditions, without expressions or external sources.
import { Button, Input, InputNumber, Select, Space, Switch } from "antd"
import type { Condition, FormField } from "./generated"

export function ConditionEditor({ value, fields, onChange }: { value: Condition | null; fields: FormField[]; onChange: (value: Condition | null) => void }) {
  const initialValue = (key?: string) => fields.find(f=>f.key===key)?.type === "number" ? 0 : fields.find(f=>f.key===key)?.type === "switch" ? false : ""
  return <Space orientation="vertical" style={{ width: "100%" }}>
    <Switch disabled={!fields.length} checked={value !== null} checkedChildren="启用条件" unCheckedChildren="始终" onChange={enabled => onChange(enabled ? { mode: "all", rules: [{ field: fields[0]?.key ?? "", operator: "eq", value: initialValue(fields[0]?.key) }] } : null)} />
    {value && <>
      <Select aria-label="条件匹配方式" value={value.mode} options={[{ value: "all", label: "全部满足" }, { value: "any", label: "任一满足" }]} onChange={mode => onChange({ ...value, mode })} />
      {value.rules.map((rule, index) => {
        const update = (patch: Partial<typeof rule>) => onChange({ ...value, rules: value.rules.map((r, i) => i === index ? { ...r, ...patch } : r) })
        const numeric = fields.find(f => f.key === rule.field)?.type === "number"
        const boolean = fields.find(f => f.key === rule.field)?.type === "switch"
        return <Space wrap key={index}>
          <Select aria-label="条件字段" style={{ width: 150 }} value={rule.field} options={fields.filter(f=>!["attachment","multiselect"].includes(f.type)).map(f => ({ value: f.key, label: f.label }))} onChange={field => update({ field, operator:"eq", value: initialValue(field) })} />
          <Select aria-label="条件运算符" value={rule.operator} style={{ width: 120 }} options={[{value:"eq",label:"等于"},{value:"ne",label:"不等于"},...(numeric?[{value:"gt",label:"大于"},{value:"gte",label:"大于等于"},{value:"lt",label:"小于"},{value:"lte",label:"小于等于"}]:[]),{value:"exists",label:"有值"}]} onChange={operator => update({ operator, value: operator === "exists" ? null : initialValue(rule.field) })} />
          {rule.operator !== "exists" && (numeric ? <InputNumber aria-label="比较值" value={typeof rule.value === "number" ? rule.value : null} onChange={next => update({ value: next })} /> : boolean ? <Switch aria-label="比较值" checked={rule.value===true} checkedChildren="是" unCheckedChildren="否" onChange={next=>update({value:next})}/> : <Input aria-label="比较值" value={String(rule.value ?? "")} onChange={e => update({ value: e.target.value })} />)}
          <Button danger disabled={value.rules.length === 1} onClick={() => onChange({ ...value, rules: value.rules.filter((_, i) => i !== index) })}>删除条件</Button>
        </Space>
      })}
      <Button disabled={value.rules.length >= 20 || !fields.length} onClick={() => onChange({ ...value, rules: [...value.rules, { field: fields[0]?.key ?? "", operator: "eq", value: initialValue(fields[0]?.key) }] })}>添加条件</Button>
    </>}
  </Space>
}
