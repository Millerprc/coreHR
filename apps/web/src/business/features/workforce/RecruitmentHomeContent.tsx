// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Alert, Button, Form, Input, InputNumber, Modal, Popconfirm, Select, Space, Switch, Table, Tag } from "antd"
import { useCallback, useEffect, useRef, useState } from "react"
import { apiRequest } from "../../client"
import { getBatches, type CampusBatch } from "./campusBatches"

const base="/api/v1/ats/home-content"
const kinds={banner:"Banner",notice:"公告",faq:"常见问题"}
const scopes={all:"全部首页",social:"社招首页",campus:"校招首页",batch:"指定校招批次"}
const options=(labels:Record<string,string>)=>Object.entries(labels).map(([value,label])=>({value,label}))
type Content={
  kind:keyof typeof kinds; scope:keyof typeof scopes; campus_batch_code?:string|null; title:string; body?:string
  desktop_image?:string|null; mobile_image?:string|null; link_url?:string|null; pinned:boolean; sort_order:number
  starts_on?:string|null; ends_on?:string|null
}
type RecordRow=Content & {id:string; revision:number; status:"draft"|"published"}
const required=[{required:true,message:"请填写此项"}]
const empty:Content={kind:"banner",scope:"all",title:"",sort_order:0,pinned:false}

function UploadImage({value,onChange,id,busy}:{value?:string|null;onChange?:(v:string|null)=>void;id?:string;busy?:(value:boolean)=>void}){
  const [error,setError]=useState("")
  const [reading,setReading]=useState(false)
  async function read(file?:File){
    if(!file)return
    setError("")
    if(!["image/png","image/jpeg","image/webp"].includes(file.type)||file.size>256*1024){
      setError("请选择不超过 256 KiB 的 PNG、JPEG 或 WebP 图片");return
    }
    setReading(true);busy?.(true)
    try{
      const data=await new Promise<string>((resolve,reject)=>{
        const reader=new FileReader();reader.onload=()=>resolve(String(reader.result));reader.onerror=()=>reject(new Error("无法读取图片"));reader.readAsDataURL(file)
      })
      onChange?.(data)
    }catch(e){setError(e instanceof Error?e.message:"无法读取图片")}
    finally{setReading(false);busy?.(false)}
  }
  return <Space vertical align="start">
    {value&&<img src={value} alt="当前配图预览" style={{maxWidth:"100%",maxHeight:130,objectFit:"contain"}}/>}
    <input id={id} type="file" disabled={reading} accept="image/png,image/jpeg,image/webp" onChange={e=>{void read(e.target.files?.[0]);e.target.value=""}}/>
    {value&&<Button size="small" disabled={reading} onClick={()=>onChange?.(null)}>移除图片</Button>}
    {error&&<Alert type="error" title={error}/>}
  </Space>
}

