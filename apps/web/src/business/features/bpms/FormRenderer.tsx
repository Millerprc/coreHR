// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-20261201: preview and submission share one renderer; hidden inputs never submit.
import { Alert, Checkbox, Col, Form, Input, InputNumber, Row, Select, Typography } from "antd"
import type { BPMSDefinition } from "./generated"
import { matches, normalizeValues } from "./designer"
import { DirectorySelect } from "./DirectorySelect"
import { apiRequest } from "../../client"
import { useEffect, useRef, useState } from "react"

export function FormRenderer({ token, definition, values, onChange, permissions = {}, disabled = false, labels = {} }: { token: string; definition: BPMSDefinition; values: Record<string, unknown>; onChange: (values: Record<string,unknown>) => void; permissions?: Record<string,string>; disabled?: boolean; labels?:Record<string,string> }) {
  const snapshotRequest = useRef(0)
  useEffect(()=>()=>{snapshotRequest.current+=1},[])
  const liveValues = useRef(values)
  liveValues.current = values
  const [snapshotError, setSnapshotError] = useState<string | null>(null)
  const set = (key: string, value: unknown) => {
    const next = normalizeValues({ ...values, [key]: value })
    // BPMS-SCENARIOS-20261201: changing a person cannot retain another person's relations or snapshot.
    if (definition.fields.some(field=>field.key===key && field.type==="person")) {
      for (const field of definition.fields) if (["employment","agreement","contract"].includes(field.type) || ["current_organization","current_position"].includes(field.key)) delete next[field.key]
    }
    for (const field of definition.fields) if (permissions[field.key] === "hidden" || !matches(field.visible_when, next)) delete next[field.key]
    onChange(next)
  }
  return <Form layout="vertical">{snapshotError && <Alert type="error" title={snapshotError}/>}<Row gutter={16}>{definition.fields.map(field => {
    if (permissions[field.key] === "hidden" || !matches(field.visible_when, values)) return null
    const readonly = disabled || field.readonly || permissions[field.key] === "readonly"
    const current = values[field.key]
    let input
    switch (field.type) {
      case "number": input = <InputNumber disabled={readonly} value={typeof current === "number" ? current : null} min={field.minimum ?? undefined} max={field.maximum ?? undefined} onChange={v => set(field.key, v)} style={{width:"100%"}} />; break
      case "switch": input = <Checkbox disabled={readonly} checked={current === true} onChange={e => set(field.key,e.target.checked)}>是</Checkbox>; break
      case "select": case "multiselect": input = <Select disabled={readonly} mode={field.type === "multiselect" ? "multiple" : undefined} options={field.options} value={current as string | string[] | undefined} onChange={v => set(field.key,v)} />; break
      case "textarea": input = <Input.TextArea disabled={readonly} value={String(current ?? "")} maxLength={field.max_length ?? undefined} onChange={e => set(field.key,e.target.value)} />; break
      case "attachment": input = <Alert type="warning" title="附件尚未接入安全存储，不能提交此字段" />; break
      case "dictionary": input = <Alert type="warning" title="基础资料选择器尚未开放，包含该字段不能发布" />; break
      case "person": case "department": case "position": case "legal_entity": case "employment": case "agreement": case "contract": case "employee_type": input = <DirectorySelect key={`${field.key}-${["employment","agreement","contract"].includes(field.type)?String(values.person_id??""):""}`} token={token} kind={field.type} personId={["employment","agreement","contract"].includes(field.type) && typeof values.person_id==="string"?values.person_id:undefined} label={labels[field.key]} value={typeof current === "string" ? current : undefined} disabled={readonly} onChange={v => {
        set(field.key,v)
        // BPMS-SCENARIOS-20261201: preboarding must work before a current employment exists.
        if(field.type === "person" && definition.fields.some(f=>f.readonly && ["current_organization","current_position"].includes(f.key))) {
          const request=++snapshotRequest.current
          if (!v) {setSnapshotError(null);return}
          apiRequest<{current_organization:string;current_position:string}>(`/api/v1/bpms/people/${encodeURIComponent(v)}/snapshot`,token)
            .then(result=>{if(request===snapshotRequest.current){const snapshot=Object.fromEntries(Object.entries(result).filter(([key])=>definition.fields.some(f=>f.key===key&&f.readonly)));onChange({...liveValues.current,[field.key]:v,...snapshot});setSnapshotError(null)}})
            .catch(e=>{if(request===snapshotRequest.current)setSnapshotError(e instanceof Error?e.message:"任职快照加载失败")})
        }
      }} />; break
      default: input = <Input type={field.type === "date" ? "date" : "text"} disabled={readonly} value={String(current ?? "")} maxLength={field.max_length ?? undefined} onChange={e => set(field.key,e.target.value)} />
    }
    return <Col xs={24} md={field.span === 1 ? 12 : 24} key={field.key}>{field.group && <Typography.Text type="secondary">{definition.groups.find(g => g.id === field.group)?.label}</Typography.Text>}<Form.Item label={field.label} required={field.required && !readonly}>{input}</Form.Item></Col>
  })}</Row></Form>
}
