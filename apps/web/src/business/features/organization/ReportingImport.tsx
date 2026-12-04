// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { Alert, Button, Input, message, Modal, Space, Table } from "antd"
import { useRef, useState } from "react"
import { apiDownload, ApiClientError } from "../../client"

interface ImportResult {
  readonly total_rows: number
  readonly valid_rows: number
  readonly imported_rows: number
  readonly errors: readonly { row: number; field: string; message: string }[]
}
const BASE = "/api/v1/workforce/reporting-relations"

// REPORTING-IMPORT-20261201: Explicit preview then atomic import; files stay in memory,
// changing files invalidates approval, and the server revalidates before writing.
export function ReportingImport({ token, onDone }: { token: string; onDone: () => void }) {
  const [open, setOpen] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<ImportResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const locked = useRef(false)
  const [messageApi, messageContext] = message.useMessage()
  const canCommit = Boolean(file && result && result.total_rows > 0
    && result.valid_rows === result.total_rows && !result.errors.length && !result.imported_rows)

  function start(): boolean {
    if (locked.current) return false
    locked.current = true
    setBusy(true); setError(null)
    return true
  }
  function finish(): void { locked.current = false; setBusy(false) }
  function close(): void {
    if (locked.current) return
    setOpen(false); setFile(null); setResult(null); setError(null)
  }

  async function download(): Promise<void> {
    if (!start()) return
    try {
      const { blob } = await apiDownload(`${BASE}/import-template`, token)
      const url = URL.createObjectURL(blob)
      const link = document.createElement("a")
      try {
        link.href = url; link.download = "汇报关系导入模板.xlsx"
        document.body.appendChild(link); link.click()
      } finally { link.remove(); URL.revokeObjectURL(url) }
    } catch (caught) {
      setError(caught instanceof ApiClientError ? caught.message : "模板下载失败，请重试")
    } finally { finish() }
  }

  async function submit(preview: boolean): Promise<void> {
    if (!file || (!preview && !canCommit) || !start()) return
    setResult(null)
    try {
      // REPORTING-IMPORT-20261201: Only the format belongs in access logs, never the user's filename.
      const uploadName = file.name.toLowerCase().endsWith(".xlsx") ? "reporting-import.xlsx" : "reporting-import.csv"
      const response = await fetch(`${BASE}/import-${preview ? "preview" : "confirm"}?filename=${uploadName}`, {
        method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/octet-stream" }, body: file,
      })
      if (!response.ok) throw new ApiClientError(response, await response.json().catch(() => null))
      const next = await response.json() as ImportResult
      setResult(next)
      if (!preview && next.imported_rows > 0) {
        void messageApi.success(`已成功导入 ${next.imported_rows} 条汇报关系`)
        setOpen(false); setFile(null); setResult(null)
        onDone()
      }
    } catch (caught) {
      setResult(null)
      setError(caught instanceof ApiClientError ? caught.message
        : "请求失败，请重新校验后再试；如已提交，请先核对汇报关系列表")
    } finally { finish() }
  }

  return <>
    <Button onClick={() => {
      setFile(null); setResult(null); setError(null); messageApi.destroy(); setOpen(true)
    }}>导入汇报关系</Button>
    {messageContext}
    <Modal title="汇报关系导入" open={open} width={800} destroyOnHidden
      mask={{ closable: false }} closable={!busy} keyboard={!busy} onCancel={close}
      footer={<Space wrap size={8}>
        <Button disabled={busy} onClick={close}>取消</Button>
        <Button disabled={busy || !file} onClick={() => void submit(true)}>校验预览</Button>
        <Button type="primary" aria-busy={busy} disabled={busy || !canCommit}
          onClick={() => void submit(false)}>确认导入</Button>
      </Space>}>
      <p>仅新增，不覆盖已有汇报关系。支持Excel（.xlsx）和CSV，最多500行、4MiB；有错误时整批不写入。</p>
      <p>上下级填写已有员工的6位工号（按文本填写，保留前导零）；不使用姓名匹配。关系类型填写直属／实线／direct或虚线／dotted。</p>
      <p>生效日期必填，失效日期留空表示长期有效；日期格式为YYYY-MM-DD，失效日期当天不再生效。表头支持中文、英文或中文(english)。</p>
      <Button disabled={busy} onClick={() => void download()}>下载Excel模板</Button>
      <Input key={String(open)} type="file" accept=".csv,.xlsx" aria-label="选择汇报关系文件" disabled={busy}
        onChange={(event) => {
          if (locked.current) return
          setFile(null); setResult(null); setError(null)
          const next = event.target.files?.[0]
          if (!next) return
          if (!/\.(csv|xlsx)$/i.test(next.name) || next.size === 0 || next.size > 4 * 1024 * 1024) {
            setError("请选择非空且不超过4MiB的.csv或.xlsx文件")
            return
          }
          setFile(next)
        }} />
      {error && <Alert type="error" title={error} showIcon />}
      {result && <>
        <p>通过 {result.valid_rows} / {result.total_rows} 行；{result.errors.length ? "请修改以下错误后重新校验。" : "请核对后点击确认导入。"}</p>
        <Table size="small" dataSource={result.errors.map((item, key) => ({ ...item, key }))}
          columns={[{ title: "文件行号", dataIndex: "row", width: 100 },
            { title: "字段", dataIndex: "field", width: 160 },
            { title: "错误原因", dataIndex: "message" }]} />
      </>}
    </Modal>
  </>
}
