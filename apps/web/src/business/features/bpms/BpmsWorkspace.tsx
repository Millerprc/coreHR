// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-20261201: explicit drafts/publication and server-owned approvals; no local success fallback.
import { Alert, Button, Drawer, Empty, Form, Input, Modal, Select, Space, Table, Tabs, Tag, Typography } from "antd"
import { useCallback, useEffect, useRef, useState } from "react"
import { bpmsApi } from "./api"
import type { Scenario, Version } from "./api"
import type { BPMSDefinition } from "./generated"
import { emptyDefinition } from "./designer"
import { FlowDesigner } from "./FlowDesigner"
import { FormDesigner } from "./FormDesigner"
import { FormRenderer } from "./FormRenderer"

export function BpmsWorkspace({ token, canAdmin }: { token: string; canAdmin: boolean }) {
  const [versions,setVersions] = useState<Version[]>([])
  const [scenarios,setScenarios] = useState<Scenario[]>([])
  const [loading,setLoading] = useState(false)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState<string | null>(null)
  const [notice,setNotice] = useState<string | null>(null)
  const [editing,setEditing] = useState(false)
  const [active,setActive] = useState<Version | null>(null)
  const [definition,setDefinition] = useState<BPMSDefinition>(emptyDefinition)
  const [dirty,setDirty] = useState(false)
  const [preview,setPreview] = useState(false)
  const [previewValues,setPreviewValues] = useState<Record<string,unknown>>({})
  const [values,setValues] = useState<Record<string,unknown>>({})
  const [requestKey,setRequestKey] = useState(crypto.randomUUID())
  const [applying,setApplying] = useState<Version | null>(null)
  const loadSequence = useRef(0)
  const load = useCallback(async () => {
    const sequence = ++loadSequence.current
    setLoading(true)
    setError(null)
    // PLT-HOME: 我的待办与我的申请移至工作台；流程中心只取设计器所需的数据。
    try {
      if(!canAdmin)return
      const [v,c]=await Promise.allSettled([bpmsApi.versions(token),bpmsApi.scenarios(token)])
      if(sequence!==loadSequence.current)return
      setVersions(v.status==="fulfilled"?v.value.items:[]);setScenarios(c.status==="fulfilled"?c.value.items:[])
      const errors=[v,c].flatMap(r=>r.status==="rejected"?[r.reason instanceof Error?r.reason.message:"部分数据无法加载"]:[])
      if(errors.length)setError(errors.join("；"))
    }
    catch (e) { if(sequence===loadSequence.current)setError(e instanceof Error ? e.message : "加载失败") } finally {if(sequence===loadSequence.current)setLoading(false)}
  },[token,canAdmin])
  useEffect(() => { void load(); return()=>{loadSequence.current+=1} },[load])
  useEffect(() => {
    if (!dirty) return
    const guard = (event:BeforeUnloadEvent) => {event.preventDefault();event.returnValue=""}
    window.addEventListener("beforeunload",guard);return () => window.removeEventListener("beforeunload",guard)
  },[dirty])
  const run = async (action:()=>Promise<void>) => {if(busy)return;setBusy(true);setError(null);setNotice(null);try{await action()}catch(e){setError(e instanceof Error ? e.message : "操作失败")}finally{setBusy(false)}}
  const closeEditor = () => {if(busy)return;if(dirty) Modal.confirm({title:"放弃尚未保存的修改？",okText:"放弃",cancelText:"继续编辑",onOk:()=>{setEditing(false);setDirty(false)}});else setEditing(false)}
  const closeApplication = () => {if(busy)return;if(Object.keys(values).length)Modal.confirm({title:"放弃尚未提交的申请？",okText:"放弃",cancelText:"继续填写",onOk:()=>setApplying(null)});else setApplying(null)}
  const change = (next:BPMSDefinition) => {if(busy)return;setDefinition(next);setDirty(true)}
  const open = (version:Version|null, copy=false) => {setActive(copy?null:version);setDefinition(version ? structuredClone(version.definition) : emptyDefinition());setDirty(copy);setEditing(true);setValues({})}
  // BPMS-SCENARIOS-20261201: replacing a scenario is explicit and never silently discards a configured form/flow.
  const selectScenario = (code:BPMSDefinition["adapter"], fresh=false) => {
    const scenario=scenarios.find(item=>item.code===code)
    if(!scenario || busy)return
    const apply=()=>{if(fresh)open(null);setDefinition({...structuredClone(scenario.definition),code:fresh?scenario.definition.code:definition.code,name:fresh?scenario.definition.name:definition.name});setDirty(true);setPreviewValues({})}
    if(!fresh)Modal.confirm({title:"替换当前表单与流程配置？",content:"将载入所选场景的标准字段和节点，并覆盖当前设计；流程编码和名称保留。",okText:"替换配置",cancelText:"保留当前",onOk:apply})
    else apply()
  }
  const save = async () => {const next = active ? await bpmsApi.save(token,active,definition) : await bpmsApi.create(token,definition);setActive(next);setDefinition(next.definition);setDirty(false);setNotice("草稿已保存");await load()}
  return <Space orientation="vertical" style={{width:"100%"}}>
    <Typography.Title level={3}>流程中心</Typography.Title>
    {error && !editing && !applying && <Alert type="error" title={error} closable={{ onClose: () => setError(null) }} />}
    {notice && !editing && <Alert type="success" title={notice} />}
    {canAdmin ? <Space wrap><Button loading={loading} onClick={()=>void load()}>刷新</Button>{canAdmin && <><Select<BPMSDefinition["adapter"] | null> aria-label="从业务场景创建" placeholder="从业务场景创建" value={null} style={{width:240}} disabled={busy || !scenarios.length} options={scenarios.map(s=>({value:s.code,label:s.name}))} onChange={code=>{if(code)selectScenario(code,true)}}/><Button type="primary" onClick={()=>open(null)}>新建流程</Button></>}</Space> : <Alert type="info" showIcon title="待办与本人发起的申请请在工作台查看。"/>}
    {/* BPMS-CANVAS-20261201: canvas layout is saved with the draft, without changing approval semantics. */}
    {canAdmin && <Alert type="info" title="先设计表单，再配置审批节点、字段权限及条件分支；保存草稿后发布。" description="流程画布支持拖动节点、拉线连接、缩放与平移；点击节点或连线配置属性，保存草稿会保留布局。附件、基础资料绑定和抄送暂未开放。" />}
    {canAdmin && <Tabs defaultActiveKey="definitions" items={[
      {key:"definitions",label:"表单与流程版本",children:<Table rowKey="id" dataSource={versions} loading={loading} locale={{emptyText:<Empty description="尚无流程，请新建并配置表单和审批"/>}} columns={[
        {title:"名称",render:(_,v:Version)=>v.definition.name},{title:"编码",dataIndex:"code"},{title:"版本",dataIndex:"version"},{title:"状态",render:(_,v:Version)=><Tag>{v.status==="published"?"已发布":"草稿"}</Tag>},
        {title:"操作",render:(_,v:Version)=><Space wrap>{canAdmin && <><Button onClick={()=>open(v,v.status==="published")}>{v.status==="published"?"创建新版本":"设计"}</Button>{v.status!=="published" && <Button disabled={busy} onClick={()=>void run(async()=>{await bpmsApi.publish(token,v);setNotice("发布成功");await load()})}>发布</Button>}</>}{v.status==="published" && v.definition.adapter==="recruitment_request" && <Typography.Text type="secondary">从招聘需求发起</Typography.Text>}{v.status==="published" && v.definition.adapter!=="recruitment_request" && <Button onClick={()=>{setApplying(v);setValues({});setRequestKey(crypto.randomUUID())}}>发起申请</Button>}</Space>},
      ]}/>},
    ]}/>}
    <Drawer title="表单与流程设计" open={editing} onClose={closeEditor} size="large" styles={{wrapper:{width:"min(1400px, 96vw)"}}} extra={<Space><Button onClick={()=>setPreview(true)}>预览表单</Button><Button type="primary" loading={busy} onClick={()=>void run(save)}>保存草稿</Button></Space>}>
      {/* BPMS-ACTIVATE-20261201: feedback must remain visible above the drawer mask, not behind it. */}
      {editing && error && <Alert type="error" title={error} />}
      {editing && notice && <Alert type="success" title={notice} />}
      <Form layout="inline"><Form.Item label="流程编码"><Input disabled={active!==null} value={definition.code} onChange={e=>change({...definition,code:e.target.value})}/></Form.Item><Form.Item label="名称"><Input value={definition.name} onChange={e=>change({...definition,name:e.target.value})}/></Form.Item><Form.Item label="业务场景"><Select aria-label="业务场景" value={definition.adapter} disabled={busy || !scenarios.length} style={{width:220}} options={scenarios.map(s=>({value:s.code,label:s.name}))} onChange={adapter=>selectScenario(adapter)}/></Form.Item></Form>
      {scenarios.find(s=>s.code===definition.adapter)?.description && <Typography.Paragraph type="secondary" style={{marginTop:12}}>{scenarios.find(s=>s.code===definition.adapter)?.description}</Typography.Paragraph>}
      <Alert style={{marginTop:16}} type="info" title="草稿可修改；发布后修改将创建新版本。空审批人、无效分支或未支持节点会被服务端阻止发布。"/>
      <Tabs items={[{key:"form",label:"表单设计",children:<FormDesigner value={definition} onChange={change}/>},{key:"flow",label:"流程设计",children:<FlowDesigner token={token} value={definition} onChange={change} disabled={busy}/>}]} />
    </Drawer>
    <Modal title="表单预览" open={preview} onCancel={()=>setPreview(false)} footer={null} width={800}>{preview && <FormRenderer token={token} definition={definition} values={previewValues} onChange={setPreviewValues}/>}</Modal>
    <Drawer title="发起申请" open={applying!==null} onClose={closeApplication} size="large" extra={<Button type="primary" loading={busy} onClick={()=>void run(async()=>{if(!applying)return;await bpmsApi.submit(token,applying,values,requestKey);setApplying(null);setNotice("申请已提交");await load()})}>提交申请</Button>}>
      {applying && error && <Alert type="error" title={error} />}
      {applying && <FormRenderer key={requestKey} token={token} definition={applying.definition} values={values} onChange={setValues}/>}
    </Drawer>
  </Space>
}
