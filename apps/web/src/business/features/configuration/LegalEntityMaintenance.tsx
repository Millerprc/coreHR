// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// ORG-LEGAL-20261201: 在基础资料集中查看、新建和编辑法人主体，历史数据只读。
import { businessDate } from "../../../shared/businessDate"
import { Alert, Button, Form, Input, Modal, Space, Table, Tag, Typography } from "antd"
import { useCallback, useEffect, useRef, useState } from "react"
import { ApiClientError } from "../../client"
import { workforceApi } from "../workforce/api"
import type { LegalEntity } from "../workforce/types"

const PAGE_SIZE = 20
const fields = ["code", "name", "registered_name", "country_code", "registration_number", "effective_from", "effective_to"] as const
const normalize = (value: unknown) => value === "" || value === undefined ? null : value

export function LegalEntityMaintenance({ token }: { readonly token: string }) {
  // ORG-LEGAL-20261201: 切换账号时重建上下文，旧保存请求不得污染新账号的表单或列表。
  return <LegalEntityEditor key={token} token={token} />
}

function LegalEntityEditor({ token }: { readonly token: string }) {
  const [rows, setRows] = useState<readonly LegalEntity[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [editor, setEditor] = useState<{ entity?: LegalEntity } | null>(null)
  const [statusTarget, setStatusTarget] = useState<LegalEntity | null>(null)
  const requestSequence = useRef(0)
  const inFlight = useRef(false)
  const active = useRef(true)
  const [form] = Form.useForm()
  useEffect(() => {
    active.current = true
    return () => { active.current = false }
  }, [])
  // 业务时区由服务端配置，历史可编辑性由服务端判定，避免客户端日期误挡。
  const today = businessDate()

  const load = useCallback(async () => {
    const sequence = ++requestSequence.current
    setLoading(true)
    setError(null)
    try {
      const result = await workforceApi.legalEntities(token, PAGE_SIZE, (page - 1) * PAGE_SIZE)
      if (sequence !== requestSequence.current) return
      setRows(result.items)
      setTotal(result.total)
    } catch (caught) {
      if (sequence === requestSequence.current) setError(caught instanceof Error ? caught.message : "法人主体加载失败")
    } finally {
      if (sequence === requestSequence.current) setLoading(false)
    }
  }, [token, page])

  useEffect(() => {
    void load()
    return () => { requestSequence.current += 1 }
  }, [load])

  function open(entity?: LegalEntity) {
    if (inFlight.current || statusTarget) return
    setError(null)
    form.resetFields()
    form.setFieldsValue(entity ?? { country_code: "CN", effective_from: today })
    setEditor({ entity })
  }

  function close() {
    if (!inFlight.current) setEditor(null)
  }

  async function save(values: Record<string, unknown>) {
    if (!editor || inFlight.current) return
    const entity = editor.entity
    const body = Object.fromEntries(fields
      .filter((key) => !entity || normalize(values[key]) !== normalize(entity[key]))
      .map((key) => [key, normalize(values[key])]))
    if (entity && Object.keys(body).length === 0) { close(); return }
    inFlight.current = true
    setSaving(true)
    setError(null)
    try {
      if (entity) await workforceApi.updateLegalEntity(token, entity.id, body)
      else await workforceApi.createLegalEntity(token, body)
      if (!active.current) return
      setEditor(null)
      await load()
    } catch (caught) {
      if (!active.current) return
      setError(caught instanceof ApiClientError && caught.status === 409
        ? `保存失败：${caught.message}。历史记录不可编辑；请同时检查编号是否重复、主体是否已被引用。`
        : caught instanceof Error ? caught.message : "法人主体保存失败")
    } finally {
      if (active.current) {
        inFlight.current = false
        setSaving(false)
      }
    }
  }

  // ORG-LEGAL-STATUS-20261201: 独立确认启停，共用写锁并忽略旧账号的迟到响应。
  async function changeStatus() {
    if (!statusTarget || editor || inFlight.current) return
    inFlight.current = true
    setSaving(true)
    setError(null)
    try {
      await workforceApi.setLegalEntityStatus(token, statusTarget.id, statusTarget.status === "active" ? "inactive" : "active")
      if (!active.current) return
      setStatusTarget(null)
      await load()
    } catch (caught) {
      if (active.current) setError(caught instanceof Error ? caught.message : "法人主体状态更新失败")
    } finally {
      if (active.current) { inFlight.current = false; setSaving(false) }
    }
  }

  const actionBlocked = saving || editor !== null || statusTarget !== null
  function closeStatus() { if (!inFlight.current) { setStatusTarget(null); setError(null) } }

  return <section className="workspace-section" aria-label="法人主体基础资料">
    <div className="workspace-heading">
      <Typography.Title level={2}>法人主体</Typography.Title>
      <Button type="primary" disabled={actionBlocked} onClick={() => open()}>新建法人主体</Button>
    </div>
    <Alert type="info" showIcon title="管理状态与日期有效状态独立。禁用或已失效的主体不能新增关联，已有历史关联保留。历史主体基础资料不可编辑；已引用主体仅允许修改名称和注册名称。" />
    {error && !editor && !statusTarget && <Alert type="error" showIcon title={error} />}
    <Table<LegalEntity> rowKey="id" loading={loading} dataSource={[...rows]} scroll={{ x: 1100 }}
      pagination={{ current: page, pageSize: PAGE_SIZE, total, showSizeChanger: false, disabled: actionBlocked, onChange: setPage }}
      columns={[
        { title: "法人编号", dataIndex: "code" },
        { title: "法人名称", dataIndex: "name" },
        { title: "注册名称", dataIndex: "registered_name", render: (value) => value || "—" },
        { title: "国家/地区", dataIndex: "country_code" },
        { title: "注册号", dataIndex: "registration_number", render: (value) => value || "—" },
        { title: "管理状态", dataIndex: "status", render: (value) => <Tag color={value === "active" ? "green" : "default"}>{value === "active" ? "启用" : value === "inactive" ? "禁用" : "待确认"}</Tag> },
        { title: "有效状态", dataIndex: "effective_status", render: (value: LegalEntity["effective_status"]) => <Tag color={value === "effective" ? "green" : value === "expired" ? "red" : "default"}>{value === "effective" ? "有效" : value === "expired" ? "已失效" : value === "not_yet_effective" ? "未生效" : "待确认"}</Tag> },
        { title: "生效日期", dataIndex: "effective_from" },
        { title: "失效日期", dataIndex: "effective_to", render: (value) => value || "—" },
        { title: "操作", render: (_, entity) => <Space wrap size={8}>
          <Button type="link" size="small" disabled={actionBlocked} onClick={() => open(entity)}>编辑</Button>
          <Button type="link" size="small" danger={entity.status === "active"} disabled={actionBlocked || !["active", "inactive"].includes(entity.status)} onClick={() => { if (!inFlight.current && !editor) { setError(null); setStatusTarget(entity) } }}>{entity.status === "active" ? "禁用" : "启用"}</Button>
        </Space> },
      ]} />
    <Modal open={statusTarget !== null} title={statusTarget?.status === "active" ? "禁用法人主体" : "启用法人主体"}
      onCancel={closeStatus} closable={!saving} keyboard={!saving} mask={{ closable: !saving }}
      footer={<Space wrap size={8}>
        <Button autoInsertSpace={false} disabled={saving} onClick={closeStatus}>取消</Button>
        <Button type="primary" danger={statusTarget?.status === "active"} loading={saving} onClick={() => void changeStatus()}>{statusTarget?.status === "active" ? "确认禁用" : "确认启用"}</Button>
      </Space>}>
      <Typography.Paragraph>{statusTarget?.name}（{statusTarget?.code}）</Typography.Paragraph>
      <Typography.Paragraph>{statusTarget?.status === "active" ? "禁用后不能新增关联，现有历史关联保留。" : "启用不会改变有效日期，已失效的主体仍不能新增关联。"}</Typography.Paragraph>
      {error && <Alert type="error" showIcon title={error} />}
    </Modal>
    <Modal open={editor !== null} title={editor?.entity ? "编辑法人主体" : "新建法人主体"}
      onCancel={close} closable={!saving} keyboard={!saving} mask={{ closable: !saving }}
      footer={<Space wrap size={8}>
        <Button autoInsertSpace={false} disabled={saving} onClick={close}>取消</Button>
        <Button autoInsertSpace={false} type="primary" loading={saving} onClick={() => form.submit()}>保存</Button>
      </Space>}>
      {error && <Alert type="error" showIcon title={error} />}
      <Form form={form} layout="vertical" disabled={saving} requiredMark={false} onFinish={(values) => void save(values)}>
        <Form.Item label="法人编号" name="code" rules={[{ required: true, whitespace: true, message: "请输入法人编号" }]}><Input maxLength={50} /></Form.Item>
        <Form.Item label="法人名称" name="name" rules={[{ required: true, whitespace: true, message: "请输入法人名称" }]}><Input maxLength={200} /></Form.Item>
        <Form.Item label="注册名称" name="registered_name"><Input maxLength={300} /></Form.Item>
        <Form.Item label="国家/地区代码" name="country_code" rules={[{ required: true, whitespace: true, message: "请输入国家/地区代码" }]}><Input maxLength={3} /></Form.Item>
        <Form.Item label="注册号" name="registration_number"><Input maxLength={100} /></Form.Item>
        <Form.Item label="生效日期" name="effective_from" rules={[{ required: true, message: "请选择生效日期" }]}><Input type="date" /></Form.Item>
        <Form.Item label="失效日期" name="effective_to" dependencies={["effective_from"]} rules={[({ getFieldValue }) => ({ validator(_, value) {
          return value && value < getFieldValue("effective_from") ? Promise.reject(new Error("失效日期不能早于生效日期")) : Promise.resolve()
        } })]}><Input type="date" /></Form.Item>
      </Form>
    </Modal>
  </section>
}
