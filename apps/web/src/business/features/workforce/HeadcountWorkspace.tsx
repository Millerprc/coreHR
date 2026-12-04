// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 操作组支持换行与8px间距，统一主次及行操作按钮。

import { businessDate, businessWallTime, businessLocalToUtc } from "../../../shared/businessDate"
import {
  Alert,
  Button,
  Checkbox,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
  Typography,
} from "antd"
import { useCallback, useEffect, useMemo, useState } from "react"

import { ApiClientError } from "../../client"
import { workforceApi } from "./api"
import { HeadcountSnapshotHistory } from "./HeadcountSnapshotHistory"
import type {
  HeadcountFreeze,
  HeadcountResultLine,
  HeadcountSnapshotBatch,
  Job,
  OccupancyRule,
  OrganizationOption,
} from "./types"


type Action = "plan" | "rule" | "freeze" | "snapshot" | null


interface HeadcountWorkspaceProps {
  readonly token: string
  readonly canAdmin: boolean
}


function currentMonth(): string {
  return businessDate().slice(0, 7)
}


function localDateTimeValue(): string {
  return businessWallTime().slice(0, 16)
}


function lastDayOfMonth(month: string): string {
  const [year, monthNumber] = month.split("-").map(Number)
  return new Date(Date.UTC(year, monthNumber, 0)).toISOString().slice(0, 10)
}


