// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// PEOPLE-ORG-DIRECTORY-20261201: 左侧混合树按部门懒加载，右侧保留独立任职分页。
import { businessDate } from "../../../shared/businessDate"
import { Alert, Button, Checkbox, Empty, Space, Spin, Tree, Typography } from "antd"
import type { DataNode } from "antd/es/tree"
import { DataTable } from "../../components/DataTable"
import { useEffect, useRef, useState } from "react"
import { apiRequest } from "../../client"
import { organizationApi } from "../organization/api"
import type { OrganizationTreeNode } from "../organization/types"
import { PersonAvatar } from "./PersonAvatar"
export interface OrganizationRosterRow {
  id: string; person_id: string; employee_number: string | null; display_name: string | null
  organization_id: string; organization_name: string; job_id: string | null; job_name: string | null
  relation_type: "primary" | "concurrent"; effective_from: string; effective_to: string | null
  is_leader?: boolean; is_hrbp?: boolean
}
interface Result { as_of: string; items: OrganizationRosterRow[]; total: number }
interface Props { token: string; asOf?: string; search: string; onOpenPerson: (row: OrganizationRosterRow, date: string) => void }
interface DirectoryPage { result?: Result; loading?: boolean; error?: string; offset: number }
const nameOf = (row: OrganizationRosterRow) => `${row.display_name ?? "未命名人员"}${row.relation_type === "concurrent" ? "（兼）" : ""}`
function DirectoryIcon({ person = false }: { person?: boolean }) {
  return <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">{person ? <><circle cx="12" cy="7" r="4" /><path d="M4 22v-3a8 8 0 0116 0v3" /></> : <path d="M3 5h7l2 3h9v12H3z" />}</svg>
}
function highlight(text: string, query: string) {
  const index = text.toLocaleLowerCase().indexOf(query.toLocaleLowerCase())
  return query && index >= 0 ? <>{text.slice(0, index)}<mark>{text.slice(index, index + query.length)}</mark>{text.slice(index + query.length)}</> : text
}
export function PeopleOrganizationView(props: Props) {
  return <OrganizationViewContent key={`${props.token}:${props.asOf ?? "current"}:${props.search}`} {...props} />
}
function OrganizationViewContent({ token, asOf, search, onOpenPerson }: Props) {
  const queryText = search.trim()
  const [nodes, setNodes] = useState<readonly OrganizationTreeNode[]>([])
  const nodeRef = useRef<readonly OrganizationTreeNode[]>([])
  const [expanded, setExpanded] = useState<string[]>([])
  const [selected, setSelected] = useState<string>()
  const [directory, setDirectory] = useState<Record<string, DirectoryPage>>({})
  const cache = useRef<Record<string, DirectoryPage>>({})
  const active = useRef(true)
  const [treeLoading, setTreeLoading] = useState(true)
  const [treeError, setTreeError] = useState<string>()
  const [treeRetry, setTreeRetry] = useState(0)
  const [includeDescendants, setIncludeDescendants] = useState(false)
  const [page, setPage] = useState(1)
  const [rightResult, setRightResult] = useState<Result>()
  const [rightLoading, setRightLoading] = useState(false)
  const [rightError, setRightError] = useState<string>()
  const [rightRetry, setRightRetry] = useState(0)
  const future = Boolean(asOf && asOf > businessDate())
  useEffect(() => { active.current = true; return () => { active.current = false } }, [])
  function roster(id: string, descendants: boolean, offset: number) {
    const query = new URLSearchParams({ organization_id: id, include_descendants: String(descendants), limit: "20", offset: String(offset) })
    if (asOf) query.set("as_of", asOf)
    if (queryText) query.set("search", queryText)
    return apiRequest<Result>(`/api/v1/workforce/people/organization-roster?${query}`, token)
  }
  async function loadDirectory(id: string, more = false) {
    const previous = cache.current[id]
    if (previous?.loading || (!more && previous?.result && !previous.error)) return
    const offset = more || previous?.error ? previous?.offset ?? 0 : 0
    cache.current[id] = { ...previous, loading: true, error: undefined, offset }
    setDirectory({ ...cache.current })
    try {
      const value = await roster(id, Boolean(queryText), offset)
      if (!active.current) return
      const items = [...(offset ? previous?.result?.items ?? [] : []), ...value.items]
      cache.current[id] = { result: { ...value, items: [...new Map(items.map((row) => [`${row.organization_id}:${row.id}`, row])).values()] }, offset: offset + value.items.length }
      if (queryText) {
        const hit = new Set(value.items.map((row) => row.organization_id))
        const ancestors = new Set<string>()
        const visit = (list: readonly OrganizationTreeNode[], path: string[]) => list.forEach((node) => { const next = [...path, `org:${node.id}`]; if (hit.has(node.id)) next.forEach((key) => ancestors.add(key)); visit(node.children, next) })
        visit(nodeRef.current, [])
        setExpanded((keys) => [...new Set([...keys, ...ancestors])])
      }
    } catch (caught) { if (active.current) cache.current[id] = { ...previous, offset, error: caught instanceof Error ? caught.message : "任职人员加载失败" } }
    finally { if (active.current) setDirectory({ ...cache.current }) }
  }
  useEffect(() => {
    if (future) { setTreeLoading(false); return }
    let current = true
    setTreeLoading(true); setTreeError(undefined)
    void organizationApi.tree(token, asOf).then((tree) => {
      if (!current) return
      nodeRef.current = tree; setNodes(tree); setSelected(tree[0]?.id)
      setExpanded(tree.map((node) => `org:${node.id}`))
      tree.forEach((root) => { void loadDirectory(root.id) })
    }).catch((caught: unknown) => { if (current) setTreeError(caught instanceof Error ? caught.message : "组织架构加载失败") })
      .finally(() => { if (current) setTreeLoading(false) })
    return () => { current = false }
  }, [token, asOf, future, treeRetry])
  useEffect(() => {
    if (!selected || future) return
    let current = true
    setRightLoading(true); setRightResult(undefined); setRightError(undefined)
    void roster(selected, includeDescendants, (page - 1) * 20).then((value) => { if (current) setRightResult(value) })
      .catch((caught: unknown) => { if (current) setRightError(caught instanceof Error ? caught.message : "任职人员加载失败") })
      .finally(() => { if (current) setRightLoading(false) })
    return () => { current = false }
  }, [selected, includeDescendants, page, rightRetry, token, asOf, search, future])
  const people = new Map<string, { row: OrganizationRosterRow; date: string }>()
  Object.values(directory).forEach((entry) => entry.result?.items.forEach((row) => people.set(`person:${row.organization_id}:${row.id}`, { row, date: entry.result!.as_of })))
  function buildTree(list: readonly OrganizationTreeNode[], rootId?: string): DataNode[] {
    return list.map((node) => {
      const root = rootId ?? node.id
      const entry = directory[queryText ? root : node.id]
      const rows = [...people.entries()].filter(([, value]) => value.row.organization_id === node.id)
      // PEOPLE-ORG-DIRECTORY-20261201: 每层先直属人员及其加载入口，再下级组织；搜索也沿用。
      // PEOPLE-ORG-COMPACT-B-20261201: 用户确认 B 单行方案；头像与姓名、职位、工号同排，兼岗后缀不截断。
      const children: DataNode[] = rows.map(([key, { row, date }]) => ({
        key, isLeaf: true, icon: null, className: "people-directory-person-node",
        title: <Button type="text" size="small" className="people-directory-person"
          aria-label={`${nameOf(row)}，${row.job_name || "未配置职位"}，${row.employee_number || "待分配"}`}
          onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); event.stopPropagation(); onOpenPerson(row, date) } }}
          onClick={(event) => { event.stopPropagation(); onOpenPerson(row, date) }}>
          <span className="people-directory-avatar"><PersonAvatar token={token} personId={row.person_id} name={row.display_name} size={24} historical={Boolean(asOf)} /></span>
          <span className="people-directory-name" title={nameOf(row)}><span>{highlight(row.display_name ?? "未命名人员", queryText)}</span>{row.relation_type === "concurrent" && <span className="people-directory-concurrent">（兼）</span>}</span>
          <span className="people-directory-job" title={row.job_name || "未配置职位"}>{row.job_name || "未配置职位"}</span>
          <span className="people-directory-number" title={row.employee_number || "待分配"}>{highlight(row.employee_number || "待分配", queryText)}</span>
        </Button>,
      }))
      if (!queryText || node.id === root) {
        let status
        if (entry?.loading) status = <Spin size="small" aria-label={`加载${node.name}人员`} />
        else if (entry?.error) status = <Space wrap><Typography.Text type="danger">{entry.error}</Typography.Text><Button size="small" onClick={(event) => { event.stopPropagation(); void loadDirectory(node.id) }}>重试{node.name}</Button></Space>
        else if (entry?.result) status = <Space wrap><Typography.Text type="secondary">{entry.offset} / {entry.result.total} 条任职{entry.result.total === 0 ? " · 暂无符合条件的人员" : ""}</Typography.Text>{entry.offset < entry.result.total && <Button size="small" onClick={(event) => { event.stopPropagation(); void loadDirectory(node.id, true) }}>加载更多{queryText ? "搜索结果" : "人员"}</Button>}</Space>
        else status = <Button size="small" onClick={(event) => { event.stopPropagation(); void loadDirectory(node.id) }}>加载部门人员</Button>
        children.push({ key: `status:${node.id}`, selectable: false, isLeaf: true, title: status })
      }
      children.push(...buildTree(node.children, root))
      return { key: `org:${node.id}`, title: node.name, icon: <DirectoryIcon />, children, isLeaf: false }
    })
  }
  function selectDepartment(id: string) { setSelected(id); setPage(1); setExpanded((keys) => [...new Set([...keys, `org:${id}`])]); if (!queryText) void loadDirectory(id) }
  if (future) return <Alert type="info" title="组织架构仅支持当前和历史日期，请调整时点日期后查询" />
  return <Space orientation="vertical" style={{ width: "100%" }}>
    {treeError && <Alert type="error" title={treeError} action={<Button onClick={() => setTreeRetry((value) => value + 1)}>重试组织架构</Button>} />}
    {treeLoading ? <Spin aria-label="加载组织架构" /> : !nodes.length ? <Empty description="该时点没有有效组织" /> : <div className="people-organization-layout">
      <aside aria-label="人员组织树"><Tree aria-label="人员组织树" showIcon blockNode expandedKeys={expanded} selectedKeys={selected ? [`org:${selected}`] : []} treeData={buildTree(nodes)} onExpand={(keys, info) => { setExpanded(keys.map(String)); if (info.expanded && String(info.node.key).startsWith("org:") && !queryText) void loadDirectory(String(info.node.key).slice(4)) }} onSelect={(keys) => { const key = String(keys[0] ?? ""); if (key.startsWith("org:")) selectDepartment(key.slice(4)); else { const person = people.get(key); if (person) onOpenPerson(person.row, person.date) } }} /></aside>
      <section aria-label="组织任职人员" style={{ minWidth: 0 }}>
        <Space wrap style={{ marginBottom: 12 }}><Checkbox checked={includeDescendants} onChange={(event) => { setIncludeDescendants(event.target.checked); setPage(1) }}>包含下级部门</Checkbox><Typography.Text type="secondary">{rightResult?.as_of ?? asOf ?? "当前"} · 主职与兼岗；同人多项任职分别展示</Typography.Text></Space>
        {rightError && <Alert type="error" title={rightError} action={<Button onClick={() => setRightRetry((value) => value + 1)}>重试人员列表</Button>} />}
        <DataTable<OrganizationRosterRow> rowKey="id" loading={rightLoading} dataSource={rightResult?.items ?? []} scroll={{ x: 1100 }} emptyText="该部门没有符合条件的任职人员" pagination={{ current: page, pageSize: 20, total: rightResult?.total ?? 0, showSizeChanger: false, showTotalLabel: "条任职", onChange: setPage }} onRow={(row) => ({ onClick: () => rightResult && onOpenPerson(row, rightResult.as_of) })} columns={[
          { title: "姓名", render: (_, row) => <Space><PersonAvatar token={token} personId={row.person_id} name={row.display_name} historical={Boolean(asOf)} />{nameOf(row)}</Space> }, { title: "工号", dataIndex: "employee_number" }, { title: "任职组织", dataIndex: "organization_name" }, { title: "职位", dataIndex: "job_name" },
          { title: "是否负责人", render: (_, row) => row.is_leader ? <Checkbox aria-label={`${nameOf(row)}是负责人`} checked disabled /> : "—" },
          { title: "是否HRBP", render: (_, row) => row.is_hrbp ? <Checkbox aria-label={`${nameOf(row)}是HRBP`} checked disabled /> : "—" },
          { title: "任职类型", render: (_, row) => row.relation_type === "concurrent" ? "兼岗" : "主职" }, { title: "生效日期", dataIndex: "effective_from" }, { title: "结束日期", render: (_, row) => row.effective_to ?? "长期" },
          { title: "操作", render: (_, row) => <Button type="link" size="small" onClick={(event) => { event.stopPropagation(); if (rightResult) onOpenPerson(row, rightResult.as_of) }}>查看档案</Button> },
        ]} />
      </section>
    </div>}
  </Space>
}
