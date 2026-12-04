// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 操作按钮可换行，成功提示不占用页头按钮行。
import { Alert, Button, Input, message, Modal, Space, Table } from "antd"
import { useRef, useState } from "react"

import { apiDownload, ApiClientError } from "../../client"

interface ImportResult {
  readonly total: number
  readonly valid: number
  readonly errors: readonly { row: number; field?: string; message: string }[]
  readonly committed: boolean
}

const MAX_FILE_BYTES = 4 * 1024 * 1024

// EMP-IMPORT-20261130: error fields match the downloadable bilingual template, not internal names.
const FIELD_LABELS: Readonly<Record<string, string>> = {
  employee_number: "员工编码", legal_name: "员工姓名", organization: "所属组织", job: "所属职位",
  legal_entity: "劳动关系法人公司", employee_type: "员工类型", employment_status: "任职状态",
  is_primary: "主要任职", operation: "变动操作", change_type: "变动类型", change_reason: "变动原因",
  national_id: "身份证号码", passport_number: "护照号码", passport_country: "护照签发国家",
  gender_code: "性别", birth_date: "出生日期", hire_date: "入职日期", first_work_date: "参加工作时间",
  level: "职级", grade: "职等", notes: "描述", effective_from: "生效日期", end_date: "离职日期",
  phone: "手机号码", nickname: "昵称", display_name: "显示姓名",
}

// EMP-IMPORT-20261130: initialization only; preview never commits and changing files invalidates approval.
// Keep sensitive CSV contents in memory only; send directly to the configured local service.
export function EmployeeImport({ token, onDone }: { token: string; onDone: () => void }) {
  const [open, setOpen] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const requestInFlight = useRef(false)
  const [result, setResult] = useState<ImportResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [messageApi, messageContext] = message.useMessage()
  const canCommit = Boolean(file && result && !result.committed && result.total > 0
    && result.valid === result.total && result.errors.length === 0)

  function startRequest(): boolean {
    if (requestInFlight.current) return false
    requestInFlight.current = true
    setBusy(true)
    setError(null)
    return true
  }

  function finishRequest(): void {
    requestInFlight.current = false
    setBusy(false)
  }

  async function download(): Promise<void> {
    if (!startRequest()) return
    try {
      const { blob } = await apiDownload("/api/v1/employee-import/template", token)
      const url = URL.createObjectURL(blob)
      const link = document.createElement("a")
      try {
        link.href = url
        // EXCEL-OPTIONS-20261201: Excel retains server-generated reference dropdowns.
        link.download = "员工导入模板.xlsx"
        document.body.appendChild(link)
        link.click()
      } finally {
        link.remove()
        URL.revokeObjectURL(url)
      }
    } catch (caught) {
      setError(caught instanceof ApiClientError ? caught.message : "模板下载失败，请重试")
    } finally { finishRequest() }
  }

  async function submit(dryRun: boolean): Promise<void> {
    if (!file || (!dryRun && !canCommit) || !startRequest()) return
    setResult(null)
    try {
      const response = await fetch(`/api/v1/employee-import/import?dry_run=${dryRun}`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/octet-stream" },
        body: file,
      })
      if (!response.ok) {
        throw new ApiClientError(response, await response.json().catch(() => null))
      }
      const next = await response.json() as ImportResult
      setResult(next)
      if (!dryRun && next.committed) {
        void messageApi.success(`已成功导入 ${next.total} 名员工`)
        setFile(null)
        setResult(null)
        setOpen(false)
        onDone()
      }
    } catch (caught) {
      setResult(null)
      setError(caught instanceof ApiClientError ? caught.message : "请求失败，请重新校验后再试；如已提交，请先核对人员列表")
    } finally { finishRequest() }
  }

  return <>
    <Button onClick={() => {
      setFile(null); setResult(null); setError(null); messageApi.destroy(); setOpen(true)
    }}>导入员工</Button>
    {messageContext}
    <Modal title="员工初始化导入" open={open} width={800} destroyOnHidden
      closable={!busy} keyboard={!busy}
      onCancel={() => { if (!requestInFlight.current) { setOpen(false); setFile(null); setResult(null) } }}
      footer={<Space wrap size={8}>
        <Button disabled={busy} onClick={() => { setOpen(false); setFile(null); setResult(null) }}>取消</Button>
        <Button disabled={busy || !file} onClick={() => void submit(true)}>校验预览</Button>
        <Button aria-label="确认导入" aria-busy={busy} type="primary" disabled={busy || !canCommit}
          onClick={() => void submit(false)}>确认导入</Button>
      </Space>}>
      <p>仅初始化新增，不覆盖已有员工，不执行调岗或离职流程。最多500行、4MiB；有错误时整批不写入。</p>
      <p>工号须按文本填写6位数字，保留前导零。劳动关系法人公司、所属组织、所属职位、员工类型为必填；法人公司、组织、职位支持编号或唯一名称。</p>
      <p>员工类型与任职状态分别填写。任职状态：待入职／在职／离职，离职须填写离职日期；职级与职等须同时填写或同时留空，例如 P7／2。Nickname为独立昵称，不覆盖员工姓名。</p>
      <p>表头支持中文、英文或中文(english)。证件及联系方式仅发送至当前部署的系统服务，不在此窗口展示原文。</p>
      <p>Excel模板含当前已启用资料下拉；名称见选项参考。资料变化后请重新下载，导入仍按生效日期校验。兼容旧CSV。</p>
      <Button disabled={busy} onClick={() => void download()}>下载Excel模板</Button>
      <Input key={String(open)} aria-label="选择员工导入文件" type="file" accept=".csv,.xlsx" disabled={busy}
        onChange={(event) => {
          setFile(null); setResult(null); setError(null)
          const next = event.target.files?.[0]
          if (!next) return
          if (!/\.(csv|xlsx)$/i.test(next.name) || next.size > MAX_FILE_BYTES || next.size === 0) {
            setError("请选择非空且不超过4MiB的.xlsx或.csv文件")
            return
          }
          setFile(next)
        }} />
      {error && <Alert type="error" title={error} showIcon />}
      {result && <>
        <p>通过 {result.valid} / {result.total} 行；{result.errors.length ? "请修改以下错误后重新校验。" : "请核对后点击确认导入。"}</p>
        <Table size="small" dataSource={result.errors.map((item, index) => ({ ...item, key: index }))}
          columns={[{ title: "文件行号", dataIndex: "row", width: 100 },
            { title: "字段", dataIndex: "field", width: 150, render: (value: string | undefined) => value ? FIELD_LABELS[value] ?? value : "—" },
            { title: "错误原因", dataIndex: "message" }]} />
      </>}
    </Modal>
  </>
}