export function HeadcountWorkspace({ token, canAdmin }: HeadcountWorkspaceProps) {
  const [month, setMonth] = useState(currentMonth())
  const [asOf, setAsOf] = useState(businessDate())
  const [organizationId, setOrganizationId] = useState<string | undefined>()
  const [jobId, setJobId] = useState<string | undefined>()
  const [organizations, setOrganizations] = useState<readonly OrganizationOption[]>([])
  const [jobs, setJobs] = useState<readonly Job[]>([])
  const [results, setResults] = useState<readonly HeadcountResultLine[]>([])
  const [rules, setRules] = useState<readonly OccupancyRule[]>([])
  const [freezes, setFreezes] = useState<readonly HeadcountFreeze[]>([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [action, setAction] = useState<Action>(null)
  const [revisionSource, setRevisionSource] = useState<HeadcountSnapshotBatch | null>(null)
  const [snapshotRefresh, setSnapshotRefresh] = useState(0)
  const [form] = Form.useForm()

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [organizationItems, jobPage, result, rulePage, freezePage] = await Promise.all([
        workforceApi.organizations(token),
        workforceApi.jobs(token),
        workforceApi.headcountResults(token, `${month}-01`, asOf, organizationId, jobId),
        workforceApi.occupancyRules(token),
        workforceApi.freezes(token),
      ])
      setOrganizations(organizationItems)
      setJobs(jobPage.items)
      setResults(result.items)
      setRules(rulePage.items)
      setFreezes(freezePage.items)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "编制管理加载失败")
    } finally {
      setLoading(false)
    }
  }, [asOf, jobId, month, organizationId, token])

  useEffect(() => { void load() }, [load])

  function openAction(nextAction: Exclude<Action, null>, source: HeadcountSnapshotBatch | null = null): void {
    setAction(nextAction)
    setRevisionSource(source)
    setError(null)
    form.resetFields()
    if (nextAction === "freeze") {
      form.setFieldsValue({ freeze_type: "business", period_month: month, starts_at: localDateTimeValue() })
    }
    if (nextAction === "snapshot") {
      form.setFieldsValue(source
        ? { rule_version: source.rule_version }
        : { snapshot_type: "month_start", timezone: "Asia/Shanghai", rule_version: "v1" })
    }
  }

  async function save(values: Record<string, unknown>): Promise<void> {
    setSaving(true)
    setError(null)
    try {
      if (action === "plan") {
        await workforceApi.createHeadcountPlan(token, {
          ...values,
          period_month: `${String(values.period_month)}-01`,
        })
      } else if (action === "rule") {
        await workforceApi.createOccupancyRule(token, values)
      } else if (action === "freeze") {
        await workforceApi.createFreeze(token, {
          ...values,
          period_month: values.period_month ? `${String(values.period_month)}-01` : null,
          starts_at: businessLocalToUtc(String(values.starts_at)),
          ends_at: values.ends_at ? businessLocalToUtc(String(values.ends_at)) : null,
        })
      } else if (action === "snapshot" && revisionSource) {
        // 快照修订从原批次继承精确边界；不能用当前筛选或浏览器时区重算，也不覆盖旧版。
        await workforceApi.createSnapshot(token, {
          snapshot_type: revisionSource.snapshot_type,
          period_month: revisionSource.period_month,
          timezone: revisionSource.timezone,
          boundary_at: revisionSource.boundary_at,
          parent_batch_id: revisionSource.id,
          rule_version: values.rule_version,
          reason: values.reason,
        })
      } else if (action === "snapshot") {
        const snapshotType = String(values.snapshot_type)
        const timezone = String(values.timezone)
        const boundaryDate = snapshotType === "month_start" ? `${month}-01` : lastDayOfMonth(month)
        const suffix = timezone === "UTC" ? "Z" : "+08:00"
        const boundaryTime = snapshotType === "month_start" ? "00:00:00" : "23:59:59"
        if (timezone !== "UTC" && timezone !== "Asia/Shanghai" && !values.boundary_at) {
          throw new Error("使用其他IANA时区时，请填写包含UTC偏移的边界时刻")
        }
        await workforceApi.createSnapshot(token, {
          ...values,
          period_month: `${month}-01`,
          boundary_at: values.boundary_at || `${boundaryDate}T${boundaryTime}${suffix}`,
        })
      }
      if (action === "snapshot") setSnapshotRefresh(value => value + 1)
      setAction(null)
      form.resetFields()
      await load()
    } catch (caught) {
      setError(caught instanceof ApiClientError && caught.code === "SNAPSHOT_REVISION_PARENT_REQUIRED"
        ? "这个时点已有快照。请关闭弹窗，在对应批次点击「查看明细」或「修订」。"
        : caught instanceof Error ? caught.message : "编制管理保存失败")
    } finally {
      setSaving(false)
    }
  }

  async function closeFreeze(item: HeadcountFreeze): Promise<void> {
    const reason = window.prompt("请输入解冻原因")?.trim()
    if (!reason) return
    setSaving(true)
    try {
      await workforceApi.closeFreeze(token, item.id, reason)
      await load()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "解冻失败")
    } finally {
      setSaving(false)
    }
  }

  const organizationOptions = useMemo(
    () => organizations.map((item) => ({ label: `${item.name} (${item.code})`, value: item.id })),
    [organizations],
  )
  const jobOptions = useMemo(
    () => jobs.map((item) => ({ label: `${item.name} (${item.code})`, value: item.id })),
    [jobs],
  )
  const organizationNames = useMemo(() => new Map(organizations.map(item => [item.code, item.name])), [organizations])
  const jobNames = useMemo(() => new Map(jobs.map(item => [item.code, item.name])), [jobs])
  const actionTitles: Record<Exclude<Action, null>, string> = {
    plan: "维护月度编制",
    rule: "新增占编规则版本",
    freeze: "新增冻结",
    snapshot: revisionSource ? "修订月度快照" : "生成月度快照",
  }

  return (
    <section className="workspace-section" aria-labelledby="headcount-title">
      <div className="workspace-heading">
        <div>
          {/* Requirement: ORG-PROT-001 — 编制工作区在组织管理中统一显示为“编制管理”。 */}
          <Typography.Title id="headcount-title" level={2}>编制管理</Typography.Title>
          <Typography.Paragraph type="secondary">编制仅呈现结果，不预占或阻断招聘；月均人数为（月初＋月末）÷2。</Typography.Paragraph>
        </div>
        {canAdmin && <Button type="primary" onClick={() => openAction("plan")}>维护编制</Button>}
      </div>
      {error && !action && <Alert closable={{ onClose: () => setError(null) }} type="error" showIcon title={error} />}
      <div className="filter-grid">
        <label><span className="field-label">年月</span><Input aria-label="编制年月" type="month" value={month} onChange={(event) => setMonth(event.target.value)} /></label>
        <label><span className="field-label">统计日期</span><Input aria-label="统计日期" type="date" value={asOf} onChange={(event) => setAsOf(event.target.value)} /></label>
        <label><span className="field-label">组织</span><Select allowClear showSearch optionFilterProp="label" value={organizationId} options={organizationOptions} onChange={setOrganizationId} /></label>
        <label><span className="field-label">职务</span><Select allowClear showSearch optionFilterProp="label" value={jobId} options={jobOptions} onChange={setJobId} /></label>
      </div>
      {/* Requirement (2026-11-30): 职务体系统一在职位管理维护，编制管理不再提供维护标签页。 */}
      <Tabs defaultActiveKey="results" items={[
        {
          key: "results",
          label: "编制与人数结果",
          children: <Table
            loading={loading}
            rowKey={(row) => `${row.organization_id}-${row.job_id}`}
            dataSource={[...results]}
            scroll={{ x: 1100 }}
            locale={{ emptyText: <Empty description="当前范围暂无编制数据" image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
            columns={[
              { title: "组织", dataIndex: "organization_code", fixed: "left", width: 130 },
              { title: "职务", dataIndex: "job_name", width: 180, render: (value, row) => `${value} (${row.job_code})` },
              { title: "编制", dataIndex: "planned_count", width: 100 },
              { title: "当前人数", dataIndex: "current_count", width: 110 },
              { title: "差额", dataIndex: "variance", width: 100 },
              { title: "月初", dataIndex: "month_start_count", width: 90, render: (value) => value ?? "—" },
              { title: "月末", dataIndex: "month_end_count", width: 90, render: (value) => value ?? "—" },
              { title: "月均", dataIndex: "average_count", width: 90, render: (value) => value ?? "—" },
              { title: "版本", dataIndex: "plan_version", width: 80 },
              { title: "冻结", dataIndex: "frozen", width: 90, render: (value) => value ? <Tag color="red">已冻结</Tag> : <Tag>未冻结</Tag> },
            ]}
          />,
        },
        {
          key: "rules",
          label: `占编规则 ${rules.length}`,
          children: <><Space wrap size={8} className="tab-actions">{canAdmin && <Button type="primary" onClick={() => openAction("rule")}>新增规则版本</Button>}</Space><Table rowKey="id" pagination={false} dataSource={[...rules]} columns={[
            { title: "人员类型", dataIndex: "employee_type_code" },
            { title: "计入编制", dataIndex: "counts_for_headcount", render: (value) => <Tag color={value ? "green" : "default"}>{value ? "是" : "否"}</Tag> },
            { title: "生效日期", dataIndex: "effective_from" },
            { title: "失效日期", dataIndex: "effective_to", render: (value) => value || "—" },
            { title: "版本", dataIndex: "version" },
          ]} /></>,
        },
        {
          key: "freezes",
          label: `冻结 ${freezes.filter((item) => item.status === "active").length}`,
          children: <><Space wrap size={8} className="tab-actions">{canAdmin && <Button type="primary" onClick={() => openAction("freeze")}>新增冻结</Button>}</Space><Table rowKey="id" pagination={false} dataSource={[...freezes]} columns={[
            { title: "类型", dataIndex: "freeze_type", render: (value) => value === "month_close" ? "月结冻结" : "业务冻结" },
            { title: "月份", dataIndex: "period_month", render: (value) => value?.slice(0, 7) || "全部" },
            { title: "组织", dataIndex: "organization_id", render: (value) => organizations.find((item) => item.id === value)?.name ?? "全部" },
            { title: "职务", dataIndex: "job_id", render: (value) => jobs.find((item) => item.id === value)?.name ?? "全部" },
            { title: "状态", dataIndex: "status", render: (value) => <Tag color={value === "active" ? "red" : "default"}>{value}</Tag> },
            { title: "原因", dataIndex: "reason" },
            { title: "操作", render: (_value, row) => row.status === "active" && canAdmin ? <Button type="link" size="small" loading={saving} onClick={() => void closeFreeze(row)}>解冻</Button> : "—" },
          ]} /></>,
        },
        {
          key: "snapshots",
          label: "月度快照",
          children: <>
            {canAdmin && <Space wrap size={8} className="tab-actions"><Button type="primary" disabled={!month} onClick={() => openAction("snapshot")}>生成快照</Button></Space>}
            <HeadcountSnapshotHistory token={token} month={month} canAdmin={canAdmin}
              organizationNames={organizationNames} jobNames={jobNames}
              organizationId={organizationId} jobId={jobId} refreshKey={snapshotRefresh}
              onRevise={(batch) => openAction("snapshot", batch)} />
          </>,
        },
      ]} />

      <Modal destroyOnHidden title={action ? actionTitles[action] : ""} open={Boolean(action)} okText="保存" confirmLoading={saving} onOk={() => form.submit()} onCancel={() => { if (!saving) { setAction(null); setError(null) } }}>
        {error && <Alert type="error" showIcon title={error} />}
        <Form form={form} layout="vertical" requiredMark={false} onFinish={(values) => void save(values)}>
          {action === "plan" && <>
            <Form.Item label="年月" name="period_month" initialValue={month} rules={[{ required: true }]}><Input type="month" /></Form.Item>
            <Form.Item label="组织" name="organization_id" initialValue={organizationId} rules={[{ required: true }]}><Select showSearch optionFilterProp="label" options={organizationOptions} /></Form.Item>
            <Form.Item label="职务" name="job_id" initialValue={jobId} rules={[{ required: true }]}><Select showSearch optionFilterProp="label" options={jobOptions} /></Form.Item>
            <Form.Item label="编制数" name="planned_count" rules={[{ required: true }]}><InputNumber min={0} precision={2} stringMode /></Form.Item>
            <Form.Item name="override_freeze" valuePropName="checked"><Checkbox>授权绕过冻结（仍记录日志）</Checkbox></Form.Item>
          </>}
          {action === "rule" && <>
            <Form.Item label="人员类型代码" name="employee_type_code" rules={[{ required: true }]}><Input /></Form.Item>
            <Form.Item label="是否计入编制" name="counts_for_headcount" valuePropName="checked"><Checkbox>计入</Checkbox></Form.Item>
            <Form.Item label="生效日期" name="effective_from" initialValue={`${month}-01`} rules={[{ required: true }]}><Input type="date" /></Form.Item>
          </>}
          {action === "freeze" && <>
            <Form.Item label="冻结类型" name="freeze_type" rules={[{ required: true }]}><Select options={[{ value: "month_close", label: "月结冻结" }, { value: "business", label: "业务冻结" }]} /></Form.Item>
            <Form.Item label="月份（留空表示全部）" name="period_month"><Input type="month" /></Form.Item>
            <Form.Item label="组织（留空表示全部；选择后包含下级）" name="organization_id"><Select allowClear showSearch optionFilterProp="label" options={organizationOptions} /></Form.Item>
            <Form.Item label="职务（留空表示全部）" name="job_id"><Select allowClear showSearch optionFilterProp="label" options={jobOptions} /></Form.Item>
            <Form.Item label="开始时间" name="starts_at" rules={[{ required: true }]}><Input type="datetime-local" /></Form.Item>
            <Form.Item label="结束时间" name="ends_at"><Input type="datetime-local" /></Form.Item>
          </>}
          {action === "snapshot" && revisionSource && <Typography.Paragraph>
            修订来源：{revisionSource.period_month.slice(0, 7)} · {revisionSource.snapshot_type === "month_start" ? "月初" : "月末"} · V{revisionSource.version}。保存后新增版本，原快照保留。
          </Typography.Paragraph>}
          {action === "snapshot" && !revisionSource && <>
            <Form.Item label="快照类型" name="snapshot_type" rules={[{ required: true }]}><Select options={[{ value: "month_start", label: "月初" }, { value: "month_end", label: "月末" }]} /></Form.Item>
            <Form.Item label="边界时区（IANA）" name="timezone" rules={[{ required: true }]}><Input placeholder="Asia/Shanghai" /></Form.Item>
            <Form.Item label="边界时刻（其他时区必填）" name="boundary_at"><Input placeholder="2026-08-01T00:00:00+08:00" /></Form.Item>
          </>}
          {action === "snapshot" && <Form.Item label="规则版本" name="rule_version" rules={[{ required: true, whitespace: true }]}><Input maxLength={50} /></Form.Item>}
          {action && <Form.Item label={action === "freeze" ? "冻结原因" : revisionSource ? "修订原因" : "变更原因"} name={action === "freeze" || action === "snapshot" ? "reason" : "change_reason"} rules={[{ required: true, whitespace: true }]}><Input.TextArea rows={2} /></Form.Item>}
        </Form>
      </Modal>
    </section>
  )
}
