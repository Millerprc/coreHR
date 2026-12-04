// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-20261201: accessible native sorting, with button alternatives for keyboard/touch users.
import { Button, Card, Checkbox, Col, Empty, Form, Input, InputNumber, Row, Select, Space, Typography } from "antd"
import { useState } from "react"
import type { BPMSDefinition, FormField } from "./generated"
import { ConditionEditor } from "./ConditionEditor"
import { fieldLabels, moveItem, newField, renameField } from "./designer"

export function FormDesigner({ value, onChange }: { value: BPMSDefinition; onChange: (value: BPMSDefinition) => void }) {
  const [selected, setSelected] = useState<string | null>(null)
  const [drag, setDrag] = useState<number | null>(null)
  const field = value.fields.find(item => item.key === selected)
  const update = (patch: Partial<FormField>) => {
    if (!field) return
    onChange({ ...value, fields: value.fields.map(item => item.key === field.key ? { ...item, ...patch } : item) })
  }
  return <Row gutter={[16, 16]}>
    <Col xs={24} lg={5}><Card title="字段组件"><Space orientation="vertical">
      {/* BPMS-ACTIVATE-20261201: do not offer controls that the publication validator intentionally blocks. */}
      {(Object.keys(fieldLabels) as FormField["type"][]).filter(type=>type!=="attachment" && type!=="dictionary").map(type => <Button key={type} onClick={() => { const next = newField(type); onChange({ ...value, fields: [...value.fields, next] }); setSelected(next.key) }}>{fieldLabels[type]}</Button>)}
      <Button onClick={() => onChange({ ...value, groups: [...value.groups, { id: `group_${value.groups.length + 1}`, label: `分组 ${value.groups.length + 1}`, columns: 2 }] })}>添加分组</Button>
    </Space></Card></Col>
    <Col xs={24} lg={10}><Card title="表单布局" extra={<Typography.Text type="secondary">拖拽排序或使用上移/下移</Typography.Text>}>
      {!value.fields.length && <Empty description="点击左侧组件添加字段" />}
      <Row gutter={[8, 8]}>{value.fields.map((item, index) => <Col span={item.span === 1 ? 12 : 24} key={item.key}>
        <div draggable onDragStart={() => setDrag(index)} onDragEnd={() => setDrag(null)} onDragOver={e => e.preventDefault()} onDrop={e => { e.preventDefault(); if (drag !== null) onChange({ ...value, fields: moveItem(value.fields, drag, index) }); setDrag(null) }}>
          <Card size="small" style={{ borderColor: selected === item.key ? "#1677ff" : undefined }}>
            <Button type="text" onClick={() => setSelected(item.key)}>{item.required ? "* " : ""}{item.label} · {fieldLabels[item.type]}</Button>
            <Space wrap><Button size="small" disabled={index === 0} onClick={() => onChange({ ...value, fields: moveItem(value.fields, index, index - 1) })}>上移</Button><Button size="small" disabled={index === value.fields.length - 1} onClick={() => onChange({ ...value, fields: moveItem(value.fields, index, index + 1) })}>下移</Button>
              <Button danger size="small" onClick={() => { onChange({ ...value, fields: value.fields.filter(f => f.key !== item.key) }); setSelected(null) }}>删除</Button></Space>
          </Card>
        </div>
      </Col>)}</Row>
    </Card></Col>
    <Col xs={24} lg={9}><Card title="字段属性">{!field ? <Empty description="选择字段配置属性" /> : <Form layout="vertical">
      <Form.Item label="字段标识" extra="英文字母开头，仅字母数字下划线；动态负责人/HRG 使用 person_id 员工字段。"><Input value={field.key} onChange={e=>{const next=renameField(value,field.key,e.target.value);if(next!==value){onChange(next);setSelected(e.target.value)}}}/></Form.Item>
      <Form.Item label="显示名称"><Input value={field.label} onChange={e => update({ label: e.target.value })} /></Form.Item>
      <Form.Item label="分组"><Select allowClear value={field.group ?? undefined} options={value.groups.map(g => ({ value: g.id, label: g.label }))} onChange={group => update({ group: group ?? null })} /></Form.Item>
      <Form.Item label="列宽"><Select value={field.span} options={[{ value: 1, label: "半行（双列）" }, { value: 2, label: "整行（单列）" }]} onChange={span => update({ span })} /></Form.Item>
      <Space wrap><Checkbox checked={field.required} onChange={e => update({ required: e.target.checked })}>必填</Checkbox><Checkbox checked={field.readonly} onChange={e => update({ readonly: e.target.checked })}>只读</Checkbox></Space>
      {(["text", "textarea"] as string[]).includes(field.type) && <Space wrap><Form.Item label="最小长度"><InputNumber min={0} value={field.min_length} onChange={min_length => update({ min_length })} /></Form.Item><Form.Item label="最大长度"><InputNumber min={0} value={field.max_length} onChange={max_length => update({ max_length })} /></Form.Item></Space>}
      {field.type === "number" && <Space wrap><Form.Item label="最小值"><InputNumber value={field.minimum} onChange={minimum => update({ minimum })} /></Form.Item><Form.Item label="最大值"><InputNumber value={field.maximum} onChange={maximum => update({ maximum })} /></Form.Item></Space>}
      {(["select", "multiselect"] as string[]).includes(field.type) && <Form.Item label="选项（每行一个，显示值相同）"><Input.TextArea value={field.options.map(o => o.value).join("\n")} onChange={e => update({ options: e.target.value.split("\n").map(value => ({ label: value, value })) })} /></Form.Item>}
      <Form.Item label="条件显示"><ConditionEditor value={field.visible_when} fields={value.fields.slice(0,value.fields.findIndex(f=>f.key===field.key))} onChange={visible_when => update({ visible_when })} /></Form.Item>
      <Typography.Paragraph type="secondary">隐藏字段不提交、不执行必填校验；只读值由服务端验证，不能用于绕过必填规则。</Typography.Paragraph>
    </Form>}</Card></Col>
  </Row>
}
