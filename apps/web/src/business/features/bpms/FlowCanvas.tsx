// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-CANVAS-20261201: drag positions persist in the existing definition; the engine ignores layout.
import { useEffect, useMemo, useState } from "react"
import { theme } from "antd"
import { ReactFlow, Background, Controls, Handle, Position, MarkerType } from "@xyflow/react"
import type { Node, NodeProps } from "@xyflow/react"
import "@xyflow/react/dist/style.css"
import "./FlowCanvas.css"
import type { BPMSDefinition, FlowNode } from "./generated"
import { nodeLabels } from "./designer"
import { connectionError, edgeKey, layoutPosition } from "./flowCanvasModel"

type CanvasNode=Node<{label:string;kind:FlowNode["type"]},"workflow">
function WorkflowNode({data,selected,isConnectable}:NodeProps<CanvasNode>){
  return <div className={`bpms-canvas-node bpms-canvas-node-${data.kind}${selected?" is-selected":""}`}>
    {data.kind!=="start"&&<Handle type="target" position={Position.Top} isConnectable={isConnectable}/>}
    <small>{nodeLabels[data.kind]}</small><strong>{data.label}</strong>
    {data.kind!=="end"&&<Handle type="source" position={Position.Bottom} isConnectable={isConnectable}/>}
  </div>
}
const nodeTypes={workflow:WorkflowNode}
export function FlowCanvas({value,onChange,selected,selectedEdge,onSelect,onSelectEdge,onConnect,disabled=false}:{value:BPMSDefinition;onChange:(next:BPMSDefinition)=>void;selected:string|null;selectedEdge?:string|null;onSelect:(id:string)=>void;onSelectEdge:(id:string)=>void;onConnect:(source:string,target:string)=>void;disabled?:boolean}){
  const {token}=theme.useToken()
  const projected=useMemo<CanvasNode[]>(()=>value.nodes.map((n,i)=>({id:n.id,type:"workflow",position:layoutPosition(n,i),data:{label:n.label,kind:n.type},selected:n.id===selected})),[value.nodes,selected])
  const [nodes,setNodes]=useState(projected)
  useEffect(()=>setNodes(projected),[projected])
  const edges=value.edges.map(e=>({id:edgeKey(e),selected:edgeKey(e)===selectedEdge,source:e.source,target:e.target,label:e.condition?`条件 · ${e.condition.rules.map(r=>value.fields.find(f=>f.key===r.field)?.label??r.field).join("、")}`:"默认",type:"smoothstep",markerEnd:{type:MarkerType.ArrowClosed},style:{stroke:token.colorPrimary,strokeWidth:edgeKey(e)===selectedEdge?3:1.5},labelStyle:{fill:token.colorText}}))
  return <div className="bpms-flow-canvas" style={{"--bpms-border":token.colorBorder,"--bpms-primary":token.colorPrimary,"--bpms-bg":token.colorBgContainer,"--bpms-text":token.colorText,"--bpms-muted":token.colorTextSecondary} as React.CSSProperties} aria-label="流程拖拽画布">
    <ReactFlow<CanvasNode> nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView minZoom={0.25} maxZoom={2} nodeExtent={[[-100000,-100000],[100000,100000]]}
      ariaLabelConfig={{"controls.zoomIn.ariaLabel":"放大","controls.zoomOut.ariaLabel":"缩小","controls.fitView.ariaLabel":"适配视图"}}
      nodesDraggable={!disabled} nodesConnectable={!disabled} edgesReconnectable={false} deleteKeyCode={null}
      onNodesChange={changes=>{
        const next=changes.applyTo(nodes)
        setNodes(next)
        // Persist all moved nodes, including keyboard and multi-selection moves, not just drag-stop's primary node.
        if(!disabled&&value.nodes.some(n=>changes.getForNode(n.id).some(c=>c.type==="position"))) {
          const positions=new Map(next.map(n=>[n.id,n.position]))
          onChange({...value,nodes:value.nodes.map(n=>positions.has(n.id)?{...n,position:positions.get(n.id)!}:n)})
        }
      }}
      onNodeClick={(_,node)=>onSelect(node.id)} onEdgeClick={(_,edge)=>onSelectEdge(edge.id)}
      isValidConnection={connection=>!disabled&&connectionError(value,connection.source,connection.target)===null}
      onConnect={connection=>{if(!disabled)onConnect(connection.source,connection.target)}}>
      <Background gap={20}/><Controls showInteractive={false}/>
    </ReactFlow>
  </div>
}