export function RecruitmentHomeContent({token}:{token:string}){
  const [rows,setRows]=useState<RecordRow[]>([]),[page,setPage]=useState(1),[total,setTotal]=useState(0)
  const [busy,setBusy]=useState(false),[loading,setLoading]=useState(false),[error,setError]=useState("")
  const [batchError,setBatchError]=useState(""),[batches,setBatches]=useState<CampusBatch[]>([])
  const [editor,setEditor]=useState<RecordRow|null|undefined>(),[preview,setPreview]=useState<RecordRow|null>(null)
  const [draftError,setDraftError]=useState(""),[reads,setReads]=useState(0)
  const [form]=Form.useForm<Content>(),kind=Form.useWatch("kind",form),scope=Form.useWatch("scope",form)
  const seq=useRef(0)
  const load=useCallback(async()=>{
    const id=++seq.current;setLoading(true);setError("")
    try{const result=await apiRequest<{items:RecordRow[];total:number}>(base+"?offset="+((page-1)*20)+"&limit=20",token)
      if(id===seq.current){setRows(result.items);setTotal(result.total)}
    }catch(e){if(id===seq.current)setError(e instanceof Error?e.message:"运营内容读取失败")}finally{if(id===seq.current)setLoading(false)}
  },[token,page])
  useEffect(()=>{void load();return ()=>{seq.current++}},[load])
  useEffect(()=>{
    if(scope!=="batch")return
    let live=true;setBatchError("")
    getBatches(token).then(r=>{if(live)setBatches(r.items)}).catch(e=>{if(live)setBatchError(e instanceof Error?e.message:"批次读取失败")})
    return ()=>{live=false}
  },[scope,token])
  function open(row:RecordRow|null){setEditor(row);setDraftError("");form.resetFields();form.setFieldsValue(row??empty)}
  async function detail(row:RecordRow,edit:boolean){
    setError("");setBusy(true)
    try{const item=await apiRequest<RecordRow>(base+"/"+row.id,token)
      if(edit && item.status==="draft")open(item);else setPreview(item)
    }catch(e){setError(e instanceof Error?e.message:"读取运营内容失败")}finally{setBusy(false)}
  }
  async function save(values:Content){
    setDraftError("");setBusy(true)
    // ATS-HOME：运营内容不带旧分类或旧投放范围的私有字段，已发布稿须先下线。
    const body:Content={...values,sort_order:values.sort_order??0,body:values.body?.trim()||"",title:values.title.trim(),
      desktop_image:values.kind==="banner"?values.desktop_image??null:null,mobile_image:values.kind==="banner"?values.mobile_image??null:null,
      link_url:values.kind==="banner"?values.link_url?.trim()||null:null,
      campus_batch_code:values.scope==="batch"?values.campus_batch_code:null,
      starts_on:values.starts_on||null,ends_on:values.ends_on||null}
    try{await apiRequest(editor?base+"/"+editor.id+"?revision="+editor.revision:base,token,{method:editor?"PUT":"POST",body})
      setEditor(undefined);if(page===1)await load();else setPage(1)
    }catch(e){setDraftError(e instanceof Error?e.message:"保存运营内容失败")}finally{setBusy(false)}
  }
  async function transition(row:RecordRow){
    setBusy(true);setError("")
    try{await apiRequest(base+"/"+row.id+"/"+(row.status==="draft"?"publish":"offline")+"?revision="+row.revision,token,{method:"POST"});await load()}
    catch(e){setError(e instanceof Error?e.message:"更新发布状态失败")}finally{setBusy(false)}
  }
  const trackRead=(active:boolean)=>setReads(n=>n+(active?1:-1))
  return <>
    <Alert type="info" showIcon title="先保存草稿，预览后发布。候选人仅可看到已发布且在投放期内的内容；指定校招批次还须在批次有效期内。"/>
    <Space className="workspace-heading"><Button type="primary" disabled={busy} onClick={()=>open(null)}>新建运营内容</Button><Button onClick={()=>void load()}>刷新</Button></Space>
    {error&&<Alert type="error" title={error}/>}
    <Table rowKey="id" loading={loading} scroll={{x:850}} dataSource={rows} pagination={{current:page,pageSize:20,total,showSizeChanger:false,onChange:setPage}}
      columns={[{title:"栏目",render:(_,r)=>kinds[r.kind]},{title:"标题 / 问题",dataIndex:"title"},
        {title:"投放范围",render:(_,r)=>r.scope==="batch"?"校招 · "+r.campus_batch_code:scopes[r.scope]},
        {title:"投放期",render:(_,r)=>(r.starts_on??"不限")+" 至 "+(r.ends_on??"不限")},
        {title:"排序",render:(_,r)=>(r.pinned?"置顶 · ":"")+r.sort_order},
        {title:"状态",render:(_,r)=><Tag color={r.status==="published"?"green":"default"}>{r.status==="published"?"已发布":"草稿"}</Tag>},
        {title:"操作",render:(_,r)=><Space wrap><Button type="link" disabled={busy} onClick={()=>void detail(r,false)}>预览</Button>
          {r.status==="draft"&&<Button type="link" disabled={busy} onClick={()=>void detail(r,true)}>编辑</Button>}
          <Popconfirm title={r.status==="draft"?"确认将此内容发布到候选人首页？":"下线后，候选人将不再看到此内容。"} onConfirm={()=>transition(r)}>
            <Button type="link" disabled={busy}>{r.status==="draft"?"发布":"下线"}</Button></Popconfirm></Space>}
      ]}/>
    <Modal open={editor!==undefined} forceRender title={editor?"编辑运营草稿":"新建运营内容"} width={660} onCancel={()=>{if(!busy&&!reads)setEditor(undefined)}}
      onOk={()=>form.submit()} okText="保存草稿" confirmLoading={busy} okButtonProps={{disabled:reads>0}}>
      {draftError&&<Alert type="error" title={draftError}/>}
      <Form layout="vertical" form={form} onFinish={save}>
        <Form.Item name="kind" label="栏目" rules={required}><Select options={options(kinds)}/></Form.Item>
        <Form.Item name="scope" label="投放范围" rules={required}><Select options={options(scopes)}/></Form.Item>
        {scope==="batch"&&<Form.Item name="campus_batch_code" label="校招批次" rules={required} extra={batchError||"可为尚未开始的批次提前准备运营内容。"}><Select showSearch optionFilterProp="label" options={batches.filter(b=>b.status==="active"||b.status==="upcoming").map(b=>({value:b.code,label:b.name+" ("+b.code+")"}))}/></Form.Item>}
        <Form.Item name="title" label={kind==="faq"?"问题":"标题"} rules={[{required:true,whitespace:true,message:"请填写标题或问题"}]}><Input maxLength={120}/></Form.Item>
        <Form.Item name="body" label={kind==="faq"?"答案":kind==="banner"?"副标题":"正文"} rules={kind==="banner"?[]:[{required:true,whitespace:true,message:"请填写正文或答案"}]}><Input.TextArea rows={3} maxLength={4000} showCount/></Form.Item>
        {kind==="banner"&&<>
          <Form.Item name="desktop_image" label="桌面端图片" rules={required} extra="PNG、JPEG、WebP；每张不超过 256 KiB，单边不超过 4096 像素，最多 800 万像素。"><UploadImage busy={trackRead}/></Form.Item>
          <Form.Item name="mobile_image" label="移动端图片" extra="不上传则沿用桌面端图片。"><UploadImage busy={trackRead}/></Form.Item>
          <Form.Item name="link_url" label="跳转链接" rules={[{type:"url",message:"请输入完整网址"},{pattern:/^https:\/\//i,message:"仅支持 HTTPS 链接"}]}><Input placeholder="https://"/></Form.Item>
        </>}
        <Form.Item name="starts_on" label="投放开始日期"><Input type="date"/></Form.Item>
        <Form.Item name="ends_on" label="投放结束日期" dependencies={["starts_on"]} rules={[({getFieldValue})=>({validator:(_,v)=>v && v<getFieldValue("starts_on")?Promise.reject(new Error("结束日期不得早于开始日期")):Promise.resolve()})]}><Input type="date"/></Form.Item>
        <Form.Item name="sort_order" label="排序"><InputNumber min={0} max={99999} precision={0}/></Form.Item>
        <Form.Item name="pinned" label="置顶" valuePropName="checked"><Switch/></Form.Item>
      </Form>
    </Modal>
    <Modal open={!!preview} title="运营内容预览" onCancel={()=>setPreview(null)} footer={null}>
      {preview&&<><Tag>{kinds[preview.kind]}</Tag><h3>{preview.title}</h3><p style={{whiteSpace:"pre-wrap"}}>{preview.body}</p>
        {preview.kind==="banner"&&["桌面端","移动端"].map((label,i)=>{
          const src=i?preview.mobile_image||preview.desktop_image:preview.desktop_image
          return src&&<figure key={label} style={{margin:0}}><figcaption>{label}</figcaption><img src={src} alt={label+" Banner"} style={{maxWidth:"100%",maxHeight:220}}/></figure>
        })}{preview.link_url&&<p>跳转地址：{preview.link_url}</p>}</>}
    </Modal>
  </>
}
