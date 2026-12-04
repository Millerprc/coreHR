// UI-BUTTON-20261201: 统一按钮层级、紧凑表格操作与按钮组换行。
// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Alert, Button, Checkbox, Form, Input, Modal, Select, Space, Typography } from "antd"
import { useEffect, useMemo, useState } from "react"

import { workforceApi } from "../workforce/api"
import type { LegalEntity, Person, RecruitmentRequest } from "../workforce/types"
import { lifecycleApi } from "./api"
import { ReceivedResumeField } from "./ReceivedResumeField"
import { ApplicationDetail, ApplicationLedger, pageSize } from "./ApplicationLedger"
import type { ApplicationGroup, ApplicationRow, Candidate, JobApplication } from "./types"


interface ApplicationPanelProps {
  readonly token: string
  readonly canAdmin: boolean
  readonly workspaceStage?: "interview" | "offer"
}


interface HireFormValues {
  readonly planned_start_date: string
  readonly employee_type_code: string
  readonly contract_legal_entity_id: string
  readonly same_legal_entities: boolean
  readonly payroll_legal_entity_id?: string
  readonly social_insurance_legal_entity_id?: string
  readonly tax_legal_entity_id?: string
  readonly existing_person_id?: string
  readonly use_existing_primary_document?: boolean
  readonly probation_end_date?: string
  readonly primary_document_type_code?: string
  readonly primary_document_number?: string
  readonly primary_document_issuing_country_code?: string
  readonly primary_document_issue_date?: string
  readonly primary_document_expiry_date?: string
  readonly reason: string
}


const nextStatuses: Record<string, readonly string[]> = {
  active: ["screening", "rejected", "withdrawn"],
  screening: ["interview", "rejected", "withdrawn"],
  interview: ["offer", "rejected", "withdrawn"],
  offer: ["offer_declined", "rejected", "withdrawn"],
}
const stageText: Record<string, string> = {
  active: "已投递", screening: "简历评估中", interview: "面试中", offer: "Offer 环节",
  hired: "已录用", rejected: "未通过", withdrawn: "已撤回", offer_declined: "已拒绝 Offer",
}


export function ApplicationPanel(props: ApplicationPanelProps) {
  // ATS 专页使用同一份应聘记录；切换入口时清空前一页的筛选、抽屉与录用草稿。
  return <ApplicationWorkspace key={props.workspaceStage ?? "all"} {...props}/>
}

