// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 操作组支持换行与8px间距，统一主次及行操作按钮。

import { Alert, Button, Drawer, Form, Input, InputNumber, Modal, Space, Table, Tag } from "antd"
import { useCallback, useEffect, useState } from "react"
import { organizationApi } from "../organization/api"
import type { OrganizationType } from "../organization/types"

// 2026-11-18：基础资料提供部门类型维护，复用组织真实类型表，不另建通用字典。
export function OrganizationTypeMaintenance({ token, canAdmin }: { readonly token: string; readonly canAdmin: boolean }) {
  const [items, setItems] = useState<readonly OrganizationType[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [editing, setEditing] = useState<OrganizationType | "new" | null>(null)
  const [toggling, setToggling] = useState<OrganizationType | null>(null)
  const [reason, setReason] = useState("")
  const [form] = Form.useForm()
  const load = useCallback(async () => {
    setLoading(true)
    try { setItems(await organizationApi.types(token)) }
    catch (e) { setError(e instanceof Error ? e.message : "读取部门类型失败") }
    finally { setLoading(false) }
  }, [token])
  useEffect(() => { void load() }, [load])
  const edit = (item: OrganizationType | "new") => {
    form.resetFields()
    form.setFieldsValue(item === "new" ? { sort_order: 0 } : item)
    setEditing(item)
  }
  const save = async (values: { code: string; name: string; sort_order: number }) => {
    setSaving(true); setError(null)
    try {
      if (editing === "new") await organizationApi.createType(token, { code: values.code, name: values.name, sort_order: values.sort_order })
      // ORG-EDIT-REASON-20261118: direct edits use a server-generated audit reason; no user reason field.
      else if (editing) await organizationApi.updateType(token, editing.id, { code: values.code, name: values.name, sort_order: values.sort_order })
      setEditing(null); await load()
    } catch (e) { setError(e instanceof Error ? e.message : "保存部门类型失败") }
    finally { setSaving(false) }
  }
  const toggle = async () => {
    if (!toggling) return
    setSaving(true); setError(null)
    try {
      await organizationApi.updateType(token, toggling.id, { is_active: !toggling.is_active, change_reason: reason.trim() })
      setToggling(null); await load()
    } catch (e) { setError(e instanceof Error ? e.message : "更新状态失败") }
    finally { setSaving(false) }
  }
  const errorAlert = error && <Alert type="error" showIcon title={error} />
  return <>
    {errorAlert}
    {canAdmin && <Button type="primary" onClick={() => edit("new")}>新增部门类型</Button>}
    <Table rowKey="id" loading={loading} dataSource={[...items]} columns={[
      { title: "编号", dataIndex: "code" }, { title: "名称", dataIndex: "name" },
      { title: "排序", dataIndex: "sort_order" },
      { title: "状态", render: (_, item: OrganizationType) => <Tag color={item.is_active ? "success" : "default"}>{item.is_active ? "启用" : "禁用"}</Tag> },
      ...(canAdmin ? [{ title: "操作", render: (_: unknown, item: OrganizationType) => <Space wrap size={8}>
        <Button type="link" size="small" onClick={() => edit(item)}>编辑</Button>
        <Button type="link" size="small" danger={item.is_active} onClick={() => { setReason(""); setToggling(item) }}>{item.is_active ? "禁用" : "启用"}</Button>
      </Space> }] : []),
    ]} />
    <Drawer title={editing === "new" ? "新增部门类型" : "编辑部门类型"} open={editing !== null} onClose={() => !saving && setEditing(null)} extra={<Button type="primary" loading={saving} onClick={() => form.submit()}>保存</Button>}>
      {errorAlert}
      <Form form={form} layout="vertical" onFinish={(values) => void save(values)}>
        {/* ORG-TYPE-CODE-20261118: accept Corp001 unchanged; keep the same length and character boundaries as the API. */}
        {/* EDIT-UNUSED-20261126: allow code corrections; server atomically rejects referenced or duplicate codes. */}
        <Form.Item label="编号" name="code" extra={editing !== "new" ? "未引用记录允许修改编号；已引用时可保留原编号修改名称。" : undefined} rules={[{ required: true }, { pattern: /^[A-Za-z][A-Za-z0-9_]{0,49}$/, message: "以字母开头，支持大小写字母、数字或下划线，最多50位" }]}><Input /></Form.Item>
        <Form.Item label="名称" name="name" rules={[{ required: true, whitespace: true }, { max: 100 }]}><Input /></Form.Item>
        <Form.Item label="排序" name="sort_order" rules={[{ required: true }]}><InputNumber min={0} precision={0} /></Form.Item>
      </Form>
    </Drawer>
    <Modal title={toggling?.is_active ? "禁用部门类型" : "启用部门类型"} open={toggling !== null} onCancel={() => !saving && setToggling(null)} onOk={() => void toggle()} confirmLoading={saving} okButtonProps={{ danger: toggling?.is_active, disabled: !reason.trim() }}>
      {errorAlert}
      <p>当前或未来生效组织仍引用的部门类型不能禁用。</p>
      <Input.TextArea aria-label="启停原因" maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
    </Modal>
  </>
}
