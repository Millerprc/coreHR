// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Alert, Form, Input, Modal, Skeleton, Typography } from "antd"
import { useEffect, useRef, useState } from "react"

import { command, organizationApi } from "./api"
import type { Organization, OrganizationTreeNode } from "./types"
import { localDate } from "./view-date"

interface Props {
  readonly token: string
  readonly source: OrganizationTreeNode
  readonly target: OrganizationTreeNode
  readonly onCancel: () => void
  readonly onDone: (effectiveDate: string) => void
}

function aggregateVersion(organization: Organization): number {
  return organization.aggregate_version ?? Math.max(organization.version,
    ...organization.planned_events.map((event) => event.expected_version + 1))
}

function earliestMoveDate(organization: Organization): string {
  const latest = [organization.effective_from, ...organization.planned_events.map((event) => event.effective_date)]
    .sort().at(-1)!
  const next = new Date(`${latest}T00:00:00Z`)
  next.setUTCDate(next.getUTCDate() + 1)
  return [localDate(), next.toISOString().slice(0, 10)].sort().at(-1)!
}

export function OrganizationMoveModal({ token, source, target, onCancel, onDone }: Props) {
  const [form] = Form.useForm<{ effective_date: string; change_reason: string }>()
  const [current, setCurrent] = useState<Organization | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const submitting = useRef(false)

  useEffect(() => {
    let active = true
    setLoading(true)
    setCurrent(null)
    setError(null)
    void organizationApi.organization(token, source.id, localDate()).then((detail) => {
      if (!active) return
      setCurrent(detail)
      form.setFieldsValue({ effective_date: earliestMoveDate(detail), change_reason: "" })
    }).catch((caught: unknown) => {
      if (active) setError(caught instanceof Error ? caught.message : "部门加载失败，请关闭后重试")
    }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [token, source.id, form])

  async function submit(values: { effective_date: string; change_reason: string }) {
    if (!current || submitting.current) return
    submitting.current = true
    setSaving(true)
    setError(null)
    try {
      // Requirement: ORG-DRAG-20261118 — 只改变上级，沿用目标日期快照的其他字段；
      // 法人/负责人关联不传，保留原关系。并发变化必须重新确认，不能覆盖他人的计划。
      const snapshot = await organizationApi.organization(token, source.id, values.effective_date)
      if (aggregateVersion(snapshot) !== aggregateVersion(current) || snapshot.edit_token !== current.edit_token) {
        throw new Error("部门已被其他操作修改，请关闭后重新拖动确认")
      }
      if (!snapshot.parent_organization_id || snapshot.status !== "active") {
        throw new Error("该生效日期的部门不可移动（根组织或已停用）")
      }
      if (snapshot.parent_organization_id === target.id) {
        throw new Error("该生效日期已经属于目标上级，无需重复变更")
      }
      await organizationApi.scheduleVersion(token, source.id, {
        name: snapshot.name,
        organization_type_id: snapshot.organization_type_id,
        country_code: snapshot.country_code,
        status: snapshot.status,
        parent_organization_id: target.id,
        effective_date: values.effective_date,
        edit_token: current.edit_token,
        command: command(aggregateVersion(current), values.change_reason.trim()),
      })
      onDone(values.effective_date)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "上级部门调整失败")
    } finally {
      submitting.current = false
      setSaving(false)
    }
  }

  return <Modal open title="调整上级部门" okText="确认变更" cancelText="取消"
    confirmLoading={saving} okButtonProps={{ disabled: loading || !current }}
    cancelButtonProps={{ disabled: saving }} closable={!saving} mask={{ closable: !saving }} keyboard={!saving}
    onCancel={onCancel} onOk={() => form.submit()}>
    <Typography.Paragraph>
      将「{source.name}（{source.code}）」及其下级部门整体移至「{target.name}（{target.code}）」下。
    </Typography.Paragraph>
    <Typography.Paragraph type="secondary">确认前不会保存。未来日期的变更到期后才调整当前组织树；已有计划需按日期顺序追加。</Typography.Paragraph>
    {error && <Alert type="error" showIcon title={error} />}
    {loading && <Skeleton active paragraph={{ rows: 2 }} />}
    <Form form={form} layout="vertical" onFinish={(values) => void submit(values)} disabled={loading || saving || !current}>
      <Form.Item name="effective_date" label="生效日期" rules={[
        { required: true, message: "请选择生效日期" },
        { validator: (_, value: string) => !value || !current || value >= earliestMoveDate(current)
          ? Promise.resolve() : Promise.reject(new Error(`生效日期不得早于 ${earliestMoveDate(current!)}`)) },
      ]}>
        <Input type="date" min={current ? earliestMoveDate(current) : localDate()} />
      </Form.Item>
      <Form.Item name="change_reason" label="变更原因" rules={[
        { required: true, whitespace: true, message: "请填写变更原因" },
        { max: 500, message: "变更原因最多500字" },
      ]}>
        <Input.TextArea rows={3} maxLength={500} />
      </Form.Item>
    </Form>
  </Modal>
}
