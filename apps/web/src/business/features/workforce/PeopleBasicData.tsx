// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 操作组支持换行与8px间距，统一主次及行操作按钮。
import { Alert, Button, Form, Input, InputNumber, Modal, Space, Table, Tabs, Tag, Typography } from "antd"
import { useCallback, useEffect, useRef, useState } from "react"
import { apiRequest } from "../../client"
import { GeneralDictionaryWorkspace } from "../configuration/DictionaryWorkspace"

interface EmployeeType {
  readonly id: string
  readonly code: string
  readonly name: string
  readonly sort_order: number
  readonly description: string | null
  readonly is_active: boolean
}
type ItemValues = Pick<EmployeeType, "code" | "name" | "sort_order" | "description">


// PEOPLE-DICT-20261201: expose the shared employee-type dictionary, not a separate copy.
export function PeopleBasicData({ token }: { readonly token: string }) {
  return <section className="workspace-section">
    <Typography.Title level={2}>基础资料</Typography.Title>
    <Tabs items={[
      { key: "employee-types", label: "员工类型", children: <FlatDictionaryEditor token={token} endpoint="/api/v1/workforce/employee-types" title="员工类型" help="维护员工类型编号和名称，人员导入共用此处资料。已引用的编号及停用操作受保护。" /> },
      { key: "employee-labels", label: "员工标签库", children: <GeneralDictionaryWorkspace token={token} canAdmin personnelLabels /> },
    ]} />
  </section>
}

// ATS 与人员中心共用同一份平面字典编辑交互；各服务入口分别校验本领域权限。
export function FlatDictionaryEditor({ token, endpoint, title, help }: { token: string; endpoint: string; title: string; help: string }) {
  const [items, setItems] = useState<readonly EmployeeType[]>([])
  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState(false)
  const inFlight = useRef(false)
  const loadSequence = useRef(0)
  const [error, setError] = useState<string | null>(null)
  const [editor, setEditor] = useState<{ item?: EmployeeType } | null>(null)
  const [form] = Form.useForm<ItemValues>()
  const load = useCallback(async () => {
    // PEOPLE-DICT-20261201: only the latest list request may publish data or status;
    // a slow initial GET must not overwrite the refresh following a successful save.
    const request = ++loadSequence.current
    setLoading(true)
    setError(null)
    try {
      const result = await apiRequest<{ items: EmployeeType[]; total: number }>(endpoint, token)
      if (request === loadSequence.current) setItems(result.items)
    } catch (caught) {
      if (request === loadSequence.current) setError(caught instanceof Error ? caught.message : title + "加载失败")
    } finally { if (request === loadSequence.current) setLoading(false) }
  }, [endpoint, title, token])
  useEffect(() => {
    void load()
    return () => { loadSequence.current += 1 }
  }, [load])

  function open(item?: EmployeeType) {
    setError(null)
    form.resetFields()
    form.setFieldsValue(item ? { code: item.code, name: item.name, sort_order: item.sort_order, description: item.description } : { sort_order: 0 })
    setEditor({ item })
  }
  async function persist(values: ItemValues) {
    if (!editor || inFlight.current) return
    inFlight.current = true; setBusy(true); setError(null)
    try {
      await apiRequest(editor.item ? `${endpoint}/${editor.item.id}` : endpoint, token, {
        method: editor.item ? "PATCH" : "POST", body: { ...values, code: values.code.trim(), name: values.name.trim(), description: values.description || null },
      })
      setEditor(null)
      await load()
    } catch (caught) { setError(caught instanceof Error ? caught.message : title + "保存失败") }
    finally { inFlight.current = false; setBusy(false) }
  }
  async function toggle(item: EmployeeType) {
    if (inFlight.current) return
    inFlight.current = true; setBusy(true); setError(null)
    try {
      await apiRequest(`${endpoint}/${item.id}`, token, { method: "PATCH", body: { is_active: !item.is_active } })
      await load()
    } catch (caught) { setError(caught instanceof Error ? caught.message : "状态修改失败") }
    finally { inFlight.current = false; setBusy(false) }
  }
  return <>
      <Typography.Paragraph>{help}</Typography.Paragraph>
      {error && !editor && <Alert type="error" title={error} showIcon />}
      <Space wrap size={8} className="tab-actions"><Button disabled={busy || loading} onClick={() => { setError(null); void load() }}>刷新</Button><Button type="primary" disabled={busy} onClick={() => open()}>新增{title}</Button></Space>
      <Table rowKey="id" loading={loading} dataSource={[...items]} columns={[
        { title: "编号", dataIndex: "code" }, { title: "名称", dataIndex: "name" },
        { title: "排序", dataIndex: "sort_order" },
        { title: "状态", dataIndex: "is_active", render: (value: boolean) => <Tag color={value ? "green" : "default"}>{value ? "启用" : "禁用"}</Tag> },
        { title: "操作", render: (_value, item) => <Space wrap size={8}><Button type="link" size="small" disabled={busy} onClick={() => open(item)}>编辑</Button><Button type="link" size="small" danger={item.is_active} disabled={busy} onClick={() => void toggle(item)}>{item.is_active ? "禁用" : "启用"}</Button></Space> },
      ]} />
    <Modal title={editor?.item ? "编辑" + title : "新增" + title} open={editor !== null} destroyOnHidden
      confirmLoading={busy} okText="保存" cancelText="取消" closable={!busy} keyboard={!busy}
      cancelButtonProps={{ disabled: busy }} onCancel={() => { if (!inFlight.current) setEditor(null) }} onOk={() => form.submit()}>
      {error && <Alert type="error" title={error} showIcon />}
      <Form form={form} layout="vertical" onFinish={(values) => void persist(values)} disabled={busy}>
        <Form.Item label="编号" name="code" rules={[{ required: true, message: "请填写编号" }, { pattern: /^[A-Z0-9][A-Z0-9_-]{0,49}$/, message: "使用大写字母、数字、下划线或短横线，最多50位" }]}><Input maxLength={50} /></Form.Item>
        <Form.Item label="名称" name="name" rules={[{ required: true, whitespace: true, message: "请填写名称" }, { max: 200 }]}><Input /></Form.Item>
        <Form.Item label="排序" name="sort_order" rules={[{ required: true, message: "请填写排序" }]}><InputNumber min={0} precision={0} /></Form.Item>
        <Form.Item label="备注" name="description" rules={[{ max: 1000 }]}><Input.TextArea /></Form.Item>
      </Form>
    </Modal>
  </>
}
