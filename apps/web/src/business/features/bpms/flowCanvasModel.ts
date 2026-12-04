// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-CANVAS-20261201: visual helpers never rewrite workflow conditions or approval semantics.
import type { BPMSDefinition, FlowEdge, FlowNode } from "./generated"

export const edgeKey = (edge: Pick<FlowEdge,"source"|"target">) => `${edge.source}::${edge.target}`
export const layoutPosition = (node:FlowNode,index:number) => node.position ?? {x:80+(index%3)*260,y:70+Math.floor(index/3)*170}
export function connectionError(value:BPMSDefinition,source:string,target:string):string|null {
  const from=value.nodes.find(n=>n.id===source), to=value.nodes.find(n=>n.id===target)
  if(!from||!to)return "请选择有效节点"
  if(source===target)return "不能连接节点自身"
  if(from.type==="end"||to.type==="start")return "结束不能有出线，开始不能有入线"
  if(value.edges.some(e=>e.source===source&&e.target===target))return "连线已存在"
  if(value.edges.length>=200)return "最多支持200条连线"
  if(from.type!=="condition"&&value.edges.some(e=>e.source===source))return "非条件节点只能有一条出线，请先删除原连线"
  const seen=new Set<string>(), pending=[target]
  while(pending.length){const id=pending.pop()!;if(id===source)return "暂不支持循环流程";if(seen.has(id))continue;seen.add(id);pending.push(...value.edges.filter(e=>e.source===id).map(e=>e.target))}
  return null
}
