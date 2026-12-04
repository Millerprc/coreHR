// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import type { ReportingRelation } from "./reporting-api"

export interface ReportingNode {
  id: string; name: string; number: string; job: string; department: string; rank: number; x: number; y: number
}
export const CARD_WIDTH = 210
// REPORTING-DEPARTMENT-20261201: reserve a fourth line without overlapping graph edges.
export const CARD_HEIGHT = 116

// REPORTING-SEARCH-PATH-20261201: retain every upstream path across both relationship types.
// Iterative traversal prevents historical mixed-type cycles from hanging the search.
export function reportingAncestors(relations: readonly ReportingRelation[], personId: string): Set<string> {
  const parents = new Map<string, string[]>()
  for (const relation of relations) {
    const entries = parents.get(relation.subordinatePersonId) ?? []
    entries.push(relation.managerPersonId)
    parents.set(relation.subordinatePersonId, entries)
  }
  const included = new Set([personId])
  const queue = [personId]
  for (let cursor = 0; cursor < queue.length; cursor += 1) {
    for (const parent of parents.get(queue[cursor]) ?? []) {
      if (!parent || included.has(parent)) continue
      included.add(parent)
      queue.push(parent)
    }
  }
  return included
}

// REPORTING-GRAPH-A-20261201: Model a graph, not recursive tree copies. Kahn's algorithm
// ranks direct edges only; dotted components and cross-type cycles never drop people.
export function layoutReportingGraph(relations: readonly ReportingRelation[]) {
  const people = new Map<string, ReportingNode>()
  const edgeMap = new Map<string, ReportingRelation>()
  for (const r of relations) {
    for (const side of ["manager", "subordinate"] as const) {
      const id = r[`${side}PersonId`]
      if (!id) continue
      const previous = people.get(id)
      people.set(id, { id, name: r[`${side}Name`] || previous?.name || "—",
        number: r[`${side}EmployeeNumber`] || previous?.number || "—",
        job: r[`${side}JobName`] || previous?.job || "—",
        department: r[`${side}OrganizationName`] || previous?.department || "—", rank: 0, x: 0, y: 0 })
    }
    if (r.managerPersonId && r.subordinatePersonId) {
      edgeMap.set(`${r.managerPersonId}|${r.subordinatePersonId}|${r.relationType}`, r)
    }
  }
  const edges = [...edgeMap.values()]
  const incoming = new Map([...people.keys()].map(id => [id, 0]))
  const children = new Map<string, string[]>()
  for (const r of edges) {
    if (r.relationType !== "direct") continue
    incoming.set(r.subordinatePersonId, incoming.get(r.subordinatePersonId)! + 1)
    const next = children.get(r.managerPersonId) ?? []
    next.push(r.subordinatePersonId); children.set(r.managerPersonId, next)
  }
  const queue = [...people.keys()].filter(id => incoming.get(id) === 0)
  for (let cursor = 0; cursor < queue.length; cursor += 1) {
    const parent = people.get(queue[cursor])!
    for (const id of children.get(parent.id) ?? []) {
      const child = people.get(id)!
      child.rank = Math.max(child.rank, parent.rank + 1)
      incoming.set(id, incoming.get(id)! - 1)
      if (!incoming.get(id)) queue.push(id)
    }
  }
  const rows = new Map<number, ReportingNode[]>()
  for (const person of people.values()) {
    const row = rows.get(person.rank) ?? []; row.push(person); rows.set(person.rank, row)
  }
  let width = 320
  for (const row of rows.values()) width = Math.max(width, row.length * 260 + 80)
  for (const [rank, row] of rows) {
    row.forEach((person, index) => { person.x = (width - row.length * 260) / 2 + index * 260 + 25; person.y = 70 + rank * 170 })
  }
  return { nodes: [...people.values()], edges, width,
    height: Math.max(300, rows.size * 170 + 100), hasCycle: queue.length !== people.size }
}
