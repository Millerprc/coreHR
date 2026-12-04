// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// ATS-REQUEST-20261202: 需求数据在服务端绑定；这里只发送自定义表单值。
import { Alert, Modal, Select, Typography } from "antd"
import { useEffect, useMemo, useState } from "react"
import { FormRenderer } from "../bpms/FormRenderer"
import type { Version } from "../bpms/api"
import { approvalKey, atsRequestApi } from "./atsRequestApi"
import type { RecruitmentRequest } from "./types"
import { salaryLabel } from "../../../shared/recruitmentSalary"

export const boundKeys = ["request_number","organization_id","job_id","requested_count","reason","position_title","jd","salary_min","salary_max","salary_period","currency","valid_from","valid_to","recruitment_type_code"] as const

export function AtsRequestApproval({token, row, labels, close, saved}: {token:string; row:RecruitmentRequest; labels:Record<string,string>; close:()=>void; saved:()=>void}) {
  const [versions, setVersions] = useState<Version[]>([])
  const [loading,setLoading] = useState(true)
  const [selected, setSelected] = useState<string>()
  const [extra,setExtra] = useState<Record<string,unknown>>({})
  const [error,setError] = useState("")
  const [saving,setSaving] = useState(false)
  const [key] = useState(approvalKey)
  useEffect(() => {
    let active = true
    atsRequestApi.versions(token).then(list => {
      if (active) { setVersions(list); if(list.length === 1) setSelected(list[0].id) }
    }).catch(e => { if(active) setError(e.message) }).finally(()=>{if(active) setLoading(false)})
    return () => { active = false }
  },[token])
  const version = versions.find(v=>v.id===selected)
  const bound = useMemo(()=>Object.fromEntries(boundKeys.map(k => [k,
    k === "salary_max" || k === "salary_min" ? Number(row[k]) : row[k]
  ])),[row])
  const submit = async () => {
    if (!version || saving) return
    setSaving(true); setError("")
    try {
      await atsRequestApi.submit(token,row.id,{version_id:version.id,values:extra,idempotency_key:key})
      saved()
    } catch(e) {setError(e instanceof Error ? e.message : "提交审批失败")} finally {setSaving(false)}
  }
  return <Modal open title={`提交招聘需求审批 · ${row.request_number}`} okText="提交审批" confirmLoading={saving}
    okButtonProps={{disabled:!version}} onOk={()=>void submit()} onCancel={()=>{if(!saving)close()}}>
    {error && <Alert showIcon type="error" title={error}/>}
    {!loading && !versions.length && !error && <Alert type="info" showIcon title="尚无已发布的招聘需求审批模板" description="请在流程中心选择招聘需求场景，配置并发布模板，再返回这里提交。"/>}
    <Typography.Paragraph>选择流程中心已发布的审批模板；审批通过后仍须 HR 手动发布职位。</Typography.Paragraph>
    <Typography.Paragraph>薪酬区间：{salaryLabel(row)}</Typography.Paragraph>
    <Select aria-label="审批模板" placeholder="请选择审批模板" style={{width:"100%"}} loading={loading} value={selected}
      options={versions.map(v=>({value:v.id,label:`${v.definition.name} · V${v.version}`}))}
      onChange={v=>{setSelected(v);setExtra({})}}/>
    {version && <FormRenderer token={token} definition={version.definition} labels={labels} values={{...bound,...extra}}
      permissions={Object.fromEntries(boundKeys.map(k=>[k,"readonly"]))}
      onChange={values=>setExtra(Object.fromEntries(Object.entries(values).filter(([k])=>!(k in bound))))}/>}
  </Modal>
}
