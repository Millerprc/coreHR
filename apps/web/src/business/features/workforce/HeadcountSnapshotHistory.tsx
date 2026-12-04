// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Alert, Button, Drawer, Space, Tag, Typography } from "antd"
import { useCallback, useEffect, useState } from "react"
import { DataTable } from "../../components/DataTable"
import { workforceApi } from "./api"
import type { HeadcountSnapshotBatch, HeadcountSnapshotLine, Page } from "./types"

interface Props {
  token: string
  month: string
  organizationId?: string
  jobId?: string
  organizationNames?: ReadonlyMap<string, string>
  jobNames?: ReadonlyMap<string, string>
  canAdmin: boolean
  onRevise: (batch: HeadcountSnapshotBatch) => void
  refreshKey: number
}

const LIMIT = 20
function batchType(batch: HeadcountSnapshotBatch) {
  return batch.snapshot_type === "month_start" ? "月初" : "月末"
}

function timestamp(value: string, timezone: string) {
  try {
    return new Intl.DateTimeFormat("zh-CN", {
      timeZone: timezone, year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
    }).format(new Date(value))
  } catch (error) {
    // 浏览器时区库可能不认识历史批次的时区；保留原始时刻，不阻断其他批次的查看。
    if (error instanceof RangeError) return `${value}（原始时刻）`
    throw error
  }
}

// 明细只读固化批次；切换月份、筛选或翻页后，不展示旧请求的内容。
function useSnapshotPage<T>(load: () => Promise<Page<T>>) {
  const [result, setResult] = useState<{ load: typeof load; data?: Page<T>; error?: string }>()
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    let current = true
    setResult(undefined)
    load().then(data => {
      if (current) setResult({ load, data })
    }).catch(error => {
      if (current) setResult({ load, error: error instanceof Error ? error.message : "读取快照失败" })
    })
    return () => { current = false }
  }, [load, retry])
  const current = result?.load === load ? result : undefined
  return { data: current?.data, error: current?.error, loading: !current, retry: () => setRetry(n => n + 1) }
}

function ErrorNotice({ message, retry }: { message: string; retry: () => void }) {
  return <Alert showIcon type="error" title={message} action={<Button onClick={retry}>重试</Button>} />
}

function namedCode(code: string, names?: ReadonlyMap<string, string>) {
  const name = names?.get(code)
  return name ? `${name}（${code}）` : code
}

function SnapshotLines({ batch, token, organizationId, jobId, organizationNames, jobNames }: Pick<Props, "token" | "organizationId" | "jobId" | "organizationNames" | "jobNames"> & { batch: HeadcountSnapshotBatch }) {
  const [page, setPage] = useState(1)
  const load = useCallback(() => workforceApi.snapshotLines(token, batch.id, LIMIT, (page - 1) * LIMIT, organizationId, jobId),
    [token, batch.id, page, organizationId, jobId])
  const lines = useSnapshotPage(load)
  return <>
    <Typography.Paragraph>边界：{timestamp(batch.boundary_at, batch.timezone)}（{batch.timezone}） · 规则版本：{batch.rule_version}</Typography.Paragraph>
    <Typography.Paragraph>原因：{batch.reason || "未记录"}</Typography.Paragraph>
    <Typography.Paragraph type="secondary">组织和职务名称来自当前目录，仅供辨认；编制和人数取自本批次快照。</Typography.Paragraph>
    {lines.error ? <ErrorNotice message={lines.error} retry={lines.retry} /> :
      <DataTable<HeadcountSnapshotLine> rowKey="id" dataSource={lines.data?.items ?? []} loading={lines.loading}
        pagination={{ current: page, pageSize: LIMIT, total: lines.data?.total, showTotalLabel: "条明细", onChange: setPage }}
        scroll={{ x: 620 }} emptyText={batch.row_count === 0 ? "生成该批次时没有编制明细" : "当前筛选范围没有快照明细"}
        columns={[
          { title: "组织", dataIndex: "organization_code", render: code => namedCode(code, organizationNames) },
          { title: "职务", dataIndex: "job_code", render: code => namedCode(code, jobNames) },
          { title: "核定编制", dataIndex: "planned_count", render: value => value ?? "未记录" },
          { title: "快照人数", dataIndex: "person_count" },
          { title: "编制版本", dataIndex: "plan_version", render: value => value == null ? "未记录" : `V${value}` },
        ]} />}
  </>
}

function HistoryForMonth({ token, month, organizationId, jobId, organizationNames, jobNames, canAdmin, onRevise }: Props) {
  const [page, setPage] = useState(1)
  const [selected, select] = useState<HeadcountSnapshotBatch | null>(null)
  const load = useCallback(() => workforceApi.snapshotBatches(token, month, LIMIT, (page - 1) * LIMIT), [token, month, page])
  const batches = useSnapshotPage(load)
  return <>
    <Typography.Paragraph type="secondary">按年月查看月初、月末及历次修订。组织和职务筛选仅影响明细，统计日期不改变已保存的快照。</Typography.Paragraph>
    {batches.error ? <ErrorNotice message={batches.error} retry={batches.retry} /> :
      <DataTable<HeadcountSnapshotBatch> rowKey="id" dataSource={batches.data?.items ?? []} loading={batches.loading}
        emptyText="该月尚无快照批次" scroll={{ x: 1000 }}
        pagination={{ current: page, pageSize: LIMIT, total: batches.data?.total, showTotalLabel: "个批次", onChange: setPage }}
        columns={[
          { title: "类型", key: "type", width: 75, render: (_, batch) => batchType(batch) },
          { title: "版本", dataIndex: "version", width: 65, render: value => `V${value}` },
          { title: "边界时刻", key: "boundary", width: 180, render: (_, batch) => <>{timestamp(batch.boundary_at, batch.timezone)}<br /><Typography.Text type="secondary">{batch.timezone}</Typography.Text></> },
          { title: "生成时间（批次时区）", key: "created", width: 180, render: (_, batch) => timestamp(batch.created_at, batch.timezone) },
          { title: "状态", dataIndex: "status", width: 90, render: value => <Tag color={value === "completed" ? "green" : undefined}>{({ completed: "已完成", running: "生成中", failed: "失败" } as Record<string, string>)[value] ?? value}</Tag> },
          { title: "明细数", dataIndex: "row_count", width: 75 },
          { title: "原因", dataIndex: "reason", render: value => value || "未记录" },
          { title: "操作", key: "actions", fixed: "right", width: 155, render: (_, batch) => <Space wrap size={8}>
            <Button type="link" size="small" onClick={() => select(batch)}>查看明细</Button>
            {canAdmin && batch.status === "completed" && <Button type="link" size="small" onClick={() => onRevise(batch)}>修订</Button>}
          </Space> },
        ]} />}
    <Drawer open={selected !== null} onClose={() => select(null)} size="large" destroyOnHidden
      title={selected ? `${month} ${batchType(selected)}快照 · V${selected.version}` : "快照明细"}>
      {selected && <SnapshotLines key={`${selected.id}/${organizationId}/${jobId}`} batch={selected} token={token} organizationId={organizationId} jobId={jobId}
        organizationNames={organizationNames} jobNames={jobNames} />}
    </Drawer>
  </>
}

export function HeadcountSnapshotHistory(props: Props) {
  if (!/^\d{4}-\d{2}$/.test(props.month)) return <Typography.Paragraph>请选择要查看的年月。</Typography.Paragraph>
  return <HistoryForMonth key={`${props.token}:${props.month}:${props.refreshKey}`} {...props} />
}
