// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 操作组支持换行与8px间距，统一主次及行操作按钮。

import {
  Alert,
  Button,
  Descriptions,
  Drawer,
  Empty,
  Modal,
  Popconfirm,
  Space,
  Table,
  Tag,
  Typography,
} from "antd"
import { useCallback, useEffect, useRef, useState } from "react"

import { workforceApi } from "./api"
import { AtsRequestEditor } from "./AtsRequestEditor"
import { AtsRequestApproval } from "./AtsRequestApproval"
import { contactLabel } from "./RequestContactSelect"
import { atsRequestApi } from "./atsRequestApi"
import { salaryLabel } from "../../../shared/recruitmentSalary"
import { campusVisibility, type CampusBatch } from "./campusBatches"
import type {
  HeadcountResultLine,
  OrganizationOption,
  RecruitmentRequest,
} from "./types"


interface RecruitmentWorkspaceProps {
  readonly token: string
  readonly canAdmin: boolean
}


interface RequestContext {
  readonly request: RecruitmentRequest
  readonly headcount: HeadcountResultLine | null
}


export function RecruitmentWorkspace({ token, canAdmin }: RecruitmentWorkspaceProps) {
  const [requests, setRequests] = useState<readonly RecruitmentRequest[]>([])
  const [batches,setBatches]=useState<CampusBatch[]|null>(null)
  const [locationNames,setLocationNames]=useState<Record<string,string>>({})
  const showLocations=(row:RecruitmentRequest)=>(row.work_location_codes??[]).map(code=>locationNames[code]??code).join("、")||"—"
  const [organizations, setOrganizations] = useState<readonly OrganizationOption[]>([])
  const [jobs, setJobs] = useState<readonly OrganizationOption[]>([])
  const [context, setContext] = useState<RequestContext | null>(null)
  const [createOpen, setCreateOpen] = useState(false)
  const [editing,setEditing] = useState<RecruitmentRequest|null>(null)
  const [approval,setApproval] = useState<RecruitmentRequest|null>(null)
  const [detail,setDetail] = useState<RecruitmentRequest|null>(null)
  const [publishedAction,setPublishedAction] = useState<"modify"|"change"|null>(null)
  const [page,setPage] = useState(1)
  const [total,setTotal] = useState(0)
  const sequence = useRef(0)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    const seq=++sequence.current
    setLoading(true)
    setError(null)
    try {
      const requestPage = await atsRequestApi.requests(token,(page-1)*20,20)
      if(seq!==sequence.current)return
      setRequests(requestPage.items)
      setTotal(requestPage.total)
      if(requestPage.items.some(r=>r.work_location_codes?.length)){
        const locations=await atsRequestApi.locations(token)
        if(seq===sequence.current)setLocationNames(Object.fromEntries(locations.items.map(i=>[i.code,i.name])))
      }
      if(requestPage.items.some(r=>r.recruitment_type_code==="CAMPUS")){
        setBatches(null)
        const result=await atsRequestApi.batches(token)
        if(seq===sequence.current)setBatches(result.items)
      }
    } catch (caught) {
      if(seq===sequence.current)setError(caught instanceof Error ? caught.message : "招聘需求加载失败")
    } finally {
      if(seq===sequence.current)setLoading(false)
    }
  }, [page,token])

  useEffect(() => { void load(); return ()=>{sequence.current+=1} }, [load])
  useEffect(()=>{
    let active=true
    Promise.all([atsRequestApi.directory(token,"organizations"),atsRequestApi.directory(token,"jobs")]).then(([org,j])=>{
      if(active){setOrganizations(org);setJobs(j)}
    }).catch(e=>{if(active)setError(e instanceof Error?e.message:"部门或职位目录加载失败")})
    return ()=>{active=false}
  },[token])

  async function publish(row:RecruitmentRequest): Promise<void> {
    setSaving(true)
    setError(null)
    try {
      await atsRequestApi.publish(token,row.id)
      await load()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "职位发布失败")
    } finally {
      setSaving(false)
    }
  }

  async function changeStatus(item: RecruitmentRequest, status: RecruitmentRequest["status"]): Promise<void> {
    const reason = window.prompt("请输入状态变更原因")?.trim()
    if (!reason) return
    setSaving(true)
    setError(null)
    try {
      await workforceApi.updateRecruitmentRequest(token, item.id, {
        status,
        change_reason: reason,
      })
      await load()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "招聘需求状态变更失败")
    } finally {
      setSaving(false)
    }
  }

  async function showContext(item: RecruitmentRequest): Promise<void> {
    setError(null)
    try {
      const result = await atsRequestApi.headcount(token,item.id)
      setContext({ request: item, headcount: result.items[0] ?? null })
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "关联编制信息加载失败")
    }
  }

  const statuses = {draft:"草稿",submitted:"审批中",approved:"已批准，待发布",rejected:"已退回",published:"已发布",closed:"已关闭",cancelled:"已取消"}

  return (
    <section className="workspace-section" aria-labelledby="recruitment-title">
      <div className="workspace-heading">
        <div>
          <Typography.Title id="recruitment-title" level={2}>招聘需求</Typography.Title>
          <Typography.Paragraph type="secondary">关联编制和人数只作参考；冻结、无空编或超编均不阻断招聘需求。</Typography.Paragraph>
        </div>
        <Space wrap><Button onClick={()=>void load()}>刷新</Button>{canAdmin && <Button type="primary" onClick={() => {setEditing(null);setCreateOpen(true)}}>新建招聘需求</Button>}</Space>
      </div>
      {error && <Alert closable={{ onClose: () => setError(null) }} type="error" showIcon title={error} />}
      <Table
        loading={loading}
        rowKey="id"
        dataSource={[...requests]}
        pagination={{current:page,pageSize:20,total,showSizeChanger:false,onChange:setPage}}
        scroll={{x:1100}}
        locale={{ emptyText: <Empty description="暂无招聘需求" image={Empty.PRESENTED_IMAGE_SIMPLE} /> }}
        columns={[
          { title: "需求编号", dataIndex: "request_number", width: 150 },
          { title: "组织", dataIndex: "organization_id", render: (value) => organizations.find((item) => item.id === value)?.name ?? value },
          { title: "职位", dataIndex: "job_id", render: (value,row) => row.position_title || jobs.find((item) => item.id === value)?.name || value },
          { title: "需求人数", dataIndex: "requested_count", width: 100 },
          { title: "薪酬区间", key:"salary", render: (_,row) => salaryLabel(row) },
          { title: "目标月份", dataIndex: "target_month", width: 110, render: (value) => value?.slice(0, 7) || "—" },
          { title: "状态", dataIndex: "status", width: 150, render: (_,row) => <Tag color={row.status === "published" ? "green" : "blue"}>{!row.recruitment_type_code?"历史 · ":""}{!row.recruitment_type_code && row.status==="submitted"?"已提交":statuses[row.status]}</Tag> },
          {title:"校招投递窗口",key:"campus-window",render:(_,r)=>campusVisibility(r,batches)??"—"},
          {title:"工作地",key:"work-locations",render:(_,r)=>showLocations(r)},
          { title: "需求原因", dataIndex: "reason", ellipsis: true },
          {
            title: "操作",
            width: 260,
            render: (_value, row) => <Space wrap size={8}>
              {row.recruitment_type_code && <Button type="link" size="small" onClick={()=>setDetail(row)}>详情</Button>}
              <Button type="link" size="small" onClick={() => void showContext(row)}>查看编制</Button>
              {canAdmin && row.recruitment_type_code && ["draft","rejected"].includes(row.status) && <>
                <Button type="link" size="small" onClick={()=>{setEditing(row);setCreateOpen(true)}}>编辑</Button>
                <Button type="link" size="small" onClick={()=>setApproval(row)}>提交审批</Button>
              </>}
              {canAdmin && row.recruitment_type_code && row.status==="approved" && <Popconfirm title="确认手动发布此职位？" onConfirm={()=>publish(row)}><Button type="link" size="small" loading={saving}>发布职位</Button></Popconfirm>}
              {canAdmin && !row.recruitment_type_code && row.status === "draft" && <Button type="link" size="small" loading={saving} onClick={() => void changeStatus(row, "submitted")}>提交</Button>}
              {canAdmin && !row.recruitment_type_code && !["closed", "cancelled"].includes(row.status) && <Button type="link" size="small" loading={saving} onClick={() => void changeStatus(row, "closed")}>关闭</Button>}
              {canAdmin && !row.recruitment_type_code && !["closed", "cancelled"].includes(row.status) && <Button type="link" size="small" danger loading={saving} onClick={() => void changeStatus(row, "cancelled")}>取消</Button>}
            </Space>,
          },
        ]}
      />

      {createOpen && <AtsRequestEditor token={token} row={editing} close={()=>setCreateOpen(false)} saved={()=>{setCreateOpen(false);void load()}}/>}
      {detail && publishedAction && <AtsRequestEditor token={token} row={detail} mode={publishedAction}
        close={()=>setPublishedAction(null)} saved={()=>{setPublishedAction(null);setDetail(null);void load()}}/>}
      {approval && <AtsRequestApproval token={token} row={approval} labels={{
        organization_id:organizations.find(o=>o.id===approval.organization_id)?.name ?? approval.organization_id,
        job_id:jobs.find(j=>j.id===approval.job_id)?.name ?? approval.position_title ?? approval.job_id,
      }} close={()=>setApproval(null)} saved={()=>{setApproval(null);void load()}}/>}
      <Modal title="招聘需求详情" open={!!detail && !publishedAction} footer={canAdmin && detail?.status==="published" && !detail.pending_change_submission_id
        ? <Space><Button onClick={()=>setPublishedAction("modify")}>修改</Button><Button type="primary" onClick={()=>setPublishedAction("change")}>变更</Button></Space> : null} onCancel={()=>setDetail(null)}>
        {detail?.pending_change_submission_id && <Alert type="info" title="变更审批中，当前发布内容保持不变。"/>}
        {detail && <Descriptions column={1} items={[
          {key:"number",label:"需求编号",children:detail.request_number},{key:"pos",label:"职位展示名称",children:detail.position_title},
          {key:"locations",label:"工作地",children:showLocations(detail)},
          {key:"leaders",label:"上级领导",children:detail.leader_persons?.map(contactLabel).join("、")||"—"},
          {key:"hrgs",label:"HRG",children:detail.hrg_persons?.map(contactLabel).join("、")||"—"},
          {key:"type",label:"招聘类型代码",children:detail.recruitment_type_code},{key:"period",label:"有效期",children:`${detail.valid_from} 至 ${detail.valid_to}`},
          ...(detail.recruitment_type_code==="CAMPUS"?[{key:"campusBatch",label:"校招批次编号",children:detail.campus_batch_code??"未指定（历史需求）"},
            {key:"campusWindow",label:"校招投递窗口",children:campusVisibility(detail,batches)??"尚未发布"}]:[]),
          {key:"salary",label:"薪酬区间",children:salaryLabel(detail)},
          {key:"jd",label:"职位描述",children:<span style={{whiteSpace:"pre-wrap"}}>{detail.jd}</span>},{key:"reason",label:"需求原因",children:detail.reason}
        ]}/>}
      </Modal>

      <Drawer size="large" title={context ? `${context.request.request_number} · 编制参考` : "编制参考"} open={Boolean(context)} onClose={() => setContext(null)}>
        {context && <>
          <Alert type="info" showIcon title="参考信息不会阻断招聘" description="招聘人数不会预占编制，需求状态变化也不会修改编制。" />
          {context.headcount ? <Descriptions bordered column={2} className="drawer-descriptions">
            <Descriptions.Item label="月度编制">{context.headcount.planned_count}</Descriptions.Item>
            <Descriptions.Item label="当前人数">{context.headcount.current_count}</Descriptions.Item>
            <Descriptions.Item label="差额">{context.headcount.variance}</Descriptions.Item>
            <Descriptions.Item label="需求人数">{context.request.requested_count}</Descriptions.Item>
            <Descriptions.Item label="冻结状态"><Tag color={context.headcount.frozen ? "red" : "default"}>{context.headcount.frozen ? "已冻结" : "未冻结"}</Tag></Descriptions.Item>
            <Descriptions.Item label="编制版本">v{context.headcount.plan_version}</Descriptions.Item>
          </Descriptions> : <Empty description="相同组织、职务和月份暂无编制记录；仍可继续招聘" />}
        </>}
      </Drawer>
    </section>
  )
}
