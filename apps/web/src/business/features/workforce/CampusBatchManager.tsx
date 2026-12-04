// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Alert, Button, Form, Input, Modal, Select, Space, Switch, Table, Tag } from "antd"
import { useCallback, useEffect, useState } from "react"
import { apiRequest } from "../../client"
import { batchLabels, batchUrl, employmentLabels, getBatches, seasonLabels, type CampusBatch } from "./campusBatches"

type Values=Pick<CampusBatch,"code"|"name"|"season"|"valid_from"|"valid_to"|"is_active">
const required=[{required:true,message:"请填写此项"}]
export function CampusBatchManager({token}:{token:string}){
  const [rows,setRows]=useState<CampusBatch[]>([]),[loading,setLoading]=useState(false),[error,setError]=useState("")
  const [edit,setEdit]=useState<CampusBatch|null|undefined>(),[saving,setSaving]=useState(false),[saveError,setSaveError]=useState("")
  const [form]=Form.useForm<Values>()
  const load=useCallback(async()=>{
    setLoading(true);setError("")
    try{setRows((await getBatches(token)).items)}catch(e){setError(e instanceof Error?e.message:"读取批次失败")}finally{setLoading(false)}
  },[token])
  useEffect(()=>{void load()},[load])
  function open(item:CampusBatch|null){
    setEdit(item);setSaveError("");form.resetFields()
    form.setFieldsValue(item?{...item,season:item.season==="legacy"?undefined:item.season}:{season:"spring",is_active:true})
  }
  async function save(v:Values){
    setSaving(true);setSaveError("")
    try{
      const {code,...values}=v
      // 只能改打开时看到的版本，防止旧表单无意中重新启用已停用的批次。
      await apiRequest(edit?batchUrl+"/"+encodeURIComponent(edit.code):batchUrl,token,{method:edit?"PUT":"POST",body:edit?{...values,expected_etag:edit.etag}:{...values,code}})
      setEdit(undefined);await load()
    }catch(e){setSaveError(e instanceof Error?e.message:"保存失败")}finally{setSaving(false)}
  }
  return <>
    <Alert showIcon type="info" title="春招面向实习，秋招面向正式。发布校招职位时，当前日期和职位有效期都须在批次有效期内。批次到期或停用后，候选人不能再投递。"/>
    <Space className="workspace-heading"><Button type="primary" onClick={()=>open(null)}>新建校招批次</Button><Button onClick={()=>void load()}>刷新</Button></Space>
    {error&&<Alert type="error" title={error}/>}
    <Table rowKey="code" loading={loading} dataSource={rows} scroll={{x:800}} columns={[
      {title:"编号",dataIndex:"code"},{title:"批次名称",dataIndex:"name"},{title:"场次",render:(_,r)=>seasonLabels[r.season]},
      {title:"用工类型",render:(_,r)=>employmentLabels[r.employment_type]},
      {title:"有效期（含首尾日）",render:(_,r)=>r.valid_from&&r.valid_to?r.valid_from+" 至 "+r.valid_to:"未配置"},
      {title:"状态",render:(_,r)=><Tag color={r.status==="active"?"green":"default"}>{batchLabels[r.status]}</Tag>},
      {title:"操作",render:(_,r)=><Button type="link" size="small" onClick={()=>open(r)}>编辑</Button>}
    ]}/>
    <Modal open={edit!==undefined} title={edit?"编辑校招批次":"新建校招批次"} onCancel={()=>{if(!saving)setEdit(undefined)}} onOk={()=>form.submit()} confirmLoading={saving} okText="保存" forceRender>
      {saveError&&<Alert type="error" title={saveError}/>}
      <Form form={form} layout="vertical" onFinish={save}>
        <Form.Item name="code" label="批次编号" rules={edit?required:[...required,{pattern:/^[A-Z0-9][A-Z0-9_-]{0,49}$/,message:"请用大写字母或数字开头，可含下划线、短横线，最多 50 位"}]}><Input maxLength={50} disabled={!!edit} placeholder="例如 CAMPUS_2027_SPRING"/></Form.Item>
        <Form.Item name="name" label="批次名称" rules={[{required:true,whitespace:true,message:"请填写批次名称"}]}><Input maxLength={200} placeholder="例如 2027 届春季实习招聘"/></Form.Item>
        <Form.Item name="season" label="场次与用工类型" rules={required}><Select options={[
          {value:"spring",label:"春招 · 实习"},{value:"autumn",label:"秋招 · 正式"},
          ...(edit?.season==="demo"?[{value:edit.season,label:seasonLabels[edit.season]}]:[])
        ]}/></Form.Item>
        <Form.Item name="valid_from" label="开始日期" rules={required}><Input type="date"/></Form.Item>
        <Form.Item name="valid_to" label="结束日期" dependencies={["valid_from"]} rules={[...required,({getFieldValue})=>({validator:(_,v)=>v&&v<getFieldValue("valid_from")?Promise.reject(new Error("结束日期不得早于开始日期")):Promise.resolve()})]}><Input type="date"/></Form.Item>
        <Form.Item name="is_active" label="启用批次" valuePropName="checked" extra="停用会立即隐藏该批次下所有在招职位，不删除历史记录。"><Switch/></Form.Item>
      </Form>
    </Modal>
  </>
}
