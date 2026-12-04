// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { expect, it } from "vitest"
import { emptyDefinition, newNode } from "./designer"
import { connectionError, edgeKey, layoutPosition } from "./flowCanvasModel"

it("rejects invalid, duplicate, terminal and cyclic connections", () => {
  const value={...emptyDefinition(),nodes:[newNode("start","s"),newNode("approval","a"),newNode("condition","b"),newNode("end","e")],edges:[{source:"s",target:"a",condition:null,is_default:true},{source:"a",target:"b",condition:null,is_default:true}]}
  for(const pair of [["a","a"],["s","a"],["b","s"],["e","b"],["b","a"],["a","e"],["missing","e"]]) expect(connectionError(value,pair[0],pair[1])).not.toBeNull()
  expect(connectionError(value,"b","e")).toBeNull()
})
it("uses stable fallback positions and edge identities",()=>{
  const node=newNode("approval","a")
  expect(layoutPosition(node,1)).toEqual(layoutPosition(node,1))
  expect(layoutPosition({...node,position:{x:15,y:42}},1)).toEqual({x:15,y:42})
  expect(edgeKey({source:"a",target:"b"})).not.toEqual(edgeKey({source:"b",target:"a"}))
})
