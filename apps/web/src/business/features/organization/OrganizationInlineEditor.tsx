// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 取消在保存前，撤销使用危险主按钮，操作组可换行。
import { Alert, Button, Form, Input, Select, Space } from "antd"
import { useEffect } from "react"
import type { DirectoryOption, OrganizationType } from "./types"

// 2026-11-18：详情原位编辑，关联字段和基础字段同一次请求原子保存；不嵌套抽屉。
export function OrganizationInlineEditor({ mode, initial, types, organizations, people, legalEntities, saving, error, onSave, onCancel }: {
  mode: "edit" | "change" | "future" | "cancel"
  initial: Record<string, unknown>
  types: readonly OrganizationType[]
  organizations: readonly DirectoryOption[]
  people: readonly DirectoryOption[]
  legalEntities: readonly DirectoryOption[]
  saving: boolean
  error: string | null
  onSave: (values: Record<string, unknown>) => Promise<void>
  onCancel: () => void
}) {
  const [form] = Form.useForm()
  useEffect(() => {
    form.resetFields(); form.setFieldsValue(initial)
    // 初始化不算用户编辑；显式清空（即使又回到初始值）仍需保存至目标日期。
    form.setFields([{ name: "hrg_person_ids", touched: false }])
    form.setFields([{ name: "leader_person_ids", touched: false }])
  }, [form, initial])
  const options = (values: readonly DirectoryOption[]) => values.map((v) => ({
    value: v.id, label: `${v.name ?? v.display_name ?? v.id} (${v.employee_number ?? v.code ?? v.id})`,
  }))
  return <Form form={form} layout="vertical" onFinish={(values) => void onSave({ ...values, __hrgTouched: form.isFieldTouched("hrg_person_ids"), __leaderTouched: form.isFieldTouched("leader_person_ids") })} aria-label="组织原位表单">
    {error && <Alert type="error" title={error} showIcon />}
    {mode !== "cancel" && <>
      <Form.Item label="部门编号" name="code"><Input disabled /></Form.Item>
      <Form.Item label="部门名称" name="name" rules={[{ required: true, whitespace: true }, { max: 200 }]}><Input /></Form.Item>
      <Form.Item label="部门类型" name="organization_type_id" rules={[{ required: true }]}><Select options={types.filter((v) => v.is_active || v.id === initial.organization_type_id).map((v) => ({ value: v.id, label: v.name }))} /></Form.Item>
      <Form.Item label="上级部门" name="parent_organization_id"><Select allowClear showSearch optionFilterProp="label" options={options(organizations)} /></Form.Item>
      <Form.Item label="法人公司" name="legal_entity_ids"><Select mode="multiple" showSearch optionFilterProp="label" options={options(legalEntities)} /></Form.Item>
      {/* ORG-CONTACTS-20261201: 从花名册选择最多三名负责人，支持明确清空。 */}
      <Form.Item label="部门负责人（最多三人）" name="leader_person_ids" rules={[{ type: "array", max: 3, message: "部门负责人最多选择三人" }]}><Select mode="multiple" maxCount={3} allowClear showSearch optionFilterProp="label" options={options(people)} /></Form.Item>
      {/* ORG-HRG-20261119: HRG独立于负责人，最多三人；人员关联不授予系统权限。 */}
      <Form.Item label="HRG（最多三人）" name="hrg_person_ids" rules={[{ type: "array", max: 3, message: "HRG最多选择三人" }]}><Select mode="multiple" maxCount={3} allowClear showSearch optionFilterProp="label" options={options(people)} /></Form.Item>
      <Form.Item label="国家或地区代码" name="country_code" rules={[{ pattern: /^[A-Z]{2,3}$/, message: "请输入2至3位大写国家或地区代码" }]}><Input /></Form.Item>
      <Form.Item label="状态" name="status"><Select disabled={mode !== "change"} options={[{ value: "active", label: "启用" }, { value: "inactive", label: "停用" }]} /></Form.Item>
      <Form.Item label="生效日期" name="effective_date" rules={[{ required: true }]}><Input type="date" disabled={mode !== "change"} /></Form.Item>
    </>}
    {/* ORG-EDIT-REASON-20261118: edits need no reason; changes and cancellation remain explicit. */}
    {(mode === "change" || mode === "cancel") && <Form.Item label={mode === "cancel" ? "撤销原因" : "变更原因"} name="change_reason" rules={[{ required: true, whitespace: true }, { max: 500 }]}><Input.TextArea /></Form.Item>}
    <Space wrap size={8}>
      <Button disabled={saving} onClick={onCancel}>取消编辑</Button>
      <Button type="primary" danger={mode === "cancel"} htmlType="submit" loading={saving}>{mode === "cancel" ? "确认撤销" : "保存"}</Button>
    </Space>
  </Form>
}
