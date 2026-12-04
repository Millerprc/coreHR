// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Alert, Button, Modal, Select, Space, Tag } from "antd"
import { useEffect, useId, useMemo, useRef, useState } from "react"
import { PersonAvatar } from "../workforce/PersonAvatar"
import type { ReportingRelation } from "./reporting-api"
import { CARD_HEIGHT, CARD_WIDTH, layoutReportingGraph, reportingAncestors } from "./reportingGraphLayout"
import "./ReportingGraph.css"

// REPORTING-GRAPH-A-20261201: A is a read-only graph. View controls never modify relationships.
export function ReportingGraph({ token, relations }: { token: string; relations: readonly ReportingRelation[] }) {
  const graph = useMemo(() => layoutReportingGraph(relations), [relations])
  const [all, setAll] = useState(false)
  const [scale, setScale] = useState(1)
  const [selected, setSelected] = useState<string>()
  const [searchPerson, setSearchPerson] = useState<string>()
  const [details, setDetails] = useState<string>()
  const viewport = useRef<HTMLDivElement>(null)
  const cards = useRef(new Map<string, HTMLButtonElement>())
  const marker = useId().replace(/:/g, "")
  // REPORTING-GRAPH-A-20261201: Hidden lower ranks must not widen the visible canvas.
  // REPORTING-SEARCH-PATH-20261201: search filters upstream paths, card clicks only highlight.
  const ancestors = useMemo(() => searchPerson ? reportingAncestors(graph.edges, searchPerson) : null, [graph.edges, searchPerson])
  const scopeNodes = ancestors ? graph.nodes.filter(n => ancestors.has(n.id)) : graph.nodes
  const scopeEdges = ancestors ? graph.edges.filter(e => ancestors.has(e.managerPersonId) && ancestors.has(e.subordinatePersonId)) : graph.edges
  const visibleNodes = scopeNodes.filter(n => searchPerson || all || n.rank <= 2)
  const rankCounts = new Map<number, number>()
  for (const n of visibleNodes) rankCounts.set(n.rank, (rankCounts.get(n.rank) ?? 0) + 1)
  const width = [...rankCounts.values()].reduce((max, count) => Math.max(max, count * 260 + 80), 320)
  const rankOffsets = new Map<number, number>()
  const nodes = visibleNodes.map(n => {
    const offset = rankOffsets.get(n.rank) ?? 0
    rankOffsets.set(n.rank, offset + 1)
    return { ...n, x: (width - rankCounts.get(n.rank)! * 260) / 2 + offset * 260 + 25 }
  })
  const visible = new Map(nodes.map(n => [n.id, n]))
  const edges = scopeEdges.filter(e => visible.has(e.managerPersonId) && visible.has(e.subordinatePersonId))
  const height = nodes.reduce((max, n) => Math.max(max, n.y + CARD_HEIGHT + 70), 300)
  const person = graph.nodes.find(n => n.id === details)
  useEffect(() => { if (selected) cards.current.get(selected)?.scrollIntoView?.({ block: "center", inline: "center", behavior: "smooth" }) }, [selected, searchPerson, all, scale])

  function fit() {
    if (!viewport.current) return
    setScale(Math.min(1, Math.max(0.1, Math.min((viewport.current.clientWidth - 24) / width, (viewport.current.clientHeight - 24) / height))))
    viewport.current.scrollTo?.({ top: 0, left: 0 })
  }
  return <section className="reporting-graph" aria-label="汇报关系卡片图">
    <div className="reporting-graph-toolbar">
      <Space wrap>
        <Select aria-label="查找图中人员" placeholder="搜索姓名或工号" showSearch allowClear
          optionFilterProp="label" value={searchPerson} style={{ width: 230 }}
          options={graph.nodes.map(n => ({ value: n.id, label: `${n.name} · ${n.number}` }))}
          onChange={(id: string | undefined) => { setSearchPerson(id); setSelected(id); setDetails(undefined) }} />
        <Button disabled={Boolean(searchPerson)} type={!all ? "primary" : "default"} onClick={() => { setAll(false); setSelected(undefined) }}>展开2层</Button>
        <Button disabled={Boolean(searchPerson)} type={all ? "primary" : "default"} onClick={() => setAll(true)}>展开全部</Button>
        {searchPerson && <Button onClick={() => { setSearchPerson(undefined); setSelected(undefined); setDetails(undefined) }}>清除搜索</Button>}
      </Space>
      <Space wrap>
        <Button aria-label="缩小关系图" disabled={scale <= 0.1} onClick={() => setScale(s => Math.max(0.1, s - 0.1))}>−</Button>
        <span aria-live="polite">{Math.round(scale * 100)}%</span>
        <Button aria-label="放大关系图" disabled={scale >= 2} onClick={() => setScale(s => Math.min(2, s + 0.1))}>＋</Button>
        <Button onClick={fit}>适应画布</Button>
      </Space>
    </div>
    <div className="reporting-graph-legend"><span className="direct-key">直属</span><span className="dotted-key">虚线</span><span>共 {scopeNodes.length} 人 · {scopeEdges.length} 条关系</span>{searchPerson ? <span>仅展示所选人员及全部上游汇报路径</span> : nodes.length < graph.nodes.length && <span>已隐藏 {graph.nodes.length - nodes.length} 人，展开全部可查看</span>}</div>
    {graph.hasCycle && <Alert type="warning" showIcon title="当前资料存在异常直属循环，请在关系管理中核对。" />}
    <div className="reporting-graph-viewport" ref={viewport} tabIndex={0} aria-label="可滚动关系图画布">
      <div style={{ width: width * scale, height: height * scale, position: "relative" }}>
        <div className="reporting-graph-stage" style={{ width, height, transform: `scale(${scale})` }}>
          <svg width={width} height={height} aria-label="汇报关系连线" className="reporting-graph-lines">
            <defs>{["direct", "dotted"].map(type => <marker key={type} id={`${marker}-${type}`} markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 Z" fill={type === "direct" ? "#8a9db8" : "#9270c4"} /></marker>)}</defs>
            {edges.map(e => {
              const a = visible.get(e.managerPersonId)!, b = visible.get(e.subordinatePersonId)!
              const downward = b.y > a.y
              // Dual direct/dotted relationships use separate ports, never overlapping paths.
              const port = e.relationType === "dotted" ? 12 : -12
              const x1 = a.x + CARD_WIDTH / 2 + port, x2 = b.x + CARD_WIDTH / 2 + port
              const y1 = downward ? a.y + CARD_HEIGHT : a.y, y2 = b.y
              const lane = downward ? (y1 + y2) / 2 : Math.min(y1, y2) - 35
              const d = `M${x1},${y1} C${x1},${lane} ${x2},${lane} ${x2},${y2}`
              return <path key={`${a.id}|${b.id}|${e.relationType}`} d={d} fill="none" stroke={e.relationType === "direct" ? "#8a9db8" : "#9270c4"} strokeWidth="1.5" strokeDasharray={e.relationType === "dotted" ? "6 5" : undefined} markerEnd={`url(#${marker}-${e.relationType})`}><title>{a.name} → {b.name}（{e.relationType === "direct" ? "直属" : "虚线"}）</title></path>
            })}
          </svg>
          {nodes.map(n => <button key={n.id} ref={el => { if (el) cards.current.set(n.id, el); else cards.current.delete(n.id) }}
            className={`reporting-person-card${selected === n.id ? " is-selected" : ""}`}
            style={{ left: n.x, top: n.y, height: CARD_HEIGHT }} aria-label={`${n.name}，${n.job}，部门${n.department}，工号${n.number}，查看汇报摘要`}
            onClick={() => { setSelected(n.id); setDetails(n.id) }}>
            <PersonAvatar token={token} personId={n.id} name={n.name} size={36} />
            {/* REPORTING-DEPARTMENT-20261201: effective primary department, not the manager's department. */}
            <span className="reporting-card-copy"><strong title={n.name}>{n.name}</strong><span title={n.job}>{n.job}</span><span title={`部门：${n.department}`}>部门：{n.department}</span><span className="reporting-card-number">工号 {n.number}</span></span>
          </button>)}
        </div>
      </div>
    </div>
    <Modal title={`${person?.name ?? "人员"} · 汇报关系摘要`} open={Boolean(person)} footer={<Button onClick={() => setDetails(undefined)}>关闭</Button>} onCancel={() => setDetails(undefined)}>
      <p>职位：{person?.job}　工号：{person?.number}</p>
      <p>部门：{person?.department}</p>
      <p>以下为今天有效的汇报关系，不修改员工档案。</p>
      <ul>{graph.edges.filter(e => e.managerPersonId === details || e.subordinatePersonId === details).map(e => <li key={`${e.managerPersonId}|${e.subordinatePersonId}|${e.relationType}`}>
        <Tag color={e.relationType === "direct" ? "blue" : "purple"}>{e.relationType === "direct" ? "直属" : "虚线"}</Tag>
        {e.subordinatePersonId === details ? `上级：${e.managerName || "—"}` : `下级：${e.subordinateName || "—"}`}
      </li>)}</ul>
    </Modal>
  </section>
}
