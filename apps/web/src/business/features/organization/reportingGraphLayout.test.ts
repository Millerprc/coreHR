// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { describe, expect, it } from "vitest"
import { layoutReportingGraph, reportingAncestors } from "./reportingGraphLayout"
import type { ReportingRelation } from "./reporting-api"
const edge = (a: string, b: string, type: "direct" | "dotted" = "direct"): ReportingRelation => ({
  status: "active",
  id: `${a}-${b}-${type}`, managerPersonId: a, subordinatePersonId: b,
  managerName: a, subordinateName: b, relationType: type, effectiveFrom: "2026-01-01", effectiveTo: null,
})
describe("REPORTING-GRAPH-A-20261201 layout", () => {
  it("REPORTING-SEARCH-PATH-20261201 retains all upstream paths, not siblings or descendants", () => {
    const relations = [edge("马云", "蔡崇信"), edge("蔡崇信", "蒋方"), edge("蒋方", "石旻", "dotted"),
      edge("蔡崇信", "蒋凡"), edge("蒋凡", "吴泽明"), edge("吴泽明", "石旻"),
      edge("蔡崇信", "无关分支"), edge("石旻", "下属"), edge("另一根", "其他人")]
    expect([...reportingAncestors(relations, "石旻")].sort()).toEqual(["马云", "蔡崇信", "蒋方", "蒋凡", "吴泽明", "石旻"].sort())
  })
  it("REPORTING-SEARCH-PATH-20261201 terminates upstream traversal on mixed cycles", () => {
    expect(reportingAncestors([edge("a", "b"), edge("b", "a", "dotted")], "b")).toEqual(new Set(["a", "b"]))
    const chain = Array.from({ length: 10000 }, (_, i) => edge(String(i), String(i + 1)))
    expect(reportingAncestors(chain, "10000").size).toBe(10001)
  })
  it("keeps shared subordinates unique and preserves both managers", () => {
    const g = layoutReportingGraph([edge("a", "c"), edge("b", "c")])
    expect(g.nodes).toHaveLength(3); expect(g.edges).toHaveLength(2)
    expect(g.nodes.find(n => n.id === "c")?.rank).toBe(1)
  })
  it("keeps dotted-only components and mixed-type cycles without changing direct rank", () => {
    const g = layoutReportingGraph([edge("a", "b"), edge("b", "a", "dotted"), edge("c", "d", "dotted")])
    expect(g.nodes).toHaveLength(4); expect(g.edges).toHaveLength(3)
    expect(g.nodes.find(n => n.id === "a")?.rank).toBe(0)
    expect(g.nodes.find(n => n.id === "b")?.rank).toBe(1)
  })
  it("terminates on legacy direct cycles and keeps all people", () => {
    const g = layoutReportingGraph([edge("a", "b"), edge("b", "a")])
    expect(g.nodes).toHaveLength(2); expect(g.hasCycle).toBe(true)
  })
  it("handles a deep chain without recursive node duplication", () => {
    const g = layoutReportingGraph(Array.from({ length: 10000 }, (_, i) => edge(String(i), String(i + 1))))
    expect(g.nodes).toHaveLength(10001); expect(g.nodes.at(-1)?.rank).toBe(10000)
  })
})
