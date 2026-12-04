// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-20261201: explicit directed graph; publication always validates on the server.
import { Alert, Button, Card, Col, Empty, Form, Input, Row, Select, Space, Typography } from "antd"
import { useState } from "react"
import type { BPMSDefinition, FlowNode } from "./generated"
import { ConditionEditor } from "./ConditionEditor"
import { canEditApprovalField, newNode, nodeLabels } from "./designer"
import { DirectorySelect } from "./DirectorySelect"
import { FlowCanvas } from "./FlowCanvas"
import { connectionError, edgeKey } from "./flowCanvasModel"

export function FlowDesigner({ token, value, onChange: commit, disabled=false }: { token:string; value: BPMSDefinition; onChange: (value: BPMSDefinition) => void; disabled?:boolean }) {
  const onChange=(next:BPMSDefinition)=>{if(!disabled)commit(next)}
  const [selected, setSelected] = useState<string | null>(null)
  const [selectedEdge,setSelectedEdge]=useState<string|null>(null)
  const [source,setSource]=useState<string>()
  const [target,setTarget]=useState<string>()
  const [error,setError]=useState<string|null>(null)
  const edgeIndex=value.edges.findIndex(e=>edgeKey(e)===selectedEdge)
  const selectedLine=value.edges[edgeIndex]
  const connect=(from:string,to:string)=>{const issue=connectionError(value,from,to);setError(issue);if(!issue)onChange({...value,edges:[...value.edges,{source:from,target:to,condition:null,is_default:true}]})}
  const selectNode=(id:string)=>{setSelected(id);setSelectedEdge(null)}
  const node = value.nodes.find(n => n.id === selected)
  const options = value.nodes.map(n => ({ value: n.id, label: n.label }))
  const update = (patch: Partial<FlowNode>) => { if (node) onChange({ ...value, nodes: value.nodes.map(n => n.id === node.id ? { ...n, ...patch } : n) }) }
  return <fieldset disabled={disabled} style={{border:0,padding:0,margin:0,minWidth:0}}><Space orientation="vertical" style={{ width: "100%" }}>
    {/* BPMS-ACTIVATE-20261201: cc is not publishable until delivery permissions are implemented. */}
    <Space wrap>{(Object.keys(nodeLabels) as FlowNode["type"][]).filter(type=>type!=="cc").map(type => <Button key={type} disabled={disabled||value.nodes.length>=100||((type==="start"||type==="end")&&value.nodes.some(n=>n.type===type))} onClick={() => { const next = newNode(type); onChange({ ...value, nodes: [...value.nodes, next] }); selectNode(next.id) }}>添加{nodeLabels[type]}</Button>)}</Space>
    <Typography.Text type="secondary">拖动节点调整布局，从节点下方圆点拖至目标上方圆点连线；点击节点或连线配置属性。缩放和平移不改变审批顺序，保存草稿后保留布局。</Typography.Text>
    {error&&<Alert type="warning" title={error} closable={{ onClose: () => setError(null) }}/>}
    <Row gutter={[16,16]}><Col xs={24} lg={16}><Card title="流程画布">
      <FlowCanvas value={value} onChange={onChange} selected={selected} selectedEdge={selectedEdge} onSelect={selectNode} onSelectEdge={id=>{setSelectedEdge(id);setSelected(null)}} onConnect={connect} disabled={disabled}/>
      <Space wrap style={{marginTop:12}}>{value.nodes.map(n => <Button key={n.id} type={selected === n.id ? "primary" : "default"} onClick={() => selectNode(n.id)}>{nodeLabels[n.type]}：{n.label}</Button>)}</Space>
    </Card></Col><Col xs={24} lg={8}><Card title={selectedLine?"连线属性":"节点属性"}>{selectedLine?<Space orientation="vertical"><Typography.Text>{value.nodes.find(n=>n.id===selectedLine.source)?.label} → {value.nodes.find(n=>n.id===selectedLine.target)?.label}</Typography.Text><ConditionEditor value={selectedLine.condition} fields={value.fields} onChange={condition=>onChange({...value,edges:value.edges.map((e,i)=>i===edgeIndex?{...e,condition,is_default:condition===null}:e)})}/><Button danger onClick={()=>{onChange({...value,edges:value.edges.filter((_,i)=>i!==edgeIndex)});setSelectedEdge(null)}}>删除选中连线</Button></Space>:!node ? <Empty description="选择流程节点或连线" /> : <Form layout="vertical" disabled={disabled}>
      <Form.Item label="节点名称"><Input value={node.label} onChange={e => update({ label: e.target.value })} /></Form.Item>
      {(["approval", "cc", "simulated_signature"] as string[]).includes(node.type) && <>
        {/* BPMS-SCENARIOS-20261201: simulated signing is a separate manual task, never a real electronic signature. */}
        {node.type==="simulated_signature" && <Alert type="warning" title="仅模拟签署，不产生真实电子签名或法律签署效果；签署表单不可编辑。"/>}
        <Form.Item label="办理人来源"><Select value={node.assignee_kind} options={[{ value: "fixed", label: "固定账号" }, { value: "department_head", label: value.adapter==="preboarding"?"拟入职部门负责人":value.adapter==="recruitment_request"?"招聘部门负责人":"员工部门负责人" }, { value: "hrg", label: value.adapter==="preboarding"?"拟入职部门 HRG":value.adapter==="recruitment_request"?"招聘部门 HRG":"员工 HRG" }]} onChange={assignee_kind => update({ assignee_kind })} /></Form.Item>
        {/* BPMS-ACTIVATE-20261201: use searchable enabled account options rather than asking users for UUIDs. */}
        {node.assignee_kind === "fixed" && <Form.Item label="办理账号"><DirectorySelect token={token} kind="user" multiple ariaLabel="办理账号" value={node.assignee_ids} onChange={assignee_ids => update({ assignee_ids })} /></Form.Item>}
        <Typography.Text type="secondary">字段权限：未指定的字段默认只读。</Typography.Text>
        <Typography.Paragraph type="secondary">目录关联请在发起时填写；快照、只读字段与业务场景字段不可在审批中修改。预入职流程按拟入职部门确定动态办理人。</Typography.Paragraph>
        <Form.Item label="多人办理模式"><Select value={node.sign_mode} options={[{ value: "all", label: "会签：全部同意" }, { value: "any", label: "或签：任一同意" }]} onChange={sign_mode => update({ sign_mode })} /></Form.Item>
        {value.fields.map(field => <Form.Item key={field.key} label={field.label}><Select aria-label={`${field.label}字段权限`} value={node.field_permissions[field.key] ?? "readonly"} options={[{value:"hidden",label:"隐藏"},{value:"readonly",label:"只读"},{value:"edit",label:"可编辑",disabled:node.type==="simulated_signature" || !canEditApprovalField(value.adapter,field)}]} onChange={permission => {if(permission!=="edit" || (node.type!=="simulated_signature" && canEditApprovalField(value.adapter,field)))update({ field_permissions: { ...node.field_permissions, [field.key]: permission } })}} /></Form.Item>)}
      </>}
      <Button danger onClick={() => { onChange({ ...value, nodes: value.nodes.filter(n => n.id !== node.id), edges: value.edges.filter(e => e.source !== node.id && e.target !== node.id) }); setSelected(null) }}>删除节点及相关连线</Button>
    </Form>}</Card></Col></Row>
    <Card title="连线与分支" extra={<Space wrap><Select aria-label="新连线起点" placeholder="起点" value={source} options={options} style={{width:120}} onChange={setSource}/><Select aria-label="新连线终点" placeholder="终点" value={target} options={options} style={{width:120}} onChange={setTarget}/><Button disabled={disabled||!source||!target} onClick={()=>{if(source&&target)connect(source,target)}}>添加连线</Button></Space>}>
      {value.edges.map((edge, i) => {
        const updateEdge = (patch: Partial<typeof edge>) => {const next={...edge,...patch};if(patch.source||patch.target){const issue=connectionError({...value,edges:value.edges.filter((_,index)=>index!==i)},next.source,next.target);setError(issue);if(issue)return}onChange({ ...value, edges: value.edges.map((e, index) => index === i ? next : e) })}
        return <Card size="small" key={edgeKey(edge)} style={{ marginBottom: 8 }}><Space wrap><Select aria-label="起点" value={edge.source} options={options} style={{ width: 170 }} onChange={source => updateEdge({ source })} /> → <Select aria-label="终点" value={edge.target} options={options} style={{ width: 170 }} onChange={target => updateEdge({ target })} /><Button danger onClick={() => onChange({ ...value, edges: value.edges.filter((_, index) => index !== i) })}>删除连线</Button></Space><ConditionEditor value={edge.condition} fields={value.fields} onChange={condition => updateEdge({ condition, is_default: condition === null })} /></Card>
      })}
    </Card>
  </Space></fieldset>
}
