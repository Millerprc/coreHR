// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { businessTimestamp } from "../../../shared/businessDate"
import { Alert, Button, Space, Table, Typography } from "antd"
import { useCallback, useEffect, useRef, useState } from "react"
import { apiDownload, apiRequest, ApiClientError } from "../../client"

interface Attachment {
  readonly id: string
  readonly filename: string
  readonly content_type: string
  readonly size_bytes: number
  readonly created_at: string
}
interface Props { readonly token: string; readonly personId: string; readonly canAdmin: boolean }
const MAX_SIZE = 10 * 1024 * 1024
const TYPES: Readonly<Record<string, string>> = {
  pdf: "application/pdf", docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  txt: "text/plain", jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png",
}

// PEOPLE-RESUME-20261201: “其他”只保存人员附件，直传本地服务，不调用外部解析或云存储。
export function PersonAttachmentPanel(props: Props) {
  return <AttachmentContent key={`${props.token}:${props.personId}:${props.canAdmin}`} {...props} />
}

function AttachmentContent({ token, personId, canAdmin }: Props) {
  const endpoint = `/api/v1/workforce/persons/${personId}/attachments`
  const [items, setItems] = useState<Attachment[]>([])
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState(false)
  const inFlight = useRef(false)
  const alive = useRef(true)
  const sequence = useRef(0)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => { alive.current = true; return () => { alive.current = false } }, [])
  const load = useCallback(async () => {
    const current = ++sequence.current
    setLoading(true); setError(null)
    try {
      const result = await apiRequest<Attachment[]>(endpoint, token)
      if (current === sequence.current) setItems(result)
    } catch (caught) {
      if (current === sequence.current) setError(caught instanceof Error ? caught.message : "附件加载失败")
    } finally { if (current === sequence.current) setLoading(false) }
  }, [endpoint, token])
  useEffect(() => { void load(); return () => { sequence.current += 1 } }, [load])

  function selectFile(selected: File | undefined) {
    setError(null); setFile(null)
    if (!selected) return
    if (!TYPES[selected.name.split(".").pop()?.toLowerCase() ?? ""]) {
      setError("支持PDF、DOCX、TXT、JPG、PNG格式"); return
    }
    if (selected.size === 0 || selected.size > MAX_SIZE) {
      setError("附件不能为空且不能超过10MiB"); return
    }
    setFile(selected)
  }

  async function upload() {
    if (!file || !canAdmin || inFlight.current) return
    inFlight.current = true; setBusy(true); setError(null)
    try {
      const contentType = TYPES[file.name.split(".").pop()!.toLowerCase()]
      const response = await fetch(endpoint, {
        // 文件名放请求头，避免进入服务器URL访问日志。
        method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": contentType, "X-Filename": encodeURIComponent(file.name) }, body: file,
      })
      if (!response.ok) throw new ApiClientError(response, await response.json().catch(() => null))
      setFile(null)
      if (input.current) input.current.value = ""
      await load()
    } catch (caught) { setError(caught instanceof Error ? caught.message : "附件上传失败") }
    finally { inFlight.current = false; setBusy(false) }
  }

  async function download(item: Attachment) {
    if (inFlight.current) return
    inFlight.current = true; setBusy(true); setError(null)
    try {
      // 文件原件读取仍由后端校验敏感明文权限并审计；不在网页内执行附件内容。
      const { blob } = await apiDownload(`${endpoint}/${item.id}/download?reason=${encodeURIComponent("员工档案附件下载")}`, token)
      // 切换人员或撤销权限后，不执行上一上下文的文件下载副作用。
      if (!alive.current) return
      const url = URL.createObjectURL(blob)
      const link = document.createElement("a")
      try {
        link.href = url; link.download = item.filename
        document.body.appendChild(link); link.click()
      } finally { link.remove(); URL.revokeObjectURL(url) }
    } catch (caught) { setError(caught instanceof Error ? caught.message : "附件下载失败") }
    finally { inFlight.current = false; setBusy(false) }
  }

  return <section aria-label="人员附件">
    <Typography.Paragraph>附件仅保存在本机部署的加密存储中。支持PDF、DOCX、TXT、JPG、PNG，单文件最大10MiB。</Typography.Paragraph>
    {error && <Alert type="error" title={error} showIcon />}
    <Space wrap size={8} className="tab-actions">
      <Button disabled={busy || loading} onClick={() => void load()}>刷新</Button>
      {canAdmin && <>
        <input ref={input} type="file" aria-label="选择人员附件" accept=".pdf,.docx,.txt,.jpg,.jpeg,.png" disabled={busy} onChange={(event) => selectFile(event.target.files?.[0])} />
        <Button aria-label="上传附件" type="primary" loading={busy} disabled={!file || loading} onClick={() => void upload()}>上传附件</Button>
      </>}
    </Space>
    <Table rowKey="id" loading={loading} dataSource={items} columns={[
      { title: "文件名称", dataIndex: "filename" },
      { title: "大小", dataIndex: "size_bytes", render: (value: number) => `${(value / 1024).toFixed(1)} KiB` },
      { title: "上传时间", dataIndex: "created_at", render: (value: string) => businessTimestamp(value) },
      { title: "操作", render: (_value, item) => canAdmin ? <Button type="link" size="small" disabled={busy} onClick={() => void download(item)}>下载</Button> : "—" },
    ]} />
  </section>
}
