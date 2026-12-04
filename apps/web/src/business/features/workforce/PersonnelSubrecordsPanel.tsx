// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 操作组支持换行与8px间距，统一主次及行操作按钮。

import { businessDate } from "../../../shared/businessDate"
import { Alert, Button, Checkbox, Divider, Form, Input, Modal, Popconfirm, Select, Space, Switch, Table, Tabs, Tag, Typography } from "antd"
import { useCallback, useEffect, useRef, useState } from "react"
import { Plus } from "lucide-react"

import { workforceApi } from "./api"
import type { PersonnelSubrecords } from "./types"
import { ResumeExperiencePanel } from "./ResumeExperiencePanel"
import { FixedContactField, selectContact } from "./FixedContactFields"


type CreateAction = "document" | "contact" | "address" | "emergency" | "education" | "work" | "family" | null

const contactLabels = {personal_phone:"个人手机号", personal_email:"个人邮箱", work_phone:"工作电话", work_email:"工作邮箱"}

interface RevealTarget {
  readonly recordType: string
  readonly recordId: string
  readonly fieldCode: string
  readonly label: string
}

interface RecordActionTarget {
  readonly recordType: string
  readonly resourcePath: string
  readonly recordId: string
  readonly label: string
  readonly currentEffectiveTo: string | null
  readonly initialValues: Readonly<Record<string, unknown>>
}

interface PersonnelSubrecordsPanelProps {
  readonly canEditPersonalContacts?: boolean
  readonly autoReveal?: boolean
  readonly asOf?: string
  readonly section?: "sensitive" | "work" | "project" | "education" | "family"
  readonly token: string
  readonly personId: string
  readonly canAdmin: boolean
}


const emptyData: PersonnelSubrecords = {
  documents: [],
  contacts: [],
  addresses: [],
  educationRecords: [],
  workExperiences: [],
  familyMembers: [],
}


export function PersonnelSubrecordsPanel(props: PersonnelSubrecordsPanelProps) {
  // PEOPLE-RESUME-20261201: 一级经历入口只加载对应资源，不旁读证件或联系方式。
  if (props.section && props.section !== "sensitive" && props.section !== "family") return <ResumeExperiencePanel key={`${props.token}:${props.personId}:${props.section}:${props.canAdmin}`} token={props.token} personId={props.personId} canAdmin={props.canAdmin} kind={props.section} />
  return <SubrecordsContent key={`${props.token}:${props.personId}:${props.section}:${props.canAdmin}:${props.autoReveal}:${props.asOf}:${props.canEditPersonalContacts}`} {...props} />
}

// 基础信息内直接展示有权查看的字段，复用服务端逐字段授权和读取审计；明文只留在挂载的单元格内。
function PlainArchiveValue({token,personId,target}:{token:string;personId:string;target:RevealTarget}) {
  const {recordType,recordId,fieldCode} = target
  const [value,setValue] = useState<string | null>(null)
  const [failed,setFailed] = useState(false)
  const [attempt,setAttempt] = useState(0)
  useEffect(() => {
    let active = true
    setValue(null); setFailed(false)
    workforceApi.revealSensitiveValue(token,personId,recordType,recordId,fieldCode,"员工档案基础信息页展示")
      .then(result => { if (active) setValue(result.value) })
      .catch(() => { if (active) setFailed(true) })
    return () => { active = false }
  },[token,personId,recordType,recordId,fieldCode,attempt])
  return failed ? <span>未能读取 <Button type="link" size="small" onClick={() => setAttempt(n => n+1)}>重试</Button></span> : <span>{value ?? "读取中…"}</span>
}

