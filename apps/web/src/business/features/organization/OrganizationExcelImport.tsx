// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 操作组支持换行与8px间距，统一主次及行操作按钮。
import { Alert, Button, Input, Modal, Space, Table } from "antd"
import { useState } from "react"

interface ImportResult {
  total: number
  valid: number
  errors: { row: number; message: string }[]
  committed: boolean
}

// ORG-IMPORT-20261118: real XLSX; explicit preview and atomic confirmation, no auto-upload.
export function OrganizationExcelImport({ token, onDone }: { token: string; onDone: () => void }) {
  const [open, setOpen] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<ImportResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function checked(response: Response) {
    if (!response.ok) {
      const data = await response.json().catch(() => null)
      throw new Error(data?.error?.message ?? data?.message ?? `请求失败 (${response.status})`)
    }
    return response
  }

  async function download() {
    setBusy(true)
    setError(null)
    try {
      const response = await checked(await fetch("/api/v1/organization-excel/template", {
        headers: { Authorization: `Bearer ${token}` },
      }))
      const url = URL.createObjectURL(await response.blob())
      const link = document.createElement("a")
      link.href = url
      link.download = "部门导入模板.xlsx"
      link.click()
      URL.revokeObjectURL(url)
    } catch (e) {
      setError(e instanceof Error ? e.message : "下载失败")
    } finally { setBusy(false) }
  }

  async function submit(dryRun: boolean) {
    if (!file) return
    setBusy(true)
    setError(null)
    try {
      const response = await checked(await fetch(`/api/v1/organization-excel/import?dry_run=${dryRun}`, {
        method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" },
        body: file,
      }))
      const next: ImportResult = await response.json()
      setResult(next)
      if (next.committed) { setOpen(false); onDone() }
    } catch (e) {
      setResult(null)
      setError(e instanceof Error ? e.message : "导入失败")
    } finally { setBusy(false) }
  }

  return <>
    <Button onClick={() => { setOpen(true); setFile(null); setResult(null); setError(null) }}>Excel导入</Button>
    <Modal title="部门Excel导入" open={open} width={760} destroyOnHidden
      onCancel={() => { if (!busy) setOpen(false) }}
      footer={<Space wrap size={8}>
        <Button disabled={busy} onClick={() => setOpen(false)}>取消</Button>
        <Button disabled={!file || busy} onClick={() => void submit(true)}>校验预览</Button>
        <Button type="primary" loading={busy} disabled={busy || !result || result.errors.length > 0 || !result.total}
          onClick={() => void submit(false)}>确认导入</Button>
      </Space>}>
      <p>仅新增，不覆盖已有部门。最多500行、4MiB；父级关联由表格明确填写。法人公司、负责人等关联请创建后维护。</p>
      <Button disabled={busy} onClick={() => void download()}>下载Excel模板</Button>
      <Input aria-label="选择部门Excel文件" type="file" accept=".xlsx" disabled={busy}
        onChange={e => {
          setResult(null); setError(null); setFile(null)
          const next = e.target.files?.[0]
          if (!next) return
          if (!next.name.toLowerCase().endsWith(".xlsx") || next.size > 4 * 1024 * 1024) {
            setError("请选择不超过4MiB的.xlsx文件"); return
          }
          setFile(next)
        }} />
      {error && <Alert type="error" title={error} showIcon />}
      {result && <>
        <p>通过 {result.valid} / {result.total} 行；有错误时整批不写入。</p>
        <Table rowKey="row" size="small" dataSource={result.errors}
          columns={[{ title: "Excel行号", dataIndex: "row" }, { title: "错误原因", dataIndex: "message" }]} />
      </>}
    </Modal>
  </>
}
