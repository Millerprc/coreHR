// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// PEOPLE-RESUME-20261201: 单类经历一级展示；敏感文字保持脱敏及按原因查看明文。
import { businessDate } from "../../../shared/businessDate"
import { Alert, Button, Form, Input, Modal, Space, Typography } from "antd"
import { useEffect, useRef, useState } from "react"
import { apiRequest } from "../../client"
import { DataTable } from "../../components/DataTable"
import { workforceApi } from "./api"

import { configs, type Field, type Kind } from "./resumeFieldConfig"
interface ResumeRow { id: string; effective_from: string; effective_to: string | null; [field: string]: string | null }
export function ResumeExperiencePanel({ token, personId, canAdmin, kind }: { token: string; personId: string; canAdmin: boolean; kind: Kind }) {
  const config = configs[kind]
  const [rows, setRows] = useState<ResumeRow[]>([])
  const [refresh, setRefresh] = useState(0)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string>()
  const [mode, setMode] = useState<"create" | "correct" | "expire" | "reveal">()
  const [target, setTarget] = useState<ResumeRow>()
  const [field, setField] = useState<Field>()
  const [plain, setPlain] = useState<string>()
  const [form] = Form.useForm()
  const alive = useRef(true)
  useEffect(() => { alive.current = true; return () => { alive.current = false } }, [])
  useEffect(() => {
    let active = true
    setRows([]); setLoading(true); setError(undefined)
    void apiRequest<ResumeRow[]>(`/api/v1/workforce/persons/${personId}/${config.resource}`, token)
      .then((items) => { if (active) setRows(items) })
      .catch((caught: unknown) => { if (active) setError(caught instanceof Error ? caught.message : "经历加载失败") })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [token, personId, config.resource, refresh])
  function open(next: typeof mode, row?: ResumeRow, nextField?: Field) {
    form.resetFields(); setError(undefined); setPlain(undefined); setTarget(row); setField(nextField); setMode(next)
    if (next === "correct" && row) form.setFieldsValue(Object.fromEntries([config.start, config.end, ...config.fields.filter((item) => !item.masked).map((item) => item.code)].map((code) => [code, row[code]])))
  }
  async function save(values: Record<string, unknown>) {
    if (!canAdmin || !mode) return
    setSaving(true); setError(undefined)
    try {
      if (mode === "reveal" && target && field) {
        const response = await workforceApi.revealSensitiveValue(token, personId, config.recordType, target.id, field.code, String(values.reason))
        if (alive.current) setPlain(response.value)
        return
      }
      if (mode === "expire" && target) await workforceApi.expireSensitiveRecord(token, personId, config.recordType, target.id, String(values.effective_to), String(values.reason))
      else if (mode === "create") await apiRequest(`/api/v1/workforce/persons/${personId}/${config.resource}`, token, { method: "POST", body: { ...values, [config.end]: values[config.end] || null, effective_from: businessDate(), change_reason: `新增${config.title}` } })
      else if (target) {
        const changes: Record<string, unknown> = {}
        for (const item of config.fields) {
          const value = values[item.code]
          // 脱敏字段未输入即不改，绝不把掩码发回服务端。
          if (value !== undefined && value !== "" && (item.masked || value !== target[item.code])) changes[item.code] = value
        }
        for (const code of [config.start, config.end]) if (values[code] !== undefined && (values[code] || null) !== target[code]) changes[code] = values[code] || null
        if (!Object.keys(changes).length) throw new Error("请至少修改一项经历内容")
        await workforceApi.updateSensitiveRecord(token, personId, config.resource, target.id, { ...changes, change_reason: values.reason })
      }
      if (alive.current) { setMode(undefined); setRefresh((value) => value + 1) }
    } catch (caught) { if (alive.current) setError(caught instanceof Error ? caught.message : "经历保存失败") }
    finally { if (alive.current) setSaving(false) }
  }
  return <Space orientation="vertical" style={{ width: "100%" }}>
    {error && !mode && <Alert type="error" title={error} />}
    {canAdmin && <Button type="primary" onClick={() => open("create")}>新增{config.title}</Button>}
    <DataTable<ResumeRow> rowKey="id" loading={loading} dataSource={rows} emptyText={`暂无${config.title}`} scroll={{ x: 950 }} columns={[
      ...config.fields.map((item) => ({ title: item.label, key: item.code, render: (_: unknown, row: ResumeRow) => <Space wrap><span>{row[item.masked ? `masked_${item.code}` : item.code] || "—"}</span>{item.masked && canAdmin && row[`masked_${item.code}`] && <Button type="link" size="small" onClick={() => open("reveal", row, item)}>查看明文</Button>}</Space> })),
      { title: "时间", render: (_, row) => `${row[config.start]} 至 ${row[config.end] || "至今"}` },
      { title: "状态", render: (_, row) => row.effective_to && row.effective_to < businessDate() ? "已失效" : row.effective_to ? "已安排失效" : "有效" },
      { title: "维护", render: (_, row) => canAdmin && <Space><Button type="link" size="small" onClick={() => open("correct", row)}>更正</Button><Button type="link" size="small" danger disabled={Boolean(row.effective_to)} onClick={() => open("expire", row)}>失效</Button></Space> },
    ]} />
    <Modal width={720} destroyOnHidden open={Boolean(mode)} title={mode === "reveal" ? `查看${field?.label}` : `${mode === "create" ? "新增" : mode === "correct" ? "更正" : "失效"}${config.title}`} confirmLoading={saving} keyboard={!saving} closable={!saving} mask={{ closable: !saving }} cancelButtonProps={{ disabled: saving }} onCancel={() => { if (!saving) { setMode(undefined); setPlain(undefined) } }} okText={plain !== undefined ? "关闭" : "确认"} onOk={() => plain !== undefined ? (setMode(undefined), setPlain(undefined)) : form.submit()}>
      {error && <Alert type="error" title={error} />}
      {plain !== undefined ? <Typography.Paragraph style={{ whiteSpace: "pre-wrap" }}>{plain}</Typography.Paragraph> : <Form form={form} layout="vertical" onFinish={(values) => void save(values)}>
        {(mode === "create" || mode === "correct") && <>
          {config.fields.filter((item) => !item.long).map((item) => <Form.Item key={item.code} label={item.label} name={item.code} extra={mode === "correct" && item.masked ? "不修改时留空" : item.code === "education_level_code" ? "学历选项待补充，暂沿用学历代码输入" : undefined} rules={[{ required: mode === "create", whitespace: true }, { max: item.max }]}><Input maxLength={item.max} /></Form.Item>)}
          <Form.Item label="开始日期" name={config.start} rules={[{ required: true }]}><Input type="date" /></Form.Item>
          <Form.Item label="结束日期（至今留空）" name={config.end} dependencies={[config.start]} rules={[({ getFieldValue }) => ({ validator: (_, value) => value && value < getFieldValue(config.start) ? Promise.reject(new Error("结束日期不能早于开始日期")) : Promise.resolve() })]}><Input type="date" /></Form.Item>
          {config.fields.filter((item) => item.long).map((item) => <Form.Item key={item.code} label={item.label} name={item.code} extra={mode === "correct" ? "不修改时留空" : undefined} rules={[{ required: mode === "create", whitespace: true }, { max: 3000 }]}><Input.TextArea rows={6} maxLength={3000} showCount /></Form.Item>)}
        </>}
        {mode === "expire" && <><Alert type="info" title="仅失效，不物理删除经历" /><Form.Item label="失效日期" name="effective_to" rules={[{ required: true }]}><Input type="date" /></Form.Item></>}
        {mode !== "create" && <Form.Item label={mode === "reveal" ? "查看原因" : "操作原因"} name="reason" rules={[{ required: true, whitespace: true }]}><Input.TextArea maxLength={500} /></Form.Item>}
      </Form>}
    </Modal>
  </Space>
}
