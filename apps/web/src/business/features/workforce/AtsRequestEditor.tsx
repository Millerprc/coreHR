// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// ATS-REQUEST-20261202: 基础资料按启用状态引用；一张需求限定一个部门、职位和招聘类型。
import { businessDate } from "../../../shared/businessDate"
import { Alert, Button, Col, Form, Input, InputNumber, Modal, Row, Select, Typography } from "antd"
import { useEffect, useState } from "react"
import { approvalKey, atsRequestApi } from "./atsRequestApi"
import type { OrganizationOption, RecruitmentRequest } from "./types"
import { salaryFromK, salaryInK, salaryLabel } from "../../../shared/recruitmentSalary"
import { FormRenderer } from "../bpms/FormRenderer"
import type { Version } from "../bpms/api"
import { boundKeys } from "./AtsRequestApproval"
import type { CampusBatch } from "./campusBatches"
import { RequestContactSelect } from "./RequestContactSelect"

const required = [{required:true, message:"此项为必填"}]
const salaryRules = [...required,{pattern:/^\d{1,9}(?:\.\d{1,5})?$/,message:"请输入非负 K 金额，最多 9 位整数、5 位小数"}]
// 原流程的扩展字段如使用这些业务键，也由拟议单据绑定，不接收第二份人工输入。
const changeBoundKeys=[...boundKeys,"campus_batch_code","target_month"] as const
const monthStart=(month:unknown)=>month ? month+"-01" : null
type Props = { token: string; row: RecruitmentRequest | null; mode?: "modify"|"change"; close: () => void; saved: () => void }
export function AtsRequestEditor({token,row,mode,close,saved}:Props) {
  const [form] = Form.useForm()
  const fields = Form.useWatch([],form) ?? {}
  const [version,setVersion] = useState<Version>()
  const [extra,setExtra] = useState<Record<string,unknown>>({})
  const [key] = useState(()=>mode==="change"?approvalKey():"")
  const bound = Object.fromEntries(changeBoundKeys.map(k=>[k,k==="request_number"?row?.request_number:
    k==="target_month"?monthStart(fields[k]):k==="campus_batch_code"?(fields.recruitment_type_code==="CAMPUS"?fields[k]??null:null):
    k==="salary_min"||k==="salary_max"?fields[k]==null?null:Number(salaryFromK(fields[k])):fields[k]]))
  const [types,setTypes] = useState<{value:string;label:string}[]>([])
  const [locations,setLocations]=useState<{code:string;name:string;is_active:boolean}[]>([])
  const [locationError,setLocationError]=useState("")
  useEffect(()=>{
    let active=true
    atsRequestApi.locations(token).then(r=>{if(active)setLocations(r.items)}).catch(()=>{if(active)setLocationError("工作地下拉选项未能加载，请重新打开表单")})
    return ()=>{active=false}
  },[token])
  const [batches,setBatches] = useState<CampusBatch[]|null>(null)
  const batchCode=Form.useWatch("campus_batch_code",form)
  const selectedBatch=batches?.find(b=>b.code===batchCode)
  const [batchError,setBatchError] = useState("")
  const isCampus = Form.useWatch("recruitment_type_code",form) === "CAMPUS"
  // 仅校招需求引用批次，切换其他招聘类型不把旧批次带回服务端。
  useEffect(()=>{
    if(!isCampus)return
    let active=true
    setBatches(null);setBatchError("")
    atsRequestApi.batches(token).then(page=>{
      // 草稿和审批提案都能提前准备；只有直接修改已发布职位，才需要批次今天即开放。
      if(active)setBatches(page.items.filter(x=>x.status==="active" || (mode!=="modify" && x.status==="upcoming")))
    }).catch(e=>{if(active)setBatchError(e instanceof Error?e.message:"校招批次读取失败")})
    return ()=>{active=false}
  },[token,isCampus,mode])
  const [error,setError] = useState("")
  // 已发布需求的变更必须走原模板；加载失败时不能降级成直接保存。
  useEffect(()=>{
    if(mode!=="change" || !row)return
    let active=true
    atsRequestApi.approvalVersion(token,row.id).then(v=>{if(active)setVersion(v)})
      .catch(e=>{if(active)setError(e instanceof Error?e.message:"原审批模板加载失败")})
    return ()=>{active=false}
  },[token,row,mode])
  const [saving,setSaving] = useState(false)
  const [typesLoading,setTypesLoading] = useState(true)
  const day = Form.useWatch("valid_from",form) || ""
  const [catalog,setCatalog] = useState<{day:string;organizations:OrganizationOption[];jobs:OrganizationOption[];error?:string}>()
  const [retry,setRetry]=useState(0)
  const current = catalog?.day === day ? catalog : undefined
  const organizations=current?.organizations ?? [], jobs=current?.jobs ?? []
  // 按招聘生效时点查目录；忽略旧请求，原选项在新时点失效时要求重新选择。
  useEffect(()=>{
    let active=true
    setCatalog(undefined)
    Promise.all([atsRequestApi.directory(token,"organizations",day),atsRequestApi.directory(token,"jobs",day)])
      .then(([org,job])=>{
        if(!active || (form.getFieldValue("valid_from")||"")!==day)return
        if(!org.some(i=>i.id===form.getFieldValue("organization_id")))form.setFieldValue("organization_id",undefined)
        if(!mode && !job.some(i=>i.id===form.getFieldValue("job_id")))form.setFieldValue("job_id",undefined)
        setCatalog({day,organizations:org,jobs:job})
      }).catch(e=>{if(active)setCatalog({day,organizations:[],jobs:[],error:e instanceof Error?e.message:"部门或职位加载失败"})})
    return ()=>{active=false}
  },[token,day,form,retry,mode])
  useEffect(()=>{
    let active = true
    atsRequestApi.types(token).then(page=>{
      if(active)setTypes(page.items.filter(i=>i.is_active).map(i=>({value:i.code,label:i.name})))
    }).catch(e=>{if(active)setError(e.message)}).finally(()=>{if(active)setTypesLoading(false)})
    return ()=>{active=false}
  },[token])
  const save = async (values:Record<string,unknown> & {salary_min:string;salary_max:string})=>{
    setSaving(true);setError("")
    try {
      const {change_reason,...request}=values
      const proposed={...request,target_month:monthStart(request.target_month),
        leader_person_ids:request.leader_person_ids??[],hrg_person_ids:request.hrg_person_ids??[],
        salary_min:salaryFromK(values.salary_min),salary_max:salaryFromK(values.salary_max)}
      if(mode==="change" && row && version) {
        await atsRequestApi.change(token,row.id,{proposed,change_reason:String(change_reason).trim(),
          expected_revision:row.revision,version_id:version.id,values:extra,idempotency_key:key})
      } else if(mode!=="change") {
        await atsRequestApi.save(token,row?.id,proposed,mode==="modify"?row?.revision:undefined)
      } else return
      saved()
    } catch(e) {setError(e instanceof Error?e.message:"保存失败")} finally {setSaving(false)}
  }
  return <Modal open width={720} title={mode==="change"?"变更已发布招聘需求":mode==="modify"?"修改已发布招聘需求":row ? "编辑招聘需求" : "新建招聘需求"}
    okText={mode==="change"?"提交变更审批":mode==="modify"?"保存修改":"保存草稿"} confirmLoading={saving}
    okButtonProps={{disabled:!types.length || !current || !!current.error || (isCampus && !batches?.length) || (mode==="change" && !version)}} onOk={()=>form.submit()} onCancel={()=>{if(!saving)close()}}>
    {error && <Alert type="error" showIcon title={error}/>}
    {mode && <Alert type="info" showIcon title={mode==="change"?"审批通过后更新职位；审批期间保留当前发布内容。":"保存后立即更新已发布职位，无需审批。"}/>}
    {current?.error && <Alert type="error" showIcon title={current.error} action={<Button onClick={()=>setRetry(n=>n+1)}>重试</Button>}/>}
    {!typesLoading && !types.length && !error && <Alert type="warning" title="暂无启用的招聘类型，请先在招聘基础资料维护。"/>}
    <Form form={form} layout="vertical" requiredMark="optional" onFinish={save} initialValues={row ? {...row,salary_min:salaryInK(row.salary_min),salary_max:salaryInK(row.salary_max),target_month: row.target_month?.slice(0,7)} : {currency:"CNY",salary_period:"month",requested_count:1, target_month:businessDate().slice(0, 7)}}>
      <Row gutter={16}>
        <Col xs={24} sm={12}><Form.Item label="部门" name="organization_id" rules={required}><Select showSearch optionFilterProp="label" options={organizations.map(x=>({value:x.id,label:x.name+" ("+x.code+")"}))}/></Form.Item></Col>
        <Col xs={24} sm={12}><Form.Item label="职位" name="job_id" rules={required} extra={mode?"已发布需求保留原职位关联，可修改职位展示名称。":undefined}><Select disabled={!!mode} showSearch optionFilterProp="label" options={jobs.map(x=>({value:x.id,label:x.name+" ("+x.code+")"}))} onChange={id=>{if(!form.getFieldValue("position_title"))form.setFieldValue("position_title",jobs.find(x=>x.id===id)?.name)}}/></Form.Item></Col>
        <Col xs={24} sm={12}><Form.Item label="招聘类型" name="recruitment_type_code" rules={required}><Select loading={typesLoading} options={types}/></Form.Item></Col>
        <Col xs={24} sm={12}><Form.Item label="工作地" name="work_location_codes" extra={locationError||undefined}><Select aria-label="工作地" mode="multiple" allowClear showSearch optionFilterProp="label" placeholder="选择一个或多个城市" options={locations.filter(i=>i.is_active||row?.work_location_codes?.includes(i.code)).map(i=>({value:i.code,label:i.name,disabled:!i.is_active}))}/></Form.Item></Col>
        <Col xs={24} sm={12}><Form.Item label="上级领导" name="leader_person_ids"><RequestContactSelect token={token} label="上级领导" initial={row?.leader_persons}/></Form.Item></Col>
        <Col xs={24} sm={12}><Form.Item label="HRG" name="hrg_person_ids"><RequestContactSelect token={token} label="HRG" initial={row?.hrg_persons}/></Form.Item></Col>
        {isCampus && <Col xs={24} sm={12}><Form.Item label="校招批次" name="campus_batch_code" preserve={false} rules={[...required,{validator:(_,v)=>v&&batches&&!batches.some(x=>x.code===v)?Promise.reject(new Error("请选择可用的校招批次")):Promise.resolve()}]}
          extra={batchError || (selectedBatch?`批次有效期：${selectedBatch.valid_from} 至 ${selectedBatch.valid_to}；职位起止日期不能超出此范围。`:batches?.length===0?"暂无可用批次，请先在招聘基础资料维护。":"批次到期后职位停止展示与投递。")}><Select loading={!batches&&!batchError} options={batches?.map(x=>({value:x.code,label:x.name}))??[]}/></Form.Item></Col>}
        <Col xs={24} sm={12}><Form.Item label="职位展示名称" name="position_title" rules={required}><Input maxLength={100}/></Form.Item></Col>
        <Col xs={24} sm={12}><Form.Item label="需求人数" name="requested_count" rules={required}><InputNumber min={1} max={10000} precision={0}/></Form.Item></Col>
        <Col xs={24} sm={12}><Form.Item label="目标月份" name="target_month"><Input type="month"/></Form.Item></Col>
        <Col xs={24} sm={12}><Form.Item label="有效期开始" name="valid_from" dependencies={["campus_batch_code","recruitment_type_code"]} rules={[...required,{validator:(_,v)=>isCampus && selectedBatch?.valid_from && v && v<selectedBatch.valid_from?Promise.reject(new Error("开始日期早于批次开始日期")):Promise.resolve()}]}><Input type="date"/></Form.Item></Col>
        <Col xs={24} sm={12}><Form.Item label="有效期结束" name="valid_to" dependencies={["valid_from","campus_batch_code","recruitment_type_code"]} rules={[...required,({getFieldValue})=>({validator:(_,v)=>v && v<getFieldValue("valid_from")?Promise.reject(new Error("结束日期不得早于开始日期")):
          isCampus && selectedBatch?.valid_to && v && v>selectedBatch.valid_to?Promise.reject(new Error("结束日期晚于批次结束日期")):Promise.resolve()})]}><Input type="date"/></Form.Item></Col>
        <Col xs={12} sm={6}><Form.Item label="薪酬下限（K）" name="salary_min" rules={salaryRules}><InputNumber min={0} stringMode placeholder="如 8" style={{width:"100%"}}/></Form.Item></Col>
        <Col xs={12} sm={6}><Form.Item label="薪酬上限（K）" name="salary_max" dependencies={["salary_min"]} rules={[...salaryRules,({getFieldValue})=>({validator:(_,v)=>v!=null && Number(v)<Number(getFieldValue("salary_min"))?Promise.reject(new Error("上限不得低于下限")):Promise.resolve()})]}><InputNumber min={0} stringMode placeholder="如 12" style={{width:"100%"}}/></Form.Item></Col>
        <Col xs={12} sm={6}><Form.Item label="币种" name="currency" rules={[...required,{pattern:/^[A-Z]{3}$/,message:"请输入三位大写币种代码"}]}><Input maxLength={3}/></Form.Item></Col>
        <Col xs={12} sm={6}><Form.Item label="计薪周期" name="salary_period" rules={required}><Select options={[{label:"月薪",value:"month"},{label:"年薪",value:"year"}]}/></Form.Item></Col>
      </Row>
      <Typography.Paragraph type="secondary">按 K 填写，例如 8 表示 8,000。薪酬区间：{salaryLabel({...fields,salary_min:salaryFromK(fields.salary_min),salary_max:salaryFromK(fields.salary_max)})}</Typography.Paragraph>
      <Form.Item label="职位描述（JD）" name="jd" rules={required}><Input.TextArea rows={3}/></Form.Item>
      <Form.Item label="需求原因" name="reason" rules={required}><Input.TextArea rows={2} maxLength={5000}/></Form.Item>
      {mode==="change" && <Form.Item label="变更原因" name="change_reason" rules={[{required:true,whitespace:true,message:"请填写变更原因"}]}><Input.TextArea rows={2} maxLength={500}/></Form.Item>}
    </Form>
    {mode==="change" && version && <>
      <Typography.Title level={5}>原审批流程：{version.definition.name} · V{version.version}</Typography.Title>
      <FormRenderer token={token} definition={version.definition} values={{...bound,...extra}}
        labels={{organization_id:organizations.find(o=>o.id===fields.organization_id)?.name??"",job_id:jobs.find(j=>j.id===fields.job_id)?.name??""}}
        permissions={Object.fromEntries(changeBoundKeys.map(k=>[k,"readonly"]))}
        onChange={v=>setExtra(Object.fromEntries(Object.entries(v).filter(([k])=>!(k in bound))))}/>
    </>}
  </Modal>
}
