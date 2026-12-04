// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { Alert, Button, Form, Input, Popconfirm, Space, Typography } from "antd"
import { useEffect, useState } from "react"

import { workforceApi } from "./api"
import type { PersonContact } from "./types"

export const fieldLabels = { personal_phone: "个人手机号", personal_email: "个人邮箱" } as const
type FieldKind = keyof typeof fieldLabels

// 员工个人联系方式是固定字段；旧数据可能不是主记录，不能把历史、未来或不确定的值当作当前值。
export function selectContact(contacts: readonly PersonContact[], kind: FieldKind, day: string) {
  const active = contacts.filter(r => r.contact_type === kind && r.effective_from <= day && (!r.effective_to || r.effective_to >= day))
  const primary = active.filter(r => r.is_primary)
  const choices = primary.length ? primary : active
  return { record: choices.length === 1 ? choices[0] : undefined, ambiguous: choices.length > 1 }
}

interface Props {
  kind: FieldKind
  record?: PersonContact
  ambiguous: boolean
  token: string
  personId: string
  editable: boolean
  reveal: boolean
  refresh: () => Promise<void>
}

export function FixedContactField({kind, record, ambiguous, token, personId, editable, reveal, refresh}: Props) {
  const label = fieldLabels[kind]
  const id = record?.id
  const [plain, setPlain] = useState<string>()
  const [failedRead, setFailedRead] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [draft, setDraft] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState("")

  useEffect(() => {
    let active = true
    if (id && reveal) {
      workforceApi.revealSensitiveValue(token, personId, "contact", id, "contact_value", "员工档案基础信息页展示")
        .then(r => { if (active) setPlain(r.value) })
        .catch(() => { if (active) setFailedRead(true) })
    }
    return () => { active = false }
  }, [token, personId, id, reveal, attempt])

  async function save(value: string | null) {
    setSaving(true); setError("")
    try {
      await workforceApi.setPersonalContact(token, personId, kind, value, id ?? null)
      setDraft(null)
      await refresh()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "保存失败，请重试")
    } finally { setSaving(false) }
  }

  const value = draft?.trim() ?? ""
  const clearing = !!id && draft !== null && !value
  const invalid = !!value && (value.includes("*") || (kind === "personal_email"
    ? !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)
    : !/^\+?[\d ()-]+$/.test(value) || !/^\d{7,15}$/.test(value.replace(/\D/g,""))))
  const clearButton = <Popconfirm title={`确认清空${label}？`}
    description={kind === "personal_phone" ? "清空后，该手机号将不再用于员工演示登录。操作会留痕。" : "该邮箱将不再作为当前联系方式。操作会留痕。"}
    okText="确认清空" cancelText="取消" onConfirm={() => save(null)}>
    <Button size="small" type="link" danger disabled={saving} aria-label={`清空${label}`}>清空</Button>
  </Popconfirm>
  return <Form.Item label={label}>
    {ambiguous ? <Typography.Text type="warning">有多条有效记录，无法确定唯一值，请先核对资料。</Typography.Text>
      : <Space wrap>
        {editable && (!id || draft !== null) ? <Input aria-label={label} type={kind === "personal_email" ? "email" : "tel"}
          autoComplete="off" placeholder={`填写${label}`} value={draft ?? ""} disabled={saving} maxLength={320}
          onChange={e => { setDraft(e.target.value); setError("") }} /> :
          <Typography.Text>{!record ? "未填写" : !reveal ? record.masked_contact_value : plain ?? (failedRead ? "未能读取" : "读取中…")}</Typography.Text>}
        {failedRead && draft === null && <Button size="small" type="link" onClick={() => {setFailedRead(false); setAttempt(n => n+1)}}>重试</Button>}
        {editable && id && draft === null && <Button size="small" type="link" aria-label={`编辑${label}`}
          onClick={() => { setDraft(plain ?? ""); setError("") }}>编辑</Button>}
        {editable && draft !== null && !clearing && <Button size="small" aria-label={`保存${label}`} disabled={!value || invalid || value === plain}
          loading={saving} onClick={() => save(value)}>保存</Button>}
        {editable && id && (draft === null || clearing) && clearButton}
        {editable && draft !== null && <Button size="small" type="link" disabled={saving}
          onClick={() => {setDraft(null); setError("")}}>取消</Button>}
      </Space>}
    {invalid && <div role="alert">{value.includes("*") ? "请填写完整值，不要填写掩码。" : kind === "personal_email" ? "请填写有效的个人邮箱。" : "请填写包含 7 至 15 位数字的电话，可带国家区号。"}</div>}
    {error && <Alert type="error" message={error} showIcon />}
  </Form.Item>
}
