// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Alert, Button, Empty, Form, Input, Modal, Table, Tag, Typography } from "antd"
import { useCallback, useEffect, useState } from "react"

import { lifecycleApi } from "./api"
import type { Candidate } from "./types"

// 候选人按人维护；独立页面不加载应聘记录或招聘需求。
export function CandidatePanel({ token, canAdmin }: { readonly token: string; readonly canAdmin: boolean }) {
  const [candidates, setCandidates] = useState<readonly Candidate[]>([])
  const [candidateOpen, setCandidateOpen] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [candidateForm] = Form.useForm()

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setCandidates((await lifecycleApi.candidates(token)).items)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "候选人加载失败")
    } finally {
      setLoading(false)
    }
  }, [token])
  useEffect(() => { void load() }, [load])

  async function createCandidate(values: Record<string, string>): Promise<void> {
    setSaving(true)
    setError(null)
    try {
      await lifecycleApi.createCandidate(token, {
        display_name: values.display_name,
        contact_payload: { mobile: values.mobile?.trim() || null, email: values.email?.trim() || null },
      })
      candidateForm.resetFields()
      setCandidateOpen(false)
      await load()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "候选人创建失败")
    } finally {
      setSaving(false)
    }
  }

  async function deactivateCandidate(candidate: Candidate): Promise<void> {
    const reason = window.prompt("请输入停用候选人的原因")?.trim()
    if (!reason) return
    setSaving(true)
    try {
      await lifecycleApi.updateCandidate(token, candidate.id, { status: "inactive", change_reason: reason })
      await load()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "候选人停用失败")
    } finally {
      setSaving(false)
    }
  }

  return <div className="lifecycle-panel-stack">
    {error && !candidateOpen && <Alert closable={{ onClose: () => setError(null) }} type="error" showIcon title={error} />}
    <div className="panel-heading">
      <div>
        <Typography.Title level={4}>候选人</Typography.Title>
        <Typography.Text type="secondary">按人维护档案和联系方式；同一人投递多个职位只保留一份候选人档案。</Typography.Text>
      </div>
      {canAdmin && <Button type="primary" onClick={() => {setError(null);setCandidateOpen(true)}}>新建候选人</Button>}
    </div>
    <Table
      size="small"
      loading={loading}
      rowKey="id"
      dataSource={[...candidates]}
      locale={{ emptyText: <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无候选人" /> }}
      columns={[
        { title: "候选人编号", dataIndex: "candidate_number", width: 160 },
        { title: "姓名", dataIndex: "display_name" },
        { title: "手机", render: (_value, row) => String(row.contact_payload.mobile ?? "—") },
        { title: "邮箱", render: (_value, row) => String(row.contact_payload.email ?? "—") },
        { title: "状态", dataIndex: "status", width: 100, render: (value) => <Tag color={value === "active" ? "processing" : value === "converted" ? "success" : "default"}>{value}</Tag> },
        { title: "人员档案", dataIndex: "linked_person_id", ellipsis: true, render: (value) => value ?? "—" },
        { title: "操作", width: 100, render: (_value, row) => canAdmin && row.status === "active" ? <Button type="link" size="small" danger loading={saving} onClick={() => void deactivateCandidate(row)}>停用</Button> : null },
      ]}
    />

    <Modal title="新建候选人" open={candidateOpen} okText="保存" confirmLoading={saving} onOk={() => candidateForm.submit()} onCancel={() => setCandidateOpen(false)}>
      {error&&<Alert type="error" showIcon title={error}/>}
      <p>手机号、邮箱至少填写一项，系统会分别查重。</p>
      <Form form={candidateForm} layout="vertical" requiredMark={false} onFinish={(values) => void createCandidate(values)}>
        <Form.Item label="姓名" name="display_name" rules={[{ required: true }]}><Input /></Form.Item>
        {/* 仅有邮箱也可建档；手机号不再是后台建档的必填项。 */}
        <Form.Item label="手机" name="mobile" dependencies={["email"]} rules={[({getFieldValue})=>({validator:(_,v)=>v?.trim()||getFieldValue("email")?.trim()?Promise.resolve():Promise.reject(new Error("请填写手机号或邮箱"))})]}><Input type="tel"/></Form.Item>
        <Form.Item label="邮箱" name="email" rules={[{ type:"email",transform:v=>v?.trim(),message:"请输入有效邮箱" }]}><Input type="email"/></Form.Item>
      </Form>
    </Modal>
  </div>
}
