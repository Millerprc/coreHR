// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Alert, Button, Drawer, Form, Input, Select } from "antd"
import { useEffect, useState } from "react"

import { command, organizationApi, organizationDirectory } from "./api"
import { localDate } from "./view-date"
import type { DirectoryOption, Organization, OrganizationType } from "./types"


interface OrganizationOption {
  readonly id: string
  readonly name: string
  readonly code: string
}


interface OrganizationVersionDrawerProps {
  readonly token: string
  readonly open: boolean
  readonly mode: "create" | "version"
  readonly current: Organization | null
  readonly types: readonly OrganizationType[]
  readonly organizations: readonly OrganizationOption[]
  readonly saving: boolean
  readonly initialStatus?: "active" | "inactive"
  readonly expectedVersion?: number
  readonly onClose: () => void
  readonly onSave: (body: Record<string, unknown>) => Promise<void>
}


export function OrganizationVersionDrawer({
  token,
  open,
  mode,
  current,
  types,
  organizations,
  saving,
  initialStatus,
  expectedVersion,
  onClose,
  onSave,
}: OrganizationVersionDrawerProps) {
  const [form] = Form.useForm()
  const [people, setPeople] = useState<readonly DirectoryOption[]>([])
  const [hrgLoading, setHrgLoading] = useState(false)
  const [hrgError, setHrgError] = useState<string | null>(null)
  const [hrgTouched, setHrgTouched] = useState(false)
  const [leaderTouched, setLeaderTouched] = useState(false)
  const [relationLoading, setRelationLoading] = useState(false)
  const [relationError, setRelationError] = useState<string | null>(null)
  const effectiveDate = Form.useWatch("effective_date", form) as string | undefined

  useEffect(() => {
    if (!open) return
    form.resetFields()
    if (mode === "version" && current) {
      form.setFieldsValue({
        name: current.name,
        organization_type_id: current.organization_type_id,
        parent_organization_id: current.parent_organization_id,
        country_code: current.country_code,
        // Requirement: ORG-PROT-002 — 详情页“停用”复用版本抽屉，并预置停用状态。
        status: initialStatus ?? current.status,
      })
    } else {
      form.setFieldsValue({ status: "active" })
    }
    // ORG-HRG-20261119: 创建与变更均从花名册选择HRG，目录失败不允许用空值覆盖关系。
    let active = true
    setHrgLoading(true)
    setHrgError(null)
    setRelationError(null)
    setRelationLoading(false)
    setHrgTouched(false)
    setLeaderTouched(false)
    setPeople([])
    void organizationDirectory(token, "persons").then((nextPeople) => {
      if (!active) return
      setPeople(nextPeople)
      if (mode === "create") form.setFieldsValue({ hrg_person_ids: [], leader_person_ids: [] })
    }).catch((caught: unknown) => {
      if (active) setHrgError(caught instanceof Error ? caught.message : "人员选项加载失败，请关闭后重试")
    }).finally(() => { if (active) setHrgLoading(false) })
    return () => { active = false }
  }, [current, form, initialStatus, mode, open, token])

  useEffect(() => {
    if (!open || mode !== "version" || !current) return
    let active = true
    setRelationLoading(true)
    setRelationError(null)
    // ORG-HRG-20261119: 未主动编辑HRG时按目标日期展示，保存省略字段以保留已有未来关联。
    void organizationApi.relations(token, current.id, effectiveDate || localDate()).then((relations) => {
      if (!active) return
      // ORG-CONTACTS-20261201: 两种人员字段各自跟踪编辑，未修改时随目标日期回显。
      form.setFieldsValue({
        ...(!hrgTouched ? { hrg_person_ids: relations.hrg_person_ids ?? [] } : {}),
        ...(!leaderTouched ? { leader_person_ids: relations.leader_person_ids } : {}),
      })
    }).catch((caught: unknown) => {
      if (active) setRelationError(caught instanceof Error ? caught.message : "人员关联加载失败")
    }).finally(() => { if (active) setRelationLoading(false) })
    return () => { active = false }
  }, [open, mode, current, effectiveDate, hrgTouched, leaderTouched, token, form])

  async function submit(values: Record<string, unknown>): Promise<void> {
    if (hrgLoading || hrgError || relationLoading || relationError) return
    const reason = String(values.change_reason)
    // Requirement: ORG-PROT-002 — 已存在未来版本时，继续变更应使用聚合版本而非当前实际版本。
    const versionForCommand = expectedVersion ?? current?.version ?? 1
    const body = {
      name: values.name,
      organization_type_id: values.organization_type_id,
      parent_organization_id: values.parent_organization_id ?? null,
      country_code: values.country_code || null,
      ...(mode === "create" || hrgTouched ? { hrg_person_ids: values.hrg_person_ids ?? [] } : {}),
      ...(mode === "create" || leaderTouched ? { leader_person_ids: values.leader_person_ids ?? [] } : {}),
      ...(mode === "create"
        ? {
            effective_from: values.effective_date,
            command: command(1, reason),
          }
        : {
            status: values.status,
            effective_date: values.effective_date,
            command: command(versionForCommand, reason),
          }),
    }
    await onSave(body)
  }

  return (
    <Drawer
      title={mode === "create" ? "新建组织" : "创建未来组织版本"}
      size="large"
      open={open}
      onClose={onClose}
      destroyOnHidden
      extra={<Button type="primary" loading={saving} disabled={hrgLoading || relationLoading || Boolean(hrgError || relationError)} onClick={() => form.submit()}>保存</Button>}
    >
      <Form form={form} layout="vertical" requiredMark={false} onFinish={(values) => void submit(values)}>
        {(hrgError || relationError) && <Alert type="error" showIcon title={hrgError || relationError} />}
        <Form.Item label="组织名称" name="name" rules={[{ required: true, message: "请输入组织名称" }]}>
          <Input />
        </Form.Item>
        <Form.Item label="组织类型" name="organization_type_id" rules={[{ required: true, message: "请选择组织类型" }]}>
          <Select
            options={types
              .filter((item) => item.is_active)
              .map((item) => ({ label: `${item.name} (${item.code})`, value: item.id }))}
          />
        </Form.Item>
        <Form.Item label="上级部门" name="parent_organization_id">
          <Select
            allowClear
            showSearch
            optionFilterProp="label"
            options={organizations
              .filter((item) => item.id !== current?.id)
              .map((item) => ({ label: `${item.name} (${item.code})`, value: item.id }))}
          />
        </Form.Item>
        <Form.Item label="国家或地区代码" name="country_code">
          <Input maxLength={3} placeholder="例如 CN" />
        </Form.Item>
        {/* ORG-CONTACTS-20261201: 新建及树内变更入口同样支持维护部门负责人。 */}
        <Form.Item label="部门负责人（最多三人）" name="leader_person_ids" rules={[{ type: "array", max: 3, message: "部门负责人最多选择三人" }]}>
          <Select mode="multiple" maxCount={3} allowClear showSearch optionFilterProp="label" onChange={() => setLeaderTouched(true)} loading={hrgLoading || relationLoading} disabled={hrgLoading || relationLoading || Boolean(hrgError || relationError)} options={people.map((person) => ({ value: person.id, label: `${person.display_name ?? person.name ?? person.id} (${person.employee_number ?? person.id})` }))} />
        </Form.Item>
        <Form.Item label="HRG（最多三人）" name="hrg_person_ids" rules={[{ type: "array", max: 3, message: "HRG最多选择三人" }]}>
          <Select mode="multiple" maxCount={3} allowClear showSearch optionFilterProp="label" onChange={() => setHrgTouched(true)} loading={hrgLoading || relationLoading} disabled={hrgLoading || relationLoading || Boolean(hrgError || relationError)} options={people.map((person) => ({ value: person.id, label: `${person.display_name ?? person.name ?? person.id} (${person.employee_number ?? person.id})` }))} />
        </Form.Item>
        {mode === "version" && (
          <Form.Item label="状态" name="status" rules={[{ required: true }]}>
            <Select options={[{ label: "有效", value: "active" }, { label: "停用", value: "inactive" }]} />
          </Form.Item>
        )}
        <Form.Item
          label={mode === "create" ? "生效日期" : "未来生效日期"}
          name="effective_date"
          rules={[{ required: true, message: "请选择生效日期" }]}
        >
          <Input type="date" />
        </Form.Item>
        <Form.Item label="变更原因" name="change_reason" rules={[{ required: true, message: "请填写变更原因" }]}>
          <Input.TextArea rows={3} />
        </Form.Item>
      </Form>
    </Drawer>
  )
}
