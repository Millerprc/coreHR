// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { Alert, Button, Drawer, Input, Modal, Space, Typography } from "antd"
import { useRef, useState } from "react"
import { ApiClientError } from "../../client"
import { bpmsApi, type Submission, type Task } from "./api"
import { BusinessEffectStatus } from "./BusinessEffectStatus"
import { canEditApprovalField } from "./designer"
import { FormRenderer } from "./FormRenderer"

// PLT-HOME: 首页与流程中心共用节点权限、业务回写摘要、模拟签署提示和审批提交。
export function ApprovalDetailDrawer({ token, detail, task, title = "申请详情", messageNotice, onClose, onDecided, onStale }: {
  token: string; detail: Submission; task: Task | null; title?: string; messageNotice?: string
  onClose: () => void; onDecided: () => void; onStale: () => void
}) {
  const [values, setValues] = useState<Record<string, unknown>>({})
  const [comment, setComment] = useState("")
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  const [stale, setStale] = useState(false)
  const submitting = useRef(false)
  const node = detail.definition.nodes.find(n => n.id === task?.node_code)
  const permissions = Object.fromEntries(detail.definition.fields.map(field => {
    const rule = node?.field_permissions[field.key]
    const editable = rule === "edit" && node?.type !== "simulated_signature" && canEditApprovalField(detail.definition.adapter, field)
    return [field.key, rule === "hidden" ? "hidden" : editable ? "edit" : "readonly"]
  }))
  const close = () => {
    if (submitting.current) return
    if (Object.keys(values).length || comment) {
      Modal.confirm({title:"放弃尚未提交的审批修改？",okText:"放弃",cancelText:"继续办理",onOk:onClose})
    } else onClose()
  }
  async function decide(decision: "approve" | "reject") {
    if (!task || submitting.current || stale) return
    submitting.current = true
    setBusy(true); setError("")
    try {
      await bpmsApi.decide(token, detail.id, task.task_id, decision, comment, values)
      onDecided()
    } catch (e) {
      setError(e instanceof Error ? e.message : "审批处理失败")
      if (e instanceof ApiClientError && [403,404,409].includes(e.status)) {setStale(true); onStale()}
    } finally {submitting.current = false; setBusy(false)}
  }
  return <Drawer open title={title} onClose={close} size="large" footer={<Space style={{display:"flex",justifyContent:"flex-end"}}>
    <Button disabled={busy} onClick={close}>关闭</Button>
    {task && <><Button disabled={busy || stale} onClick={()=>void decide("reject")}>驳回</Button>
      <Button type="primary" loading={busy} disabled={stale} onClick={()=>void decide("approve")}>{node?.type==="simulated_signature"?"确认模拟签署":"同意"}</Button></>}
  </Space>}>
    {messageNotice && <Alert type="warning" showIcon title={messageNotice}/>}
    {error && <Alert type="error" showIcon title={error}/>}
    <BusinessEffectStatus detail={detail}/>
    <Typography.Paragraph type="secondary">状态：{detail.status} · 版本：{detail.version_id}</Typography.Paragraph>
    {node && <Alert type="info" showIcon title={`等待你办理 / ${node.label || node.id}`}/>}
    {node?.type==="simulated_signature" && <Alert type="warning" title="此节点仅模拟签署，不产生真实电子签名或法律签署效果。"/>}
    <Typography.Title level={5}>申请内容</Typography.Title>
    <FormRenderer token={token} labels={detail.value_labels} definition={detail.definition} values={{...detail.values,...values}}
      onChange={next=>setValues(Object.fromEntries(Object.entries(next).filter(([key])=>permissions[key]==="edit")))}
      permissions={permissions} disabled={!task || busy || stale}/>
    {task && <><Typography.Title level={5}>审批意见</Typography.Title><Input.TextArea aria-label="审批意见" value={comment}
      rows={4} disabled={busy || stale} onChange={e=>setComment(e.target.value)} placeholder="填写本次办理意见"/></>}
  </Drawer>
}