function ApplicationWorkspace({ token, canAdmin, workspaceStage }: ApplicationPanelProps) {
  const [candidates, setCandidates] = useState<readonly Candidate[]>([])
  const [applications, setApplications] = useState<readonly ApplicationRow[]>([])
  const [group,setGroup] = useState<ApplicationGroup>(workspaceStage ?? "all")
  const [page,setPage] = useState(1)
  const [total,setTotal] = useState(0)
  const [counts,setCounts] = useState<Record<ApplicationGroup,number>|null>(null)
  const [detail,setDetail] = useState<ApplicationRow|null>(null)
  const [refresh,setRefresh] = useState(0)
  const load = () => setRefresh(n => n + 1)
  const [requests, setRequests] = useState<readonly RecruitmentRequest[]>([])
  const [legalEntities, setLegalEntities] = useState<readonly LegalEntity[]>([])
  const [persons, setPersons] = useState<readonly Person[]>([])
  const [applicationOpen, setApplicationOpen] = useState(false)
  const [hireOpen, setHireOpen] = useState(false)
  const [hireApplicationRecord, setHireApplicationRecord] = useState<JobApplication | null>(null)
  const [hireIdempotencyKey, setHireIdempotencyKey] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [personSearching, setPersonSearching] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [hireError, setHireError] = useState<string | null>(null)
  const [applicationForm] = Form.useForm()
  const registrationCandidate=Form.useWatch("candidate_id",applicationForm)
  const [hireForm] = Form.useForm<HireFormValues>()
  const sameLegalEntities = Form.useWatch("same_legal_entities", hireForm) ?? true
  const existingPersonId = Form.useWatch("existing_person_id", hireForm)
  const useExistingPrimaryDocumentValue = Form.useWatch(
    "use_existing_primary_document",
    hireForm,
  )
  const useExistingPrimaryDocument = Boolean(
    existingPersonId && useExistingPrimaryDocumentValue,
  )

  useEffect(() => {
    let active = true
    setLoading(true)
    setError(null)
    setApplications([])
    void lifecycleApi.applications(token,group,page,pageSize).then(result => {
      if (!active) return
      setCounts(result.stage_counts)
      setTotal(result.total)
      if (page > 1 && !result.items.length && (page-1)*pageSize >= result.total) {
        setPage(Math.max(1, Math.ceil(result.total/pageSize)))
        return
      }
      setApplications(result.items)
    }).catch(e=>{if(active){setError(e instanceof Error?e.message:"应聘记录加载失败");setCounts(null);setTotal(0)}})
      .finally(()=>{if(active)setLoading(false)})
    return ()=>{active=false}
  },[token,group,page,refresh])

  async function openRegistration() {
    setSaving(true)
    setError(null)
    try {
      const [people,jobs] = await Promise.all([lifecycleApi.candidates(token), workforceApi.recruitmentRequests(token)])
      setCandidates(people.items)
      setRequests(jobs.items)
      setApplicationOpen(true)
    } catch(e) {setError(e instanceof Error?e.message:"登记资料加载失败")}
    finally {setSaving(false)}
  }

  async function downloadResume(id:string){
    try{
      const r=await fetch("/api/v1/lifecycle/applications/"+encodeURIComponent(id)+"/submitted-resume",{headers:{Authorization:"Bearer "+token},cache:"no-store"})
      if(!r.ok)throw new Error("无法下载本次投递简历（"+r.status+"）")
      const encoded=r.headers.get("Content-Disposition")?.match(/filename\*=UTF-8''([^;]+)/i)?.[1]
      const name=encoded?decodeURIComponent(encoded):"投递简历"
      const url=URL.createObjectURL(await r.blob()), a=document.createElement("a")
      a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
    }catch(e){setError(e instanceof Error?e.message:"附件下载失败")}
  }


  async function createApplication(values: Record<string, string>): Promise<void> {
    setSaving(true)
    setError(null)
    try {
      await lifecycleApi.createApplication(token, {
        candidate_id: values.candidate_id,
        recruitment_request_id: values.recruitment_request_id,
        resume_id: values.resume_id,
        current_stage: "screening",
      })
      applicationForm.resetFields()
      setApplicationOpen(false)
      load()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "应聘记录创建失败")
    } finally {
      setSaving(false)
    }
  }

  async function changeStatus(application: JobApplication, status: string): Promise<void> {
    setSaving(true)
    setError(null)
    try {
      await lifecycleApi.updateApplication(token, application.id, {
        status,
        current_stage: status,
        change_reason: `主管理员推进至 ${status}`,
      })
      setDetail(null)
      load()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "应聘状态变更失败")
    } finally {
      setSaving(false)
    }
  }

  async function openHire(application: JobApplication): Promise<void> {
    // 招聘浏览不读取员工花名册；仅历史录用表单需要法人目录，员工按需搜索。
    let entities: readonly LegalEntity[]
    try {
      entities = (await workforceApi.legalEntities(token)).items
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "法人目录加载失败")
      return
    }
    setLegalEntities(entities)
    setPersons([])
    setHireError(null)
    setHireApplicationRecord(application)
    setHireIdempotencyKey(globalThis.crypto.randomUUID())
    hireForm.setFieldsValue({
      employee_type_code: "REGULAR",
      same_legal_entities: true,
      contract_legal_entity_id: entities.length === 1 ? entities[0].id : undefined,
      primary_document_type_code: "NATIONAL_ID",
      primary_document_issuing_country_code: "CN",
    })
    setDetail(null)
    setHireOpen(true)
  }

  function closeHire(): void {
    hireForm.resetFields()
    setHireOpen(false)
    setHireApplicationRecord(null)
    setHireIdempotencyKey(null)
    setHireError(null)
  }

  async function searchPersons(value: string): Promise<void> {
    const search = value.trim()
    if (search.length < 2) return
    setPersonSearching(true)
    setHireError(null)
    try {
      const page = await workforceApi.persons(token, search)
      setPersons(page.items)
    } catch (caught) {
      setHireError(caught instanceof Error ? caught.message : "人员档案搜索失败")
    } finally {
      setPersonSearching(false)
    }
  }

  async function confirmHire(values: HireFormValues): Promise<void> {
    if (!hireApplicationRecord || !hireIdempotencyKey) return
    const reuseDocument = Boolean(
      values.existing_person_id && values.use_existing_primary_document,
    )
    setSaving(true)
    setError(null)
    try {
      await lifecycleApi.hireApplication(token, hireApplicationRecord.id, {
        idempotency_key: hireIdempotencyKey,
        planned_start_date: values.planned_start_date,
        employee_type_code: values.employee_type_code.trim().toUpperCase(),
        contract_legal_entity_id: values.contract_legal_entity_id,
        payroll_legal_entity_id: values.same_legal_entities ? null : values.payroll_legal_entity_id || null,
        social_insurance_legal_entity_id: values.same_legal_entities ? null : values.social_insurance_legal_entity_id || null,
        tax_legal_entity_id: values.same_legal_entities ? null : values.tax_legal_entity_id || null,
        existing_person_id: values.existing_person_id || null,
        probation_end_date: values.probation_end_date || null,
        primary_document_type_code: reuseDocument
          ? null
          : values.primary_document_type_code?.trim().toUpperCase() || null,
        primary_document_number: reuseDocument
          ? null
          : values.primary_document_number?.trim() || null,
        primary_document_issuing_country_code: reuseDocument
          ? null
          : values.primary_document_issuing_country_code?.trim().toUpperCase() || null,
        primary_document_issue_date: reuseDocument ? null : values.primary_document_issue_date || null,
        primary_document_expiry_date: reuseDocument ? null : values.primary_document_expiry_date || null,
        reason: values.reason.trim(),
      })
      closeHire()
      load()
    } catch (caught) {
      setHireError(caught instanceof Error ? caught.message : "确认录用失败")
    } finally {
      setSaving(false)
    }
  }


  const candidateOptions = useMemo(() => candidates
    .filter((item) => item.status === "active")
    .map((item) => ({ label: `${item.display_name} (${item.candidate_number})`, value: item.id })), [candidates])
  const requestOptions = useMemo(() => requests
    .filter((item) => !["closed", "cancelled"].includes(item.status))
    .map((item) => ({ label: `${item.request_number} · ${item.requested_count}人`, value: item.id })), [requests])
  const legalEntityOptions = useMemo(() => legalEntities
    .filter((item) => item.status === "active")
    .map((item) => ({ label: `${item.name} (${item.code})`, value: item.id })), [legalEntities])
  const personOptions = useMemo(() => persons
    .map((item) => ({
      label: `${item.display_name}${item.employee_number ? ` (${item.employee_number})` : ""}`,
      value: item.id,
    })), [persons])

  return <div className="lifecycle-panel-stack">
    {error && !detail && !applicationOpen && <Alert closable={{ onClose: () => setError(null) }} type="error" showIcon title={error} />}
    <div className="panel-heading">
      <div>
        <Typography.Title level={4}>{workspaceStage==="interview"?"面试管理":workspaceStage==="offer"?"Offer 管理":"应聘记录"}</Typography.Title>
        <Typography.Text type="secondary">{workspaceStage==="interview"?"查看面试中的应聘，记录面试结果或推进至 Offer 环节。":
          workspaceStage==="offer"?"查看 Offer 环节的应聘并处理结果。":"按投递记录查看招聘需求、当前阶段和应聘状态。"}</Typography.Text>
      </div>
      {canAdmin && !workspaceStage && <Button type="primary" loading={saving} onClick={() => void openRegistration()}>登记应聘</Button>}
    </div>
    <ApplicationLedger group={group} page={page} total={total} rows={applications} loading={loading} counts={counts} showStageFilters={!workspaceStage}
      select={next=>{setPage(1);setGroup(next)}} paginate={setPage} open={row=>{setError(null);setDetail(row)}}/>
    <ApplicationDetail row={detail} close={()=>setDetail(null)} actions={<>
      {error && <Alert type="error" showIcon title={error}/>}
      {canAdmin && detail && <Space wrap>
      {detail.has_resume_file && <Button onClick={()=>void downloadResume(detail.id)}>下载投递时简历</Button>}
      {detail.status==="offer" && !detail.paused && detail.is_legacy_request &&
        <Button loading={saving} onClick={()=>void openHire(detail)}>确认录用</Button>}
      {(nextStatuses[detail.status]??[]).map(status=><Button key={status} loading={saving}
        disabled={detail.paused && !["withdrawn","rejected","offer_declined"].includes(status)}
        danger={["rejected","withdrawn","offer_declined"].includes(status)} onClick={()=>void changeStatus(detail,status)}>
        {({withdrawn:"撤回",rejected:detail.status==="interview"?"面试失败":"不通过",offer_declined:"拒绝 Offer"} as Record<string,string>)[status]??stageText[status]}
      </Button>)}</Space>}</>}/>

    <Modal title="登记应聘" open={applicationOpen} okText="保存" confirmLoading={saving} onOk={() => applicationForm.submit()} onCancel={() => setApplicationOpen(false)}>
      {error && <Alert type="error" showIcon title={error}/>}
      <Form form={applicationForm} layout="vertical" requiredMark={false} onValuesChange={change=>{if("candidate_id" in change)applicationForm.setFieldValue("resume_id",undefined)}} onFinish={(values) => void createApplication(values)}>
        <Form.Item label="候选人" name="candidate_id" rules={[{ required: true }]}><Select showSearch optionFilterProp="label" options={candidateOptions} /></Form.Item>
        <Form.Item label="招聘需求" name="recruitment_request_id" rules={[{ required: true }]}><Select showSearch optionFilterProp="label" options={requestOptions} /></Form.Item>
        {registrationCandidate&&<Form.Item label="本次投递简历" name="resume_id" preserve={false} rules={[{required:true,message:"请上传或选择该候选人的简历"}]}><ReceivedResumeField key={registrationCandidate} token={token} candidate={registrationCandidate}/></Form.Item>}
      </Form>
    </Modal>
    <Modal
      title="确认录用并创建待入职档案"
      open={hireOpen}
      okText="确认录用"
      confirmLoading={saving}
      onOk={() => hireForm.submit()}
      onCancel={closeHire}
      width={720}
    >
      <Form<HireFormValues> form={hireForm} layout="vertical" requiredMark={false} onFinish={(values) => void confirmHire(values)}>
        {hireError && <Alert type="error" showIcon title={hireError} />}
        <Typography.Paragraph type="secondary">
          确认后将占用工号，并按招聘需求建立主组织和主职务。重复提交不会重复建档。
        </Typography.Paragraph>
        <Form.Item label="计划入职日期" name="planned_start_date" rules={[{ required: true }]}><Input type="date" /></Form.Item>
        <Form.Item label="员工类型代码" name="employee_type_code" rules={[{ required: true }]}><Input placeholder="例如 REGULAR、CAMPUS" /></Form.Item>
        <Form.Item label="合同法人主体" name="contract_legal_entity_id" rules={[{ required: true }]}>
          <Select showSearch optionFilterProp="label" options={legalEntityOptions} />
        </Form.Item>
        <Form.Item name="same_legal_entities" valuePropName="checked"><Checkbox>薪资、社保、个税主体默认与合同主体相同</Checkbox></Form.Item>
        {!sameLegalEntities && <>
          <Form.Item label="薪资法人主体" name="payroll_legal_entity_id"><Select allowClear showSearch optionFilterProp="label" options={legalEntityOptions} /></Form.Item>
          <Form.Item label="社保法人主体" name="social_insurance_legal_entity_id"><Select allowClear showSearch optionFilterProp="label" options={legalEntityOptions} /></Form.Item>
          <Form.Item label="个税法人主体" name="tax_legal_entity_id"><Select allowClear showSearch optionFilterProp="label" options={legalEntityOptions} /></Form.Item>
        </>}
        <Form.Item label="关联已有人员档案" name="existing_person_id" extra="再次入职时选择，系统会沿用原工号">
          <Select
            allowClear
            showSearch
            filterOption={false}
            loading={personSearching}
            onSearch={(value) => void searchPersons(value)}
            onChange={(value) => {
              hireForm.setFieldValue("use_existing_primary_document", Boolean(value))
            }}
            options={personOptions}
            placeholder="输入至少两个字或工号搜索"
          />
        </Form.Item>
        <Form.Item label="试用期结束日期" name="probation_end_date"><Input type="date" /></Form.Item>
        <Typography.Title level={5}>主要证件</Typography.Title>
        <Typography.Paragraph type="secondary">待入职劳动关系生效前必须存在一张已核验的有效主要证件。证件号码将加密保存，普通页面只显示脱敏值。</Typography.Paragraph>
        {existingPersonId && <Form.Item name="use_existing_primary_document" valuePropName="checked">
          <Checkbox>沿用人员档案中计划入职日有效且已核验的主要证件</Checkbox>
        </Form.Item>}
        {!useExistingPrimaryDocument && <>
          <Form.Item label="证件类型代码" name="primary_document_type_code" rules={[{ required: true }]}><Input placeholder="例如 NATIONAL_ID、PASSPORT" /></Form.Item>
          <Form.Item label="证件号码" name="primary_document_number" rules={[{ required: true }]}><Input autoComplete="off" /></Form.Item>
          <Form.Item label="签发国家/地区" name="primary_document_issuing_country_code" rules={[{ required: true }]}><Input maxLength={3} /></Form.Item>
          <Form.Item label="签发日期" name="primary_document_issue_date"><Input type="date" /></Form.Item>
          <Form.Item label="到期日期" name="primary_document_expiry_date"><Input type="date" /></Form.Item>
        </>}
        <Form.Item label="录用原因" name="reason" rules={[{ required: true }]}><Input.TextArea rows={3} /></Form.Item>
      </Form>
    </Modal>
  </div>
}