function SubrecordsContent({ token, personId, canAdmin, section, autoReveal, asOf, canEditPersonalContacts = false }: PersonnelSubrecordsPanelProps) {
  const [data, setData] = useState<PersonnelSubrecords>(emptyData)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [action, setAction] = useState<CreateAction>(null)
  const [showOtherContacts, setShowOtherContacts] = useState(false)
  const contactRead = useRef(0)
  const [revealTarget, setRevealTarget] = useState<RevealTarget | null>(null)
  const [revealedValue, setRevealedValue] = useState<string | null>(null)
  const [recordActionTarget, setRecordActionTarget] = useState<RecordActionTarget | null>(null)
  const [recordAction, setRecordAction] = useState<"correct" | "expire" | null>(null)
  const [form] = Form.useForm()
  const [revealForm] = Form.useForm()
  const [recordActionForm] = Form.useForm()

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [documents, contacts, addresses, educationRecords, workExperiences, familyMembers] = await Promise.all([
        section === "family" ? Promise.resolve([]) : workforceApi.personDocuments(token, personId),
        section === "family" ? Promise.resolve([]) : workforceApi.personContacts(token, personId),
        section === "family" ? Promise.resolve([]) : workforceApi.personAddresses(token, personId),
        section ? Promise.resolve([]) : workforceApi.educationRecords(token, personId),
        section ? Promise.resolve([]) : workforceApi.workExperiences(token, personId),
        workforceApi.familyMembers(token, personId),
      ])
      setData({ documents, contacts, addresses, educationRecords, workExperiences, familyMembers })
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "人员子档案加载失败")
    } finally {
      setLoading(false)
    }
  }, [personId, token, section])

  useEffect(() => { void load() }, [load])
  async function refreshContacts() {
    const sequence = ++contactRead.current
    try {
      const contacts = await workforceApi.personContacts(token,personId)
      if (sequence === contactRead.current) setData(d => ({...d, contacts}))
    } catch {
      if (sequence === contactRead.current) setError("联系方式已保存，但最新资料未能加载。请重新打开档案。")
    }
  }

  // 两个入口共享同一条家庭成员记录，不复制姓名和电话；取消标记不失效、不删除成员。
  const today = businessDate()
  const day = asOf || today
  const fixed = (["personal_phone", "personal_email"] as const).map(kind => ({ kind, ...selectContact(data.contacts, kind, day) }))
  const workContacts = data.contacts.filter(r => r.contact_type === "work_phone" || r.contact_type === "work_email")
  const otherPersonal = data.contacts.filter(r => r.contact_type.startsWith("personal_") && !fixed.some(f => f.record?.id === r.id))
  const currentFamily = data.familyMembers.filter(m => m.effective_from <= today && (!m.effective_to || m.effective_to >= today))
  const emergencyFamily = currentFamily.filter(m => m.is_emergency_contact)
  const availableFamily = currentFamily.filter(m => !m.is_emergency_contact)

  async function unmarkFamily(memberId: string) {
    setSaving(true)
    try {
      await workforceApi.updateSensitiveRecord(token,personId,"family-members",memberId,
        {is_emergency_contact:false,change_reason:"从紧急联系人中移除，保留家庭成员"})
      await load()
    } catch (caught) { setError(caught instanceof Error ? caught.message : "取消紧急联系人失败") }
    finally { setSaving(false) }
  }

  function openCreate(nextAction: Exclude<CreateAction, null>): void {
    form.resetFields()
    setAction(nextAction)
  }

  async function save(values: Record<string, unknown>): Promise<void> {
    if (!action) return
    setSaving(true)
    setError(null)
    try {
      const commands = {
        document: workforceApi.createPersonDocument,
        contact: workforceApi.createPersonContact,
        address: workforceApi.createPersonAddress,
        emergency: workforceApi.createEmergencyContact,
        education: workforceApi.createEducationRecord,
        work: workforceApi.createWorkExperience,
        family: workforceApi.createFamilyMember,
      }
      // PEOPLE-FAMILY-20261201: 新增可选文本清空后按空值提交，避免空字符串违反后端长度校验。
      const payload = action === "family" ? { ...values, ...Object.fromEntries(["phone", "occupation", "notes"].map((field) => [field, typeof values[field] === "string" && !String(values[field]).trim() ? null : values[field]])) } : values
      await commands[action](token, personId, payload)
      setAction(null)
      form.resetFields()
      await load()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "人员子档案保存失败")
    } finally {
      setSaving(false)
    }
  }

  async function reveal(values: { reason: string }): Promise<void> {
    if (!revealTarget) return
    setSaving(true)
    setError(null)
    try {
      const response = await workforceApi.revealSensitiveValue(
        token,
        personId,
        revealTarget.recordType,
        revealTarget.recordId,
        revealTarget.fieldCode,
        values.reason,
      )
      setRevealedValue(response.value)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "敏感字段读取失败")
    } finally {
      setSaving(false)
    }
  }

  function closeReveal(): void {
    setRevealedValue(null)
    setRevealTarget(null)
    revealForm.resetFields()
  }

  function openRecordAction(target: RecordActionTarget, actionType: "correct" | "expire"): void {
    recordActionForm.resetFields()
    recordActionForm.setFieldsValue({
      ...target.initialValues,
      effective_to: target.currentEffectiveTo ?? undefined,
    })
    setRecordActionTarget(target)
    setRecordAction(actionType)
  }

  async function saveRecordAction(values: Record<string, unknown>): Promise<void> {
    if (!recordActionTarget || !recordAction) return
    setSaving(true)
    setError(null)
    try {
      if (recordAction === "expire") {
        await workforceApi.expireSensitiveRecord(
          token,
          personId,
          recordActionTarget.recordType,
          recordActionTarget.recordId,
          String(values.effective_to),
          String(values.reason),
        )
      } else {
        const changes: Record<string, unknown> = {}
        for (const [field, value] of Object.entries(values)) {
          if (field === "reason" || field.startsWith("clear_") || value === undefined) continue
          const initialValue = field === "effective_to"
            ? recordActionTarget.currentEffectiveTo
            : recordActionTarget.initialValues[field]
          if (value === initialValue || (value === "" && initialValue == null)) continue
          changes[field] = value === "" ? null : value
        }
        // PEOPLE-FAMILY-20261201: 脱敏输入留空不覆盖；只有显式勾选清空才清除旧密文。
        if (recordActionTarget.recordType === "family_member") {
          for (const field of ["phone", "occupation", "notes"]) if (values[`clear_${field}`] === true) changes[field] = null
        }
        if (Object.keys(changes).length === 0) {
          throw new Error("请至少修改一项档案内容")
        }
        await workforceApi.updateSensitiveRecord(
          token,
          personId,
          recordActionTarget.resourcePath,
          recordActionTarget.recordId,
          {
            ...changes,
            change_reason: String(values.reason),
          },
        )
      }
      setRecordAction(null)
      setRecordActionTarget(null)
      recordActionForm.resetFields()
      await load()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "档案记录维护失败")
    } finally {
      setSaving(false)
    }
  }

  const actionCell = (target: RecordActionTarget) => canAdmin ? <Space wrap size={8}>
    <Button type="link" size="small" onClick={() => openRecordAction(target, "correct")}>更正</Button>
    <Button type="link" size="small" danger disabled={Boolean(target.currentEffectiveTo)} onClick={() => openRecordAction(target, "expire")}>失效</Button>
  </Space> : null

  const revealCell = (
    masked: string | null,
    target: RevealTarget,
  ) => section === "sensitive"
    ? masked && autoReveal && !loading
      ? <PlainArchiveValue key={target.recordId+target.fieldCode} token={token} personId={personId} target={target}/>
      : <Typography.Text>{masked || "—"}</Typography.Text>
    : <Space wrap size={8}><Typography.Text>{masked || "—"}</Typography.Text>{masked && canAdmin && <Button type="link" size="small" onClick={() => setRevealTarget(target)}>查看明文</Button>}</Space>

  const createTitles: Record<Exclude<CreateAction, null>, string> = {
    document: "新增证件",
    contact: "新增工作联系方式",
    address: "新增地址",
    emergency: "新增紧急联系人",
    education: "新增教育经历",
    work: "新增工作经历",
    family: "新增家庭成员",
  }

  // 空分组直接在表格占位行添加；有记录时在表尾继续添加，不在标题栏重复放入口。
  function addRow(kind: "contact" | "address" | "emergency", count: number) {
    if (!canAdmin || loading || error) return {}
    const button = <Button type="link" icon={<Plus size={16} aria-hidden="true" />}
      aria-label={createTitles[kind]} onClick={() => openCreate(kind)}>{createTitles[kind].replace("新增","添加")}</Button>
    return count ? { footer: () => button } : { locale: { emptyText: button } }
  }

  const tabs = [
      {
        key: "documents",
        label: `证件 ${data.documents.length}`,
        children: <><Space wrap size={8} className="tab-actions">{canAdmin && <Button type="primary" onClick={() => openCreate("document")}>新增证件</Button>}</Space><Table loading={loading} rowKey="id" pagination={false} dataSource={[...data.documents]} columns={[
          { title: "证件类型", dataIndex: "document_type_code" },
          { title: "证件号码", dataIndex: "masked_document_number", render: (value, row) => revealCell(value, { recordType: "document", recordId: row.id, fieldCode: "document_number", label: "证件号码" }) },
          { title: "签发国家/地区", dataIndex: "issuing_country_code" },
          { title: "有效期", render: (_value, row) => `${row.issue_date || "—"} 至 ${row.expiry_date || "长期"}` },
          { title: "主要证件", dataIndex: "is_primary", render: (value) => value ? <Tag color="blue">是</Tag> : "否" },
          { title: "校验状态", dataIndex: "verification_status" },
          { title: "维护", render: (_value, row) => actionCell({
            recordType: "document",
            resourcePath: "documents",
            recordId: row.id,
            label: "证件",
            currentEffectiveTo: row.effective_to,
            initialValues: {
              document_type_code: row.document_type_code,
              issuing_country_code: row.issuing_country_code,
              issue_date: row.issue_date,
              expiry_date: row.expiry_date,
              is_primary: row.is_primary,
              verification_status: row.verification_status,
              effective_from: row.effective_from,
            },
          }) },
        ]} /></>,
      },
      {
        key: "contacts",
        label: `联系信息 ${data.contacts.length + data.addresses.length + emergencyFamily.length}`,
        children: <>
          <Divider>联系方式</Divider>
          {!loading && !error && <Form layout="vertical" component="div">
            {fixed.map(({kind,record,ambiguous}) => <FixedContactField key={kind + (record?.id ?? "")} kind={kind}
              record={record} ambiguous={ambiguous} token={token} personId={personId} editable={canEditPersonalContacts && !asOf}
              reveal={Boolean(autoReveal)} refresh={refreshContacts} />)}
          </Form>}
          {otherPersonal.length > 0 && <details onToggle={e => setShowOtherContacts(e.currentTarget.open)}><summary>其他个人联系方式记录（{otherPersonal.length}）</summary>
            {showOtherContacts && <Table size="small" rowKey="id" pagination={false} dataSource={otherPersonal} columns={[
              { title: "类型", render: (_, r) => contactLabels[r.contact_type] },
              { title: "内容", render: (_, r) => revealCell(r.masked_contact_value, { recordType: "contact", recordId: r.id, fieldCode: "contact_value", label: "联系方式" }) },
              { title: "主要", render: (_, r) => r.is_primary ? "是" : "否" },
              { title: "生效日期", dataIndex: "effective_from" }, { title: "结束日期", render: (_, r) => r.effective_to || "长期" },
            ]} />}</details>}
          <Table {...addRow("contact",workContacts.length)} loading={loading} rowKey="id" pagination={false} dataSource={workContacts} columns={[
            { title: "类型", dataIndex: "contact_type", render: (v: keyof typeof contactLabels) => contactLabels[v] ?? v },
            { title: "内容", dataIndex: "masked_contact_value", render: (value, row) => revealCell(value, { recordType: "contact", recordId: row.id, fieldCode: "contact_value", label: "联系方式" }) },
            { title: "状态", render: (_value, row) => row.effective_from > businessDate() ? "待生效"
              : row.effective_to && row.effective_to < businessDate() ? "已失效" : "有效" },
            { title: "主要", dataIndex: "is_primary", render: (value) => value ? "是" : "否" },
            { title: "生效日期", dataIndex: "effective_from" },
            { title: "维护", render: (_value, row) => actionCell({
              recordType: "contact",
              resourcePath: "contacts",
              recordId: row.id,
              label: "联系方式",
              currentEffectiveTo: row.effective_to,
              initialValues: {
                contact_type: row.contact_type,
                is_primary: row.is_primary,
                effective_from: row.effective_from,
              },
            }) },
          ]} />
          <Divider>地址</Divider>
          <Table {...addRow("address",data.addresses.length)} loading={loading} rowKey="id" pagination={false} dataSource={[...data.addresses]} columns={[
            { title: "类型", dataIndex: "address_type" },
            { title: "国家/地区", dataIndex: "country_code" },
            { title: "行政区", dataIndex: "region_code", render: (value) => value || "—" },
            { title: "详细地址", dataIndex: "masked_address_detail", render: (value, row) => revealCell(value, { recordType: "address", recordId: row.id, fieldCode: "address_detail", label: "详细地址" }) },
            { title: "维护", render: (_value, row) => actionCell({
              recordType: "address",
              resourcePath: "addresses",
              recordId: row.id,
              label: "地址",
              currentEffectiveTo: row.effective_to,
              initialValues: {
                address_type: row.address_type,
                country_code: row.country_code,
                region_code: row.region_code,
                effective_from: row.effective_from,
              },
            }) },
          ]} />
          <Divider>紧急联系人</Divider>
          <Table {...addRow("emergency",emergencyFamily.length)} loading={loading} rowKey="id" pagination={false} dataSource={emergencyFamily} columns={[
            { title: "姓名", dataIndex: "masked_name", render: (value, row) => revealCell(value, { recordType: "family_member", recordId: row.id, fieldCode: "name", label: "紧急联系人姓名" }) },
            { title: "关系", dataIndex: "relationship_code" },
            { title: "电话", dataIndex: "masked_phone", render: (value, row) => revealCell(value, { recordType: "family_member", recordId: row.id, fieldCode: "phone", label: "紧急联系人电话" }) },
            { title: "维护", render: (_value, row) => canAdmin && <Popconfirm title="取消其紧急联系人身份？"
              okText="确认移除" cancelText="返回" description="家庭成员及其联系方式将保留。" onConfirm={() => unmarkFamily(row.id)}>
              <Button type="link" size="small" disabled={saving}>取消紧急联系人</Button></Popconfirm> },
          ]} />
        </>,
      },
      {
        key: "education",
        label: `教育经历 ${data.educationRecords.length}`,
        children: <><Space wrap size={8} className="tab-actions">{canAdmin && <Button type="primary" onClick={() => openCreate("education")}>新增教育经历</Button>}</Space><Table loading={loading} rowKey="id" pagination={false} dataSource={[...data.educationRecords]} columns={[
          { title: "院校", dataIndex: "masked_institution_name", render: (value, row) => revealCell(value, { recordType: "education", recordId: row.id, fieldCode: "institution_name", label: "院校名称" }) },
          { title: "学历", dataIndex: "education_level_code" },
          { title: "专业", dataIndex: "masked_major_name", render: (value, row) => revealCell(value, { recordType: "education", recordId: row.id, fieldCode: "major_name", label: "专业名称" }) },
          { title: "起止日期", render: (_value, row) => `${row.study_start_date} 至 ${row.study_end_date || "至今"}` },
          { title: "维护", render: (_value, row) => actionCell({
            recordType: "education",
            resourcePath: "education-records",
            recordId: row.id,
            label: "教育经历",
            currentEffectiveTo: row.effective_to,
            initialValues: {
              education_level_code: row.education_level_code,
              study_start_date: row.study_start_date,
              study_end_date: row.study_end_date,
              effective_from: row.effective_from,
            },
          }) },
        ]} /></>,
      },
      {
        key: "work",
        label: `工作经历 ${data.workExperiences.length}`,
        children: <><Space wrap size={8} className="tab-actions">{canAdmin && <Button type="primary" onClick={() => openCreate("work")}>新增工作经历</Button>}</Space><Table loading={loading} rowKey="id" pagination={false} dataSource={[...data.workExperiences]} columns={[
          { title: "单位", dataIndex: "masked_employer_name", render: (value, row) => revealCell(value, { recordType: "work_experience", recordId: row.id, fieldCode: "employer_name", label: "工作单位" }) },
          { title: "职务", dataIndex: "masked_job_title", render: (value, row) => revealCell(value, { recordType: "work_experience", recordId: row.id, fieldCode: "job_title", label: "原职务" }) },
          { title: "起止日期", render: (_value, row) => `${row.work_start_date} 至 ${row.work_end_date || "至今"}` },
          { title: "维护", render: (_value, row) => actionCell({
            recordType: "work_experience",
            resourcePath: "work-experiences",
            recordId: row.id,
            label: "工作经历",
            currentEffectiveTo: row.effective_to,
            initialValues: {
              work_start_date: row.work_start_date,
              work_end_date: row.work_end_date,
              effective_from: row.effective_from,
            },
          }) },
        ]} /></>,
      },
      {
        key: "family",
        label: `家庭成员 ${data.familyMembers.length}`,
        children: <><Space wrap size={8} className="tab-actions">{canAdmin && <Button type="primary" onClick={() => openCreate("family")}>新增家庭成员</Button>}</Space><Table loading={loading} rowKey="id" pagination={false} dataSource={[...data.familyMembers]} columns={[
          { title: "姓名", dataIndex: "masked_name", render: (value, row) => revealCell(value, { recordType: "family_member", recordId: row.id, fieldCode: "name", label: "家庭成员姓名" }) },
          { title: "关系", dataIndex: "relationship_code" },
          { title: "联系方式", dataIndex: "masked_phone", render: (value, row) => revealCell(value ?? null, { recordType: "family_member", recordId: row.id, fieldCode: "phone", label: "联系方式" }) },
          { title: "职业", dataIndex: "masked_occupation", render: (value, row) => revealCell(value ?? null, { recordType: "family_member", recordId: row.id, fieldCode: "occupation", label: "职业" }) },
          { title: "备注", dataIndex: "masked_notes", render: (value, row) => revealCell(value ?? null, { recordType: "family_member", recordId: row.id, fieldCode: "notes", label: "备注" }) },
          { title: "是否紧急联系人", dataIndex: "is_emergency_contact", render: (value) => value ? "是" : "否" },
          { title: "生效日期", dataIndex: "effective_from" },
          { title: "维护", render: (_value, row) => actionCell({
            recordType: "family_member",
            resourcePath: "family-members",
            recordId: row.id,
            label: "家庭成员",
            currentEffectiveTo: row.effective_to,
            initialValues: {
              relationship_code: row.relationship_code,
              is_emergency_contact: row.is_emergency_contact ?? false,
              effective_from: row.effective_from,
            },
          }) },
        ]} /></>,
      },
    ]
  return <>
    {error && <Alert closable={{ onClose: () => setError(null) }} type="error" showIcon title={error} />}
    {/* PEOPLE-FAMILY-20261201: 家庭成员一级入口直接展示，不混入敏感档案的二级导航。 */}
    {section === "sensitive" ? <>
      <Divider>证件</Divider>{tabs.find(item => item.key === "documents")?.children}
      {tabs.find(item => item.key === "contacts")?.children}
    </> : section === "family" ? tabs.find((item) => item.key === "family")?.children : <Tabs items={tabs} />}

    <Modal destroyOnHidden title={action ? createTitles[action] : ""} open={Boolean(action)} okText="保存" confirmLoading={saving} onOk={() => form.submit()} onCancel={() => setAction(null)}>
      <Form form={form} layout="vertical" requiredMark={false} onFinish={(values) => void save(values)}>
        {action === "document" && <>
          <Form.Item label="证件类型" name="document_type_code" rules={[{ required: true }]}><Input placeholder="例如 NATIONAL_ID、PASSPORT" /></Form.Item>
          <Form.Item label="证件号码" name="document_number" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item label="签发国家/地区" name="issuing_country_code" initialValue="CN" rules={[{ required: true }]}><Input maxLength={3} /></Form.Item>
          <Form.Item label="签发日期" name="issue_date"><Input type="date" /></Form.Item>
          <Form.Item label="到期日期" name="expiry_date"><Input type="date" /></Form.Item>
          <Form.Item label="是否主要证件" name="is_primary" initialValue={true}><Select options={[{ value: true, label: "是" }, { value: false, label: "否" }]} /></Form.Item>
        </>}
        {action === "contact" && <>
          <Form.Item label="联系方式类型" name="contact_type" rules={[{ required: true }]}><Select options={[
            { value: "work_phone", label: "工作电话" }, { value: "work_email", label: "工作邮箱" },
          ]} /></Form.Item>
          <Form.Item label="联系方式" name="contact_value" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item label="是否主要联系方式" name="is_primary" initialValue={false}><Select options={[{ value: true, label: "是" }, { value: false, label: "否" }]} /></Form.Item>
        </>}
        {action === "address" && <>
          <Form.Item label="地址类型" name="address_type" rules={[{ required: true }]}><Select options={[{ value: "residential", label: "常住地址" }, { value: "mailing", label: "通讯地址" }]} /></Form.Item>
          <Form.Item label="国家/地区" name="country_code" initialValue="CN" rules={[{ required: true }]}><Input maxLength={3} /></Form.Item>
          <Form.Item label="行政区代码" name="region_code"><Input /></Form.Item>
          <Form.Item label="详细地址" name="address_detail" rules={[{ required: true }]}><Input.TextArea rows={2} /></Form.Item>
        </>}
        {action === "emergency" && <>
          <Form.Item label="选择家庭成员" name="family_member_id" rules={[{ required: true,message:"请选择家庭成员" }]}
            extra={availableFamily.length ? "姓名、关系和电话与家庭成员同步。" : "没有可选成员。请先在「家庭成员」登记；已是紧急联系人的成员不重复列出。"}>
            <Select placeholder="请选择该员工的家庭成员" disabled={!availableFamily.length}
              options={availableFamily.map(m => ({value:m.id,label:[m.masked_name,m.relationship_code,m.masked_phone].filter(Boolean).join(" · ")}))}/>
          </Form.Item>
          {error && <Alert type="error" title={error}/>}
        </>}
        {action === "education" && <>
          <Form.Item label="院校名称" name="institution_name" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item label="学历代码" name="education_level_code" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item label="专业名称" name="major_name" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item label="学校经历内容" name="education_description" rules={[{ required: true, whitespace: true }, { max: 3000 }]}><Input.TextArea maxLength={3000} showCount /></Form.Item>
          <Form.Item label="入学日期" name="study_start_date" rules={[{ required: true }]}><Input type="date" /></Form.Item>
          <Form.Item label="毕业日期" name="study_end_date"><Input type="date" /></Form.Item>
        </>}
        {action === "work" && <>
          <Form.Item label="工作单位" name="employer_name" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item label="职务" name="job_title" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item label="职务描述" name="job_description" rules={[{ required: true, whitespace: true }, { max: 3000 }]}><Input.TextArea maxLength={3000} showCount /></Form.Item>
          <Form.Item label="开始日期" name="work_start_date" rules={[{ required: true }]}><Input type="date" /></Form.Item>
          <Form.Item label="结束日期" name="work_end_date"><Input type="date" /></Form.Item>
        </>}
        {action === "family" && <>
          <Form.Item label="姓名" name="name" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item label="家庭成员关系" name="relationship_code" rules={[{ required: true }]}><Input /></Form.Item>
          <Form.Item label="联系方式" name="phone" rules={[{ max: 50 }]}><Input maxLength={50} /></Form.Item>
          <Form.Item label="职业" name="occupation" rules={[{ max: 200 }]}><Input maxLength={200} /></Form.Item>
          <Form.Item label="备注" name="notes" rules={[{ max: 3000 }]}><Input.TextArea maxLength={3000} showCount /></Form.Item>
          <Form.Item label="是否紧急联系人" name="is_emergency_contact" valuePropName="checked" initialValue={false}><Switch /></Form.Item>
        </>}
        {action && action !== "emergency" && <>
          <Form.Item label="生效日期" name="effective_from" initialValue={businessDate()} rules={[{ required: true }]}><Input type="date" /></Form.Item>
          <Form.Item label="失效日期" name="effective_to"><Input type="date" /></Form.Item>
        </>}
        {action && <>
          <Form.Item label="变更原因" name="change_reason" rules={[{ required: true }]}><Input.TextArea rows={2} /></Form.Item>
        </>}
      </Form>
    </Modal>

    <Modal destroyOnHidden title={revealTarget ? `查看${revealTarget.label}` : "查看敏感字段"} open={Boolean(revealTarget)} okText={revealedValue === null ? "确认查看" : "关闭"} confirmLoading={saving} keyboard={!saving} closable={!saving} mask={{ closable: !saving }} cancelButtonProps={{ disabled: saving }} onOk={() => revealedValue === null ? revealForm.submit() : closeReveal()} onCancel={() => { if (!saving) closeReveal() }}>
      {revealedValue === null ? <Form form={revealForm} layout="vertical" onFinish={(values) => void reveal(values)}>
        <Alert type="warning" showIcon title="本次查看会记录操作人、原因、人员、字段和时间。" />
        <Form.Item label="查看原因" name="reason" rules={[{ required: true }]}><Input.TextArea rows={3} /></Form.Item>
      </Form> : <Typography.Text copyable>{revealedValue}</Typography.Text>}
    </Modal>

    <Modal
      destroyOnHidden
      title={recordActionTarget ? `${recordAction === "expire" ? "失效" : "更正"}${recordActionTarget.label}` : "维护档案记录"}
      open={Boolean(recordActionTarget)}
      okText={recordAction === "expire" ? "确认失效" : "保存更正"}
      confirmLoading={saving}
      onOk={() => recordActionForm.submit()}
      onCancel={() => { setRecordAction(null); setRecordActionTarget(null) }}
    >
      <Alert type="info" showIcon title="记录不会物理删除，本次操作会保留操作者、原因和变更字段。" />
      <Form form={recordActionForm} layout="vertical" onFinish={(values) => void saveRecordAction(values)}>
        {recordAction === "correct" && recordActionTarget?.recordType === "document" && <>
          <Form.Item label="证件类型" name="document_type_code"><Input /></Form.Item>
          <Form.Item label="新证件号码" name="document_number" extra="不修改时留空"><Input autoComplete="off" /></Form.Item>
          <Form.Item label="签发国家/地区" name="issuing_country_code"><Input maxLength={3} /></Form.Item>
          <Form.Item label="签发日期" name="issue_date"><Input type="date" /></Form.Item>
          <Form.Item label="到期日期" name="expiry_date"><Input type="date" /></Form.Item>
          <Form.Item label="是否主要证件" name="is_primary"><Select options={[{ value: true, label: "是" }, { value: false, label: "否" }]} /></Form.Item>
          <Form.Item label="校验状态" name="verification_status"><Select options={[{ value: "unverified", label: "未核验" }, { value: "verified", label: "已核验" }, { value: "rejected", label: "核验不通过" }]} /></Form.Item>
        </>}
        {recordAction === "correct" && recordActionTarget?.recordType === "contact" && <>
          <Form.Item label="联系方式类型" name="contact_type"><Select options={[
            { value: "work_phone", label: "工作电话" }, { value: "work_email", label: "工作邮箱" },
          ]} /></Form.Item>
          <Form.Item label="新联系方式" name="contact_value" extra="不修改时留空；更换类型时必须重新输入"><Input autoComplete="off" /></Form.Item>
          <Form.Item label="是否主要联系方式" name="is_primary"><Select options={[{ value: true, label: "是" }, { value: false, label: "否" }]} /></Form.Item>
        </>}
        {recordAction === "correct" && recordActionTarget?.recordType === "address" && <>
          <Form.Item label="地址类型" name="address_type"><Select options={[{ value: "residential", label: "常住地址" }, { value: "mailing", label: "通讯地址" }]} /></Form.Item>
          <Form.Item label="国家/地区" name="country_code"><Input maxLength={3} /></Form.Item>
          <Form.Item label="行政区代码" name="region_code"><Input /></Form.Item>
          <Form.Item label="新详细地址" name="address_detail" extra="不修改时留空"><Input.TextArea rows={2} /></Form.Item>
        </>}
        {recordAction === "correct" && recordActionTarget?.recordType === "education" && <>
          <Form.Item label="新院校名称" name="institution_name" extra="不修改时留空"><Input autoComplete="off" /></Form.Item>
          <Form.Item label="学历代码" name="education_level_code"><Input /></Form.Item>
          <Form.Item label="新专业名称" name="major_name" extra="不修改时留空"><Input autoComplete="off" /></Form.Item>
          <Form.Item label="入学日期" name="study_start_date"><Input type="date" /></Form.Item>
          <Form.Item label="毕业日期" name="study_end_date"><Input type="date" /></Form.Item>
        </>}
        {recordAction === "correct" && recordActionTarget?.recordType === "work_experience" && <>
          <Form.Item label="新工作单位" name="employer_name" extra="不修改时留空"><Input autoComplete="off" /></Form.Item>
          <Form.Item label="新职务" name="job_title" extra="不修改时留空"><Input autoComplete="off" /></Form.Item>
          <Form.Item label="开始日期" name="work_start_date"><Input type="date" /></Form.Item>
          <Form.Item label="结束日期" name="work_end_date"><Input type="date" /></Form.Item>
        </>}
        {recordAction === "correct" && recordActionTarget?.recordType === "family_member" && <>
          <Form.Item label="新姓名" name="name" extra="不修改时留空"><Input autoComplete="off" /></Form.Item>
          <Form.Item label="家庭成员关系" name="relationship_code"><Input /></Form.Item>
          {([{ code: "phone", label: "联系方式", max: 50 }, { code: "occupation", label: "职业", max: 200 }, { code: "notes", label: "备注", max: 3000 }] as const).map((field) => <div key={field.code}>
            <Form.Item label={field.label} name={field.code} extra="不修改时留空；如需清空旧值，请勾选下方选项" rules={[{ max: field.max }]}>{field.code === "notes" ? <Input.TextArea maxLength={field.max} /> : <Input maxLength={field.max} autoComplete="off" />}</Form.Item>
            <Form.Item name={`clear_${field.code}`} valuePropName="checked"><Checkbox>清空已保存的{field.label}</Checkbox></Form.Item>
          </div>)}
          <Form.Item label="是否紧急联系人" name="is_emergency_contact" valuePropName="checked"><Switch /></Form.Item>
        </>}
        {recordAction === "correct" && <Form.Item label="生效日期" name="effective_from"><Input type="date" /></Form.Item>}
        <Form.Item label="失效日期" name="effective_to" rules={[{ required: recordAction === "expire" }]}><Input type="date" /></Form.Item>
        <Form.Item label="操作原因" name="reason" rules={[{ required: true }]}><Input.TextArea rows={3} /></Form.Item>
      </Form>
    </Modal>
  </>
}
