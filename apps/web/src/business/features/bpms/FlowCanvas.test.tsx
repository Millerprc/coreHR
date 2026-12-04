// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-CANVAS-20261201: exercise library event boundaries without relying on jsdom geometry.
import { fireEvent, render, screen } from "@testing-library/react"
import { expect, it, vi } from "vitest"
import { FlowCanvas } from "./FlowCanvas"
import { emptyDefinition, newNode } from "./designer"

const handlers=vi.hoisted(()=>({current:{} as Record<string,unknown>}))
vi.mock("@xyflow/react",()=>({
  ReactFlow:(props:Record<string,unknown>)=>{handlers.current=props;return <div><button onClick={()=> (props.onNodesChange as Function)({applyTo:(nodes:Array<{id:string;position:{x:number;y:number}}>)=>nodes.map(n=>n.id==="a"?{...n,position:{x:222,y:333}}:n),getForNode:(id:string)=>id==="a"?[{type:"position"}]:[]})}>mock drag</button><button onClick={()=> (props.onEdgeClick as Function)(null,{id:"s::a"})}>mock edge</button></div>},
  Background:()=>null,Controls:()=>null,Handle:()=>null,Position:{Top:"top",Bottom:"bottom"},MarkerType:{ArrowClosed:"arrow"},
}))
it("persists drag positions without changing workflow or conditions and selects edges",()=>{
  const value={...emptyDefinition(),nodes:[newNode("start","s"),newNode("approval","a"),newNode("end","e")],edges:[{source:"s",target:"a",condition:null,is_default:true}]}
  const change=vi.fn(),select=vi.fn()
  render(<FlowCanvas value={value} onChange={change} selected={null} onSelect={vi.fn()} onSelectEdge={select} onConnect={vi.fn()}/>)
  fireEvent.click(screen.getByText("mock drag"))
  const next=change.mock.calls[0][0]
  expect(next.nodes[1].position).toEqual({x:222,y:333})
  expect(next.edges).toEqual(value.edges)
  expect(next.nodes[1].assignee_ids).toEqual(value.nodes[1].assignee_ids)
  fireEvent.click(screen.getByText("mock edge"))
  expect(select).toHaveBeenCalledWith("s::a")
})
it("blocks drag persistence and connection while saving",()=>{
  const change=vi.fn()
  render(<FlowCanvas value={emptyDefinition()} onChange={change} selected={null} onSelect={vi.fn()} onSelectEdge={vi.fn()} onConnect={vi.fn()} disabled/>)
  fireEvent.click(screen.getByText("mock drag"))
  expect(change).not.toHaveBeenCalled()
  expect(handlers.current.nodesDraggable).toBe(false)
  expect((handlers.current.isValidConnection as Function)({source:"start",target:"end"})).toBe(false)
})
