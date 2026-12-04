// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 操作组支持换行与8px间距，统一主次及行操作按钮。
import { Alert, Button, Input, Modal, Space, Table } from "antd"
import { useRef, useState } from "react"
import { apiRequest, apiDownload, ApiClientError } from "../../client"
import { normalizeImportHeader } from "../../importHeaders"
import { normalizeImportValue } from "../../importValues"

// Requirement: WFC-POSITION-R20261118 — CSV预检与确认写入分离，服务器提交时再次校验。
export function parseCsv(text: string): Record<string, string>[] {
  const records: string[][] = []
  let row: string[] = [],
    field = "",
    quoted = false,
    closedQuote = false
  const input = text.replace(/^\uFEFF/, "")
  for (let i = 0; i < input.length; i++) {
    const c = input[i]
    if (closedQuote && c !== "," && c !== "\r" && c !== "\n")
      throw new Error("CSV闭引号后只能是分隔符或换行")
    if (c === '"') {
      if (quoted && input[i + 1] === '"') {
        field += '"'
        i++
      } else if (quoted) {
        quoted = false
        closedQuote = true
      } else {
        if (field.length) throw new Error("CSV未引用字段中不能包含引号")
        quoted = true
      }
    } else if (c === "," && !quoted) {
      row.push(field)
      field = ""
      closedQuote = false
    } else if ((c === "\n" || c === "\r") && !quoted) {
      if (c === "\r" && input[i + 1] === "\n") i++
      row.push(field)
      if (row.some((v) => v !== "")) records.push(row)
      row = []
      field = ""
      closedQuote = false
    } else field += c
  }
  if (quoted) throw new Error("CSV引号未闭合")
  row.push(field)
  if (row.some((v) => v !== "")) records.push(row)
  const headers = records.shift()?.map(normalizeImportHeader)
  if (
    !headers?.length ||
    headers.some((h) => !h) ||
    new Set(headers).size !== headers.length
  )
    throw new Error("表头为空或重复")
  return records.map((r, i) => {
    if (r.length !== headers.length) throw new Error(`第 ${i + 2} 行列数不匹配`)
    return Object.fromEntries(headers.map((h, j) => [h, normalizeImportValue(h, r[j], i + 2)]))
  })
}
export function downloadCsv(filename: string, text: string) {
  const url = URL.createObjectURL(
    new Blob(["\uFEFF" + text], { type: "text/csv;charset=utf-8" }),
  )
  const link = document.createElement("a")
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}
type ImportResult = {
  total: number
  valid: number
  errors: { row: number; code: string; message: string }[]
  committed: boolean
}
// EXCEL-OPTIONS-20261201: download a fresh workbook; no spreadsheet parser dependency in the browser.
export async function downloadPositionExcel(token: string, kind: string, date: string, dimensionType?: string) {
  const query = new URLSearchParams({ kind, effective_at: date })
  if (dimensionType) query.set("dimension_type", dimensionType)
  const { blob } = await apiDownload(`/api/v1/workforce/position-excel/template?${query}`, token)
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  try {
    link.href = url
    link.download = dimensionType ? `${dimensionType}-导入模板.xlsx` : "职位导入模板.xlsx"
    link.click()
  } finally { link.remove(); URL.revokeObjectURL(url) }
}
export function PositionDataImport({
  token,
  kind,
  dimensionType,
  onDone,
}: {
  token: string
  kind: "jobs" | "job-dimensions"
  dimensionType?: string
  onDone: () => void
}) {
  const [open, setOpen] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState<string | null>(null),
    [rows, setRows] = useState<Record<string, unknown>[]>([]),
    [result, setResult] = useState<ImportResult | null>(null)
  const readSequence = useRef(0)
  const [reading, setReading] = useState(false)
  const previewSequence = useRef<number | null>(null)
  function close() {
    if (!busy) {
      readSequence.current++
      setReading(false)
      previewSequence.current = null
      setOpen(false)
    }
  }
  async function request(dry_run: boolean) {
    if (
      reading ||
      !rows.length ||
      (!dry_run && previewSequence.current !== readSequence.current)
    )
      return
    const sequence = readSequence.current
    setBusy(true)
    setError(null)
    try {
      const res = await apiRequest<ImportResult>(
        `/api/v1/workforce/${kind}/import`,
        token,
        { method: "POST", body: { rows, dry_run } },
      )
      if (sequence !== readSequence.current) return
      setResult(res)
      previewSequence.current = dry_run && !res.errors.length ? sequence : null
      if (res.committed) {
        setOpen(false)
        onDone()
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "导入失败")
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <Button
        onClick={() => {
          readSequence.current++
          previewSequence.current = null
          setReading(false)
          setOpen(true)
          setRows([])
          setResult(null)
          setError(null)
        }}
      >
        导入 Excel/CSV
      </Button>
      <Modal
        title="导入预检"
        open={open}
        onCancel={close}
        footer={
          <Space wrap size={8}>
            <Button disabled={busy} onClick={close}>
              取消
            </Button>
            <Button
              disabled={reading || !rows.length}
              loading={busy}
              onClick={() => void request(true)}
            >
              校验预览
            </Button>
            <Button
              type="primary"
              disabled={
                reading ||
                previewSequence.current !== readSequence.current ||
                !result ||
                result.errors.length > 0 ||
                !result.total
              }
              loading={busy}
              onClick={() => void request(false)}
            >
              确认导入
            </Button>
          </Space>
        }
      >
        <p>
          仅新增，不覆盖已有编号。最多 500 行；关联必须先维护，提交时整批校验。
        </p>
        <p>资料类型和上级资料类型支持中文或英文代码（例如职位类（序列）/CATEGORY、职位族/FAMILY）；状态支持启用/禁用或active/inactive，留空默认启用。日期支持YYYY-MM-DD或YYYY/MM/DD，上级资料仍填写编号。</p>
        <Input
          type="file"
          accept=".csv,.xlsx"
          aria-label="选择Excel或CSV文件"
          disabled={busy}
          onChange={async (e) => {
            const sequence = ++readSequence.current
            previewSequence.current = null
            setReading(true)
            setRows([])
            setResult(null)
            setError(null)
            try {
              const file = e.target.files?.[0]
              if (!file) return
              if (file.size > 2 * 1024 * 1024)
                throw new Error("文件不得超过2MB")
              let text: string
              if (file.name.toLowerCase().endsWith(".xlsx")) {
                const response = await fetch("/api/v1/workforce/position-excel/parse", {
                  method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/octet-stream" }, body: file,
                })
                if (!response.ok) throw new ApiClientError(response, await response.json().catch(() => null))
                text = (await response.json() as { csv: string }).csv
              } else if (file.name.toLowerCase().endsWith(".csv")) text = await file.text()
              else throw new Error("请选择.xlsx或.csv文件")
              const parsed = parseCsv(text)
              if (sequence !== readSequence.current) return
              const allowed =
                kind === "jobs"
                  ? [
                      "code",
                      "name",
                      "duty_code",
                      "subclass_code",
                      "grade_ranges",
                      "status",
                      "effective_from",
                      "effective_to",
                      "change_reason",
                      "notes",
                    ]
                  : [
                      "dimension_type",
                      "code",
                      "name",
                      "parent_dimension_type",
                      "parent_dimension_code",
                      "sort_order",
                      "status",
                      "effective_from",
                      "effective_to",
                      "change_reason",
                      "notes",
                    ]
              const unknown = Object.keys(parsed[0] ?? {}).filter(
                (key) => !allowed.includes(key),
              )
              if (unknown.length)
                throw new Error(`未知列：${unknown.join("、")}`)
              if (!parsed.length || parsed.length > 500)
                throw new Error("请提供1～500行")
              setRows(
                parsed.map(({ sort_order, grade_ranges, ...row }) => {
                  if (
                    dimensionType &&
                    row.dimension_type &&
                    row.dimension_type !== dimensionType
                  )
                    throw new Error("文件资料类型与当前分类不一致")
                  return {
                    ...Object.fromEntries(
                      Object.entries(row).filter(([, v]) => v !== ""),
                    ),
                    ...(dimensionType ? { dimension_type: dimensionType } : {}),
                    ...(sort_order ? { sort_order: Number(sort_order) } : {}),
                    ...(grade_ranges
                      ? { grade_ranges: JSON.parse(grade_ranges) as unknown }
                      : {}),
                  }
                }),
              )
            } catch (err) {
              if (sequence === readSequence.current)
                setError(err instanceof Error ? err.message : "文件读取失败")
            } finally {
              if (sequence === readSequence.current) setReading(false)
            }
          }}
        />
        {error && <Alert type="error" title={error} />}
        <p>已读取 {rows.length} 行</p>
        {result && (
          <>
            <p>
              有效 {result.valid} / {result.total}
            </p>
            <Table
              rowKey={(r) => `${r.row}-${r.code}`}
              size="small"
              dataSource={result.errors}
              columns={[
                { title: "行", dataIndex: "row" },
                { title: "问题", dataIndex: "message" },
              ]}
            />
          </>
        )}
      </Modal>
    </>
  )
}
