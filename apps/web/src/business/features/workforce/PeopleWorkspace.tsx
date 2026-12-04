// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 操作组支持换行与8px间距，统一主次及行操作按钮。

import { businessDate, businessTimestamp } from "../../../shared/businessDate"
import {
  Alert,
  Button,
  DatePicker,
  Descriptions,
  Drawer,
  Empty,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
} from "antd"
import dayjs from "dayjs"
import type { Dayjs } from "dayjs"
import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { apiRequest } from "../../client"
import type { HistoricalRosterRow } from "./HistoricalRosterWorkspace"

import { workforceApi } from "./api"
import { EmployeeImport } from "./EmployeeImport"
import { AssignmentLocations } from "./AssignmentLocations"
import { PeopleOrganizationView, type OrganizationRosterRow } from "./PeopleOrganizationView"
import { PersonnelSubrecordsPanel } from "./PersonnelSubrecordsPanel"
import { PersonAvatar, PersonAvatarUpload } from "./PersonAvatar"
import { PersonAttachmentPanel } from "./PersonAttachmentPanel"
import { PersonLabelPanel } from "../people/PersonLabelPanel"
import { DataTable } from "../../components/DataTable"
import { EmptyState } from "../../components/EmptyState"
import { FilterBar } from "../../components/FilterBar"
import { FilterField } from "../../components/FilterField"
import { WorkspaceShell } from "../../components/WorkspaceShell"
import {
  PERSON_CORRECTABLE_FIELDS,
  personFieldLabel,
  type LegalEntity,
  type OrganizationOption,
  type Person,
  type PersonArchive,
} from "./types"


// Requirement: D-095 — 「编辑」与「修正」是两个语义不同的操作，拆成两个入口：
// 编辑直接覆盖主档（立即生效），修正登记带生效日期的修正记录（不覆盖主档）。
// 按 AntD 页面交互规范 §4.3，两层业务容器禁止嵌套，因此编辑态与修正态都由
// 员工档案 Drawer 自身切换承载，不在 Drawer 之上再开 Modal。
// ORG-LEGAL-20261201: 法人主档维护移至组织管理基础资料，保留人员关联操作。
type Action = "person" | "employment" | "legalEntityRelation" | "assignment" | "agreement" | null
type DrawerMode = "view" | "edit" | "correction"


interface PeopleWorkspaceProps {
  readonly canEditPersonalContacts?: boolean
  readonly canRevealPersonal?: boolean
  readonly token: string
  readonly canAdmin: boolean
  readonly canViewArchive?: boolean
  readonly canViewHistory?: boolean
  readonly initialHistoryMode?: boolean
  readonly canViewOrganizations?: boolean
}


interface PeopleFilterDraft {
  readonly search: string
  readonly status?: string
  readonly asOf?: string
  readonly organizationId?: string
}


const PEOPLE_PAGE_SIZE = 20


// Requirement: D-095 — 修正入口只允许选择可修正的基础信息字段，
// 取值与后端 PERSON_CORRECTABLE_FIELD_CODES 一致。
const CORRECTABLE_FIELD_OPTIONS = PERSON_CORRECTABLE_FIELDS.map((code) => ({
  value: code,
  label: personFieldLabel(code),
}))


// 表单取值归一：空串与 undefined 都按「未填写」处理，便于比较「是否真的改过」。
function normalizeFieldValue(value: unknown): unknown {
  return value === undefined || value === "" ? null : value
}


// Requirement: D-093 — 在职状态沿用后端 persons.status 的启停取值，
// 展示层按画板翻译为「在职 / 停用」，前端不新增后端字段。
const EMPLOYMENT_STATUS_OPTIONS = [
  { value: "active", label: "在职" },
  { value: "inactive", label: "停用" },
]


interface RosterResult { items: HistoricalRosterRow[]; total: number; as_of: string; field_history_note: string }
type ListPerson = Pick<Person, "id" | "display_name" | "employee_number" | "status" | "primary_organization_name" | "primary_job_name" | "hire_date">

export function PeopleWorkspace(props: PeopleWorkspaceProps) {
  return <PeopleWorkspaceContent key={`${props.token}:${props.canViewArchive}:${props.initialHistoryMode}`} {...props} />
}

function PeopleWorkspaceContent({ token, canAdmin: admin, canEditPersonalContacts = false, canRevealPersonal = false, canViewArchive = true, canViewHistory = true, initialHistoryMode = false, canViewOrganizations = false }: PeopleWorkspaceProps) {
  const canAdminBase = admin && canViewArchive
  const initialFilters = { search: "", asOf: !canViewArchive || initialHistoryMode ? businessDate() : undefined }
  const [historical, setHistorical] = useState<RosterResult | null>(null)
  const [viewMode, setViewMode] = useState("list")
  const [organizationRefresh, setOrganizationRefresh] = useState(0)
  const organizationMode = viewMode === "organization" && canViewOrganizations && canViewHistory
  const [organizationPerson, setOrganizationPerson] = useState<{ row: OrganizationRosterRow; date: string } | null>(null)
  const [snapshot, setSnapshot] = useState<{ date: string; row?: HistoricalRosterRow; note?: string; loading?: boolean; error?: string } | null>(null)
  const listSequence = useRef(0)
  const detailSequence = useRef(0)
  const [people, setPeople] = useState<readonly Person[]>([])
  const [legalEntities, setLegalEntities] = useState<readonly LegalEntity[]>([])
  const [organizations, setOrganizations] = useState<readonly OrganizationOption[]>([])
  const [jobs, setJobs] = useState<readonly { id: string; code: string; name: string }[]>([])
  const [archive, setArchive] = useState<PersonArchive | null>(null)
  // Requirement: D-091 — 筛选为草稿式：改值不立即查询，点「查询」才生效。
  const [filterDraft, setFilterDraft] = useState<PeopleFilterDraft>(initialFilters)
  const [filters, setFilters] = useState<PeopleFilterDraft>(initialFilters)
  const canAdmin = canAdminBase && !filters.asOf && !organizationMode
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [action, setAction] = useState<Action>(null)
  const [drawerMode, setDrawerMode] = useState<DrawerMode>("view")
  const [form] = Form.useForm()
  const [editForm] = Form.useForm()
  const [correctionForm] = Form.useForm()
  // Requirement: D-091 — 修正态需要按所选字段展示「登记值 / 当前生效值」对照，
  // 因此监听待修正字段的当前取值。
  const correctionField = Form.useWatch("field_code", correctionForm) as string | undefined

  // PEOPLE-TIMEPOINT-20261201: 列表与时点详情各自隔离迟到响应；历史只读权限不请求敏感档案。
  const load = useCallback(async (query: string, asOf?: string, nextPage = 1, status?: string, organizationId?: string) => {
    const sequence = ++listSequence.current
    setPeople([])
    setHistorical(null)
    setLoading(true)
    setError(null)
    try {
      if (asOf && canViewHistory) {
        const params = new URLSearchParams({ as_of: asOf, limit: "20", offset: String((nextPage - 1) * 20) })
        if (query.trim()) params.set("search", query.trim())
        if (status) params.set("employment_status", status)
        if (organizationId) params.set("organization_id", organizationId)
        const result = await apiRequest<RosterResult>(`/api/v1/workforce/people/roster-history?${params}`, token)
        if (sequence === listSequence.current) setHistorical(result)
        return
      }
      if (!canViewArchive) { setError("请选择时点日期查询"); return }
      const [personPage, legalPage, jobPage, organizationItems] = await Promise.all([
        workforceApi.persons(token, query),
        canAdminBase ? workforceApi.legalEntities(token) : Promise.resolve({ items: [] }),
        canAdminBase ? workforceApi.jobs(token) : Promise.resolve({ items: [] }),
        canAdminBase && canViewOrganizations ? workforceApi.organizations(token) : Promise.resolve([]),
      ])
      if (sequence !== listSequence.current) return
      setPeople(personPage.items)
      setLegalEntities(legalPage.items)
      setJobs(jobPage.items)
      setOrganizations(organizationItems)
    } catch (caught) {
      if (sequence === listSequence.current) setError(caught instanceof Error ? caught.message : "人员中心加载失败")
    } finally {
      if (sequence === listSequence.current) setLoading(false)
    }
  }, [token, canViewArchive, canViewHistory, canAdminBase, canViewOrganizations])

  useEffect(() => { void load("", initialFilters.asOf); return () => { listSequence.current++; detailSequence.current++ } }, [load])

  // PEOPLE-TIMEPOINT-20261201: 保留历史主组织筛选，仅组织查看权限可加载组织树。
  const isHistoryDraft = Boolean(filterDraft.asOf)
  useEffect(() => {
    if (!canViewOrganizations || !isHistoryDraft) return
    let active = true
    void workforceApi.organizations(token).then((items) => { if (active) setOrganizations(items) })
      .catch((caught) => { if (active) setError(caught instanceof Error ? caught.message : "组织筛选加载失败") })
    return () => { active = false }
  }, [token, canViewOrganizations, isHistoryDraft])

  // 在职状态在后端人员列表里没有对应过滤参数，按已加载结果在前端筛选。
  const visiblePeople = useMemo(
    () => (filters.status ? people.filter((person) => person.status === filters.status) : people),
    [filters.status, people],
  )

  const pagedPeople = useMemo(
    () => visiblePeople.slice((page - 1) * PEOPLE_PAGE_SIZE, page * PEOPLE_PAGE_SIZE),
    [page, visiblePeople],
  )

  async function openArchive(personId: string): Promise<void> {
    setOrganizationPerson(null)
    if (!canViewArchive) { await openSnapshot(personId); return }
    const sequence = ++detailSequence.current
    setSnapshot(null)
    setArchive(null)
    setError(null)
    try {
      const result = await workforceApi.personArchive(token, personId)
      if (sequence === detailSequence.current) setArchive(result)
    } catch (caught) {
      if (sequence === detailSequence.current) setError(caught instanceof Error ? caught.message : "人员档案加载失败")
    }
  }

  async function openSnapshot(personId: string) {
    if (!canViewHistory) return
    if (!filters.asOf) { setError("请先选择时点日期并点击查询"); return }
    const sequence = ++detailSequence.current
    const date = filters.asOf
    setSnapshot({ date, loading: true })
    const params = new URLSearchParams({ as_of: date, person_id: personId, limit: "1", offset: "0" })
    try {
      const result = await apiRequest<RosterResult>(`/api/v1/workforce/people/roster-history?${params}`, token)
      if (sequence === detailSequence.current) setSnapshot({ date: result.as_of, row: result.items[0], note: result.field_history_note })
    } catch (caught) {
      if (sequence === detailSequence.current) setSnapshot({ date, error: caught instanceof Error ? caught.message : "时点信息加载失败" })
    }
  }

  // Requirement: D-091 — 「查询」提交草稿筛选并回到第一页。
  function applyFilters(): void {
    setPage(1)
    setFilters(filterDraft)
    detailSequence.current++; setArchive(null); setSnapshot(null); setOrganizationPerson(null); setDrawerMode("view")
    if (organizationMode) { setError(null); setOrganizationRefresh((value) => value + 1) }
    else void load(filterDraft.search, filterDraft.asOf, 1, filterDraft.status, canViewOrganizations ? filterDraft.organizationId : undefined)
  }

  // Requirement: D-091 — 「重置」清空全部筛选条件。
  function resetFilters(): void {
    const next = { search: "", asOf: !canViewArchive ? businessDate() : undefined }
    setFilterDraft(next)
    setFilters(next)
    setPage(1)
    detailSequence.current++; setArchive(null); setSnapshot(null); setOrganizationPerson(null); setDrawerMode("view")
    if (organizationMode) { setError(null); setOrganizationRefresh((value) => value + 1) }
    else void load("", next.asOf)
  }

  function openAction(nextAction: Exclude<Action, null>): void {
    setAction(nextAction)
    form.resetFields()
  }

  // Requirement: D-095 — 编辑态与修正态都在员工档案 Drawer 内切换，
  // 表单生命周期：每次进入都是当前档案值的草稿。
  useEffect(() => {
    if (drawerMode !== "edit" || !archive) return
    editForm.resetFields()
    editForm.setFieldsValue({
      legal_name: archive.person.legal_name,
      display_name: archive.person.display_name,
      former_name: archive.person.former_name,
      gender_code: archive.person.gender_code,
      birth_date: archive.person.birth_date,
      ethnicity_code: archive.person.ethnicity_code,
      country_code: archive.person.country_code,
      nationality_code: archive.person.nationality_code,
      marital_status_code: archive.person.marital_status_code,
      political_status_code: archive.person.political_status_code,
    })
  }, [drawerMode, archive, editForm])

  useEffect(() => {
    if (drawerMode !== "correction" || !archive) return
    correctionForm.resetFields()
    correctionForm.setFieldsValue({ effective_from: dayjs(businessDate()) })
  }, [drawerMode, archive, correctionForm])

  function closeDrawerMode(): void {
    setDrawerMode("view")
    editForm.resetFields()
    correctionForm.resetFields()
  }

  async function save(values: Record<string, unknown>): Promise<void> {
    setSaving(true)
    setError(null)
    try {
      if (action === "person") {
        const personValues = { ...values }
        if (!personValues.display_name) delete personValues.display_name
        const created = await workforceApi.createPerson(token, {
          ...personValues,
          reserve_employee_number: true,
          change_reason: values.change_reason,
        })
        await load(filters.search)
        await openArchive(created.id)
      } else if (action === "employment" && archive) {
        await workforceApi.createEmployment(token, { ...values, person_id: archive.person.id })
        await openArchive(archive.person.id)
        // PEOPLE-LIST-20261201: 雇佣或任职更新后同步列表的汇总字段。
        await load(filters.search)
      } else if (action === "legalEntityRelation" && archive) {
        const { employment_id, ...command } = values
        await workforceApi.createLegalEntityRelationVersion(token, String(employment_id), command)
        await openArchive(archive.person.id)
      } else if (action === "assignment" && archive) {
        await workforceApi.createAssignment(token, values)
        await openArchive(archive.person.id)
        await load(filters.search)
      } else if (action === "agreement" && archive) {
        await workforceApi.createAgreement(token, { ...values, person_id: archive.person.id })
        await openArchive(archive.person.id)
      }
      setAction(null)
      form.resetFields()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "人员档案保存失败")
    } finally {
      setSaving(false)
    }
  }

  // Requirement: D-095 — 编辑态直接覆盖主档；只提交用户实际改动的字段，
  // 未改动的字段不回传，避免把没动过的值重新写一遍。
  async function saveEdit(values: Record<string, unknown>): Promise<void> {
    if (!archive) return
    const changes: Record<string, unknown> = {}
    for (const field of PERSON_CORRECTABLE_FIELDS) {
      const next = values[field]
      const current = (archive.person as unknown as Record<string, unknown>)[field]
      if (normalizeFieldValue(next) !== normalizeFieldValue(current)) {
        changes[field] = next === "" ? null : next
      }
    }
    if (Object.keys(changes).length === 0) {
      setError("没有需要保存的基础信息变更")
      return
    }
    setSaving(true)
    setError(null)
    try {
      await workforceApi.updatePerson(token, archive.person.id, {
        ...changes,
        change_reason: values.change_reason,
      })
      await openArchive(archive.person.id)
      await load(filters.search)
      setDrawerMode("view")
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "基础信息保存失败")
    } finally {
      setSaving(false)
    }
  }

  // Requirement: D-095 — 修正态不写主档，只登记带生效日期的修正记录。
  async function saveCorrection(values: Record<string, unknown>): Promise<void> {
    if (!archive) return
    const fieldCode = String(values.field_code ?? "")
    const effectiveFrom = values.effective_from as Dayjs | undefined
    setSaving(true)
    setError(null)
    try {
      await workforceApi.createPersonCorrection(token, archive.person.id, {
        field_code: fieldCode,
        new_value: values.new_value === "" ? null : values.new_value,
        effective_from: effectiveFrom ? effectiveFrom.format("YYYY-MM-DD") : "",
        change_reason: values.change_reason ? String(values.change_reason) : null,
      })
      await openArchive(archive.person.id)
      setDrawerMode("view")
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "修正记录提交失败")
    } finally {
      setSaving(false)
    }
  }

  const legalOptions = useMemo(
    () => legalEntities.map((item) => ({ label: `${item.name} (${item.code})`, value: item.id })),
    [legalEntities],
  )
  const organizationOptions = useMemo(
    () => organizations.map((item) => ({ label: `${item.name} (${item.code})`, value: item.id })),
    [organizations],
  )
  const jobOptions = useMemo(
    () => jobs.map((item) => ({ label: `${item.name} (${item.code})`, value: item.id })),
    [jobs],
  )

  // Requirement: D-095 — 修正态要区分「登记值」（主档）与「当前生效值」
  // （主档 + 已生效修正），让用户知道改的是哪一层的值。
  const registeredPerson = archive?.registered_person ?? archive?.person
  const registeredValue = correctionField
    ? String((registeredPerson as unknown as Record<string, unknown> | undefined)?.[correctionField] ?? "")
    : ""
  const effectiveValue = correctionField
    ? String((archive?.person as unknown as Record<string, unknown> | undefined)?.[correctionField] ?? "")
    : ""

  const modalTitle: Record<Exclude<Action, null>, string> = {
    legalEntityRelation: "调整四类法人主体",
    person: "新建人员档案",
    employment: "建立劳动关系",
    assignment: "新增组织职务关系",
    agreement: "登记协议关系",
  }

  return (
    <WorkspaceShell
      titleId="people-title"
      title="人员中心"
      subtitle="自然人、雇佣经历、主组织职务和协议关系分层保存。"
      actions={canAdmin && !filters.asOf ? (
        // EMP-IMPORT-20261130: employee initialization belongs to the personnel workspace.
        <Space wrap size={8}><EmployeeImport token={token} onDone={() => { setPage(1); void load(filters.search) }} /><Button type="primary" onClick={() => openAction("person")}>新建人员</Button></Space>
      ) : null}
      error={error}
      onErrorClose={() => setError(null)}
    >
      {/* PEOPLE-ORG-VIEW-20261201: 组织视图只读且要求组织与人员查看权限。 */}
      {canViewOrganizations && canViewHistory && <Tabs activeKey={viewMode} onChange={(mode) => {
        setViewMode(mode); setError(null)
        if (mode === "list") void load(filters.search, filters.asOf, page, filters.status, filters.organizationId)
      }} items={[{ key: "list", label: "列表" }, { key: "organization", label: "组织架构" }]} />}
      <FilterBar
        layout="flat"
        ariaLabel="人员筛选"
        actions={(
          <>
            <Button onClick={resetFilters}>重置</Button>
            <Button type="primary" onClick={applyFilters}>查询</Button>
          </>
        )}
      >
        {canViewHistory && <FilterField label="时点日期"><Input type="date" aria-label="时点日期" value={filterDraft.asOf ?? ""} onChange={(event) => setFilterDraft((previous) => ({ ...previous, asOf: event.target.value || undefined, status: undefined, organizationId: undefined }))} /></FilterField>}
        {!organizationMode && filterDraft.asOf && canViewOrganizations && <FilterField label="主组织"><Select aria-label="主组织" allowClear placeholder="全部组织" value={filterDraft.organizationId} options={organizationOptions} onChange={(value: string | undefined) => setFilterDraft((previous) => ({ ...previous, organizationId: value }))} /></FilterField>}
        <FilterField label="姓名或工号">
          <Input.Search
            allowClear
            aria-label="搜索姓名或工号"
            placeholder="搜索姓名或工号"
            value={filterDraft.search}
            onChange={(event) => setFilterDraft((previous) => ({ ...previous, search: event.target.value }))}
          />
        </FilterField>
        {!organizationMode && <FilterField label="在职状态">
          <Select
            aria-label="在职状态"
            allowClear
            placeholder="全部状态"
            value={filterDraft.status}
            options={filterDraft.asOf ? [{ value: "active", label: "在职" }, { value: "pending_start", label: "待入职" }] : EMPLOYMENT_STATUS_OPTIONS}
            onChange={(value: string | undefined) => setFilterDraft((previous) => ({ ...previous, status: value }))}
          />
        </FilterField>}
      </FilterBar>
      {filters.asOf && <Alert type="info" showIcon title={`时点名册 · ${filters.asOf}（只读）`} description={historical?.field_history_note ?? "时点人员字段按登记值及生效修正回看，不等于完整档案快照。"} />}
      {/* PEOPLE-LIST-20261201: 三项任职信息直接使用列表接口汇总结果，无逐人详情请求。 */}
      {organizationMode ? <PeopleOrganizationView key={organizationRefresh} token={token} asOf={filters.asOf} search={filters.search} onOpenPerson={(row, date) => {
        if (canViewArchive) { void openArchive(row.person_id); return }
        // 兼岗可没有主职雇佣，直接展示已授权任职行，不以旧主职名册替代。
        detailSequence.current++; setSnapshot(null); setArchive(null); setDrawerMode("view"); setOrganizationPerson({ row, date })
      }} /> : <DataTable<ListPerson>
        rowKey="id"
        loading={loading}
        dataSource={filters.asOf ? (historical?.items ?? []).map((row) => ({ id: row.person_id, display_name: row.display_name ?? row.legal_name ?? "—", employee_number: row.employee_number, status: row.employment_status ?? "", primary_organization_name: row.organization_name, primary_job_name: row.job_name, hire_date: row.hire_date })) : [...pagedPeople]}
        columns={[
          { title: "姓名", dataIndex: "display_name", width: 160 },
          { title: "工号", dataIndex: "employee_number", width: 140, render: (value) => value || "待分配" },
          { title: "主组织", dataIndex: "primary_organization_name", width: 160, render: (value) => value || "—" },
          { title: "职位", dataIndex: "primary_job_name", width: 180, render: (value) => value || "—" },
          {
            title: "在职状态",
            dataIndex: "status",
            width: 110,
            render: (value: string) => (
              value === "active"
                ? <Tag color="success" variant="outlined">在职</Tag>
                : <Tag variant="outlined">{filters.asOf ? value === "pending_start" ? "待入职" : "—" : "停用"}</Tag>
            ),
          },
          { title: "入职日期", dataIndex: "hire_date", width: 140, render: (value) => value || "—" },
          {
            title: "操作",
            key: "action",
            width: 120,
            render: (_value, row) => (
              <Button type="link" size="small" onClick={(event) => { event.stopPropagation(); void openArchive(row.id) }}>
                查看档案
              </Button>
            ),
          },
        ]}
        emptyText={filters.asOf ? "该时点没有在册员工" : "暂无人员档案"}
        pagination={{
          current: page,
          pageSize: PEOPLE_PAGE_SIZE,
          total: filters.asOf ? historical?.total ?? 0 : visiblePeople.length,
          showSizeChanger: false,
          showTotalLabel: "名员工",
          onChange: (nextPage) => { setPage(nextPage); if (filters.asOf) void load(filters.search, filters.asOf, nextPage, filters.status, canViewOrganizations ? filters.organizationId : undefined) },
        }}
        onRow={(row) => ({ onClick: () => void openArchive(row.id) })}
      />}

      <Drawer
        // PEOPLE-RESUME-20261201: 员工档案统一使用视口宽度的3/4，随窗口尺寸变化。
        size="75vw"
        title={(
          <div className="drawer-heading">
            <div className="drawer-heading-title">
              {(organizationPerson?.row.person_id || snapshot?.row?.person_id || archive?.person.id) && <PersonAvatar token={token} personId={(organizationPerson?.row.person_id || snapshot?.row?.person_id || archive?.person.id)!} name={organizationPerson?.row.display_name || snapshot?.row?.display_name || archive?.person.display_name} size={40} historical={Boolean(snapshot || filters.asOf || organizationPerson)} />}
              {organizationPerson ? `${organizationPerson.row.display_name ?? "未命名人员"}${organizationPerson.row.relation_type === "concurrent" ? "（兼）" : ""} · ${organizationPerson.row.employee_number ?? "待分配"}` : snapshot ? snapshot.row ? `${snapshot.row.display_name ?? "未命名人员"} · ${snapshot.row.employee_number ?? "待分配"}` : "人员时点信息" : archive ? `${archive.person.display_name} · ${archive.person.employee_number ?? "待分配"}` : "人员档案"}
            </div>
            <div className="drawer-heading-subtitle">
              {(snapshot || filters.asOf || organizationPerson) && <span>当前头像（非历史照片） · </span>}
              {drawerMode === "edit"
                ? "员工档案 · 编辑基础信息"
                : drawerMode === "correction"
                  ? "员工档案 · 修正基础信息"
                  : organizationPerson ? `员工档案 · 任职时点 ${organizationPerson.date}（只读）` : snapshot ? `员工档案 · 时点信息 ${snapshot.date}（只读）` : filters.asOf ? "员工档案 · 当前档案（非时点）" : "员工档案 · 人员中心"}
            </div>
          </div>
        )}
        open={Boolean(archive || snapshot || organizationPerson)}
        onClose={() => { detailSequence.current++; setSnapshot(null); setArchive(null); setOrganizationPerson(null); closeDrawerMode() }}
        // Requirement: D-095 — 抽屉头提供两个语义不同的入口：编辑（主路径，立即生效）
        // 与修正（版本化写操作，需要生效日期）。
        extra={drawerMode === "view" && (archive || snapshot) ? (
          <Space wrap size={8}>
            {archive && !snapshot && !filters.asOf && canAdmin && <PersonAvatarUpload token={token} personId={archive.person.id} canUpload />}
            {snapshot && archive && <Button onClick={() => { detailSequence.current++; setSnapshot(null) }}>返回当前档案</Button>}
            {!snapshot && archive && canViewHistory && <Button disabled={!filters.asOf} title={!filters.asOf ? "请先选择时点日期并点击查询" : undefined} onClick={() => void openSnapshot(archive.person.id)}>查看时点信息</Button>}
            {!snapshot && !filters.asOf && canAdmin && <><Button onClick={() => setDrawerMode("correction")}>修正</Button><Button type="primary" onClick={() => setDrawerMode("edit")}>编辑</Button></>}
          </Space>
        ) : null}
        // 编辑态与修正态的操作条放在抽屉底部，取消后回到预览态。
        footer={drawerMode === "edit" ? (
          <Space wrap size={8} className="drawer-footer">
            <Button onClick={closeDrawerMode}>取消</Button>
            <Button type="primary" loading={saving} onClick={() => editForm.submit()}>保存</Button>
          </Space>
        ) : drawerMode === "correction" ? (
          <Space wrap size={8} className="drawer-footer">
            <Button onClick={closeDrawerMode}>取消</Button>
            <Button type="primary" loading={saving} onClick={() => correctionForm.submit()}>提交修正</Button>
          </Space>
        ) : null}
      >
        {organizationPerson && <Space orientation="vertical" style={{ width: "100%" }}>
          <Alert type="info" title={`任职时点信息 · ${organizationPerson.date}（只读）`} description="仅展示该组织任职的基本信息，不代表完整人员档案。" />
          <Descriptions bordered column={1} items={[
            { key: "name", label: "姓名", children: `${organizationPerson.row.display_name ?? "未命名人员"}${organizationPerson.row.relation_type === "concurrent" ? "（兼）" : ""}` },
            { key: "number", label: "工号", children: organizationPerson.row.employee_number ?? "—" },
            { key: "org", label: "任职组织", children: organizationPerson.row.organization_name },
            { key: "job", label: "职位", children: organizationPerson.row.job_name ?? "—" },
            { key: "type", label: "任职类型", children: organizationPerson.row.relation_type === "concurrent" ? "兼岗" : "主职" },
            { key: "start", label: "任职生效日期", children: organizationPerson.row.effective_from },
            { key: "end", label: "任职结束日期", children: organizationPerson.row.effective_to ?? "长期" },
          ]} />
        </Space>}
        {snapshot && <Space orientation="vertical" style={{ width: "100%" }}>
          {snapshot.loading ? <Alert type="info" title="正在加载时点信息" /> : snapshot.error ? <Alert type="error" title={snapshot.error} /> : snapshot.row ? <Descriptions bordered column={1} size="small" items={[
            { key: "date", label: "查看时点", children: snapshot.date },
            { key: "name", label: "姓名（时点）", children: snapshot.row.display_name ?? "—" },
            { key: "number", label: "工号", children: snapshot.row.employee_number ?? "—" },
            { key: "org", label: "主组织（时点）", children: snapshot.row.organization_name ?? "—" },
            { key: "job", label: "职位（时点）", children: snapshot.row.job_name ?? "—" },
            { key: "work-location", label: "主职工作地（时点）", children: snapshot.row.work_location_name ?? "—" },
            { key: "status", label: "在职状态（时点）", children: snapshot.row.employment_status === "active" ? "在职" : snapshot.row.employment_status === "pending_start" ? "待入职" : "—" },
            { key: "hire", label: "入职日期（时点）", children: snapshot.row.hire_date ?? "—" },
            { key: "fields", label: "修正过的字段", children: snapshot.row.corrected_fields.map(personFieldLabel).join("、") || "无（该时点字段值等于当前登记值）" },
          ]} /> : <Alert type="info" title={`${snapshot.date} 该人员不在册`} />}
          <Alert type="info" title={snapshot.note ?? "时点人员字段按登记值及生效修正回看，未修正字段沿用当前登记值，并非完整档案快照。"} />
        </Space>}
        {archive && !snapshot && drawerMode === "view" && (
          <Tabs items={[
            {
              key: "basic",
              label: "基础信息",
              destroyOnHidden: true,
              children: <><Descriptions bordered size="small" column={2}>
                <Descriptions.Item label="法定姓名">{archive.person.legal_name}</Descriptions.Item>
                <Descriptions.Item label="姓名">{archive.person.display_name}</Descriptions.Item>
                <Descriptions.Item label="曾用名">{archive.person.former_name || "—"}</Descriptions.Item>
                <Descriptions.Item label="性别">{archive.person.gender_code || "—"}</Descriptions.Item>
                <Descriptions.Item label="出生日期">{archive.person.birth_date || "—"}</Descriptions.Item>
                {/* EMP-IMPORT-20261130: imported optional information must remain visible for review. */}
                <Descriptions.Item label="参加工作时间">{archive.person.first_work_date || "—"}</Descriptions.Item>
                <Descriptions.Item label="昵称">{archive.person.nickname || "—"}</Descriptions.Item>
                <Descriptions.Item label="描述">{archive.person.notes || "—"}</Descriptions.Item>
                <Descriptions.Item label="国籍">{archive.person.nationality_code || "—"}</Descriptions.Item>
                <Descriptions.Item label="国家/地区">{archive.person.country_code || "—"}</Descriptions.Item>
                <Descriptions.Item label="民族代码">{archive.person.ethnicity_code || "—"}</Descriptions.Item>
                <Descriptions.Item label="婚姻状况代码">{archive.person.marital_status_code || "—"}</Descriptions.Item>
                <Descriptions.Item label="政治面貌代码">{archive.person.political_status_code || "—"}</Descriptions.Item>
              </Descriptions>
              {canViewArchive && <PersonnelSubrecordsPanel token={token} personId={archive.person.id}
                section="sensitive" asOf={filters.asOf} canAdmin={canAdmin && !filters.asOf}
                canEditPersonalContacts={canEditPersonalContacts && !organizationMode && !filters.asOf} autoReveal={canRevealPersonal}/>}
              </>,
            },
            {
              // Requirement: D-095 — 修正记录是只读的历史清单，
              // 与「基础信息」的当前生效结果分开呈现。
              key: "corrections",
              label: `修正记录 ${archive.corrections?.length ?? 0}`,
              children: (archive.corrections?.length ?? 0) > 0 ? (
                <Table rowKey="id" pagination={false} dataSource={[...(archive.corrections ?? [])]} columns={[
                  { title: "字段", dataIndex: "field_code", render: (value: string) => personFieldLabel(value) },
                  { title: "修正后值", dataIndex: "new_value", render: (value: string | null) => value || "（清空）" },
                  { title: "生效日期", dataIndex: "effective_from" },
                  { title: "原因", dataIndex: "change_reason", render: (value: string | null) => value || "—" },
                  { title: "记录时间", dataIndex: "created_at", render: (value: string) => businessTimestamp(value) },
                ]} />
              ) : <EmptyState description="暂无修正记录" />,
            },
            {
              // PEOPLE-RESUME-20261201: 经历按截图分组提升为一级页签，原数据和敏感权限保留。
              key: "work-experiences",
              label: "工作经历",
              children: <PersonnelSubrecordsPanel token={token} personId={archive.person.id} canAdmin={canAdmin && !filters.asOf} section="work" />,
            },
            {
              key: "project-experiences",
              label: "项目经历",
              children: <PersonnelSubrecordsPanel token={token} personId={archive.person.id} canAdmin={canAdmin && !filters.asOf} section="project" />,
            },
            {
              key: "education-records",
              label: "教育情况",
              children: <PersonnelSubrecordsPanel token={token} personId={archive.person.id} canAdmin={canAdmin && !filters.asOf} section="education" />,
            },
            {
              // PEOPLE-FAMILY-20261201: 家庭成员独立维护，紧急联系人仅为本记录标记。
              key: "family-members",
              label: "家庭成员",
              destroyOnHidden: true,
              children: <PersonnelSubrecordsPanel token={token} personId={archive.person.id} canAdmin={canAdmin && !filters.asOf} section="family" />,
            },
            {
              key: "attachments",
              label: "其他",
              children: <PersonAttachmentPanel token={token} personId={archive.person.id} canAdmin={canAdmin && !filters.asOf} />,
            },
            ...(canAdmin && !filters.asOf
              ? [{
                // Requirement: HR-LABEL-016 — 员工标签的读写在后端都要求 WORKFORCE_ADMIN，
                // 因此该 Tab 只对具备该权限的用户展示，避免给出必然 403 的入口。
                key: "person-labels",
                label: "员工标签",
                children: <PersonLabelPanel token={token} personId={archive.person.id} canAdmin={canAdmin} />,
              }]
              : []),
            {
              key: "employment",
              label: `劳动关系 ${archive.employments.length}`,
              children: <><Space wrap size={8} className="tab-actions">{canAdmin && <Button type="primary" onClick={() => openAction("employment")}>建立劳动关系</Button>}</Space><Table rowKey="id" pagination={false} dataSource={[...archive.employments]} columns={[
                { title: "人员类型", dataIndex: "employee_type_code" },
                { title: "状态", dataIndex: "status", render: (value) => <Tag>{value}</Tag> },
                { title: "计划入职", dataIndex: "planned_start_date" },
                { title: "实际入职", dataIndex: "actual_start_date", render: (value) => value || "—" },
                { title: "结束日期", dataIndex: "end_date", render: (value) => value || "—" },
              ]} /></>,
            },
            {
              key: "legal-entity-history",
              label: `四类主体版本 ${archive.legal_entity_relations.length}`,
              children: <><Space wrap size={8} className="tab-actions">{canAdmin && <Button type="primary" disabled={!archive.employments.length} onClick={() => openAction("legalEntityRelation")}>新增主体版本</Button>}</Space><Table rowKey="id" pagination={false} dataSource={[...archive.legal_entity_relations]} columns={[
                { title: "关系类型", dataIndex: "relation_kind" },
                { title: "法人主体", dataIndex: "legal_entity_id", render: (value) => legalEntities.find((item) => item.id === value)?.name ?? value },
                { title: "生效日期", dataIndex: "effective_from" },
                { title: "失效日期", dataIndex: "effective_to", render: (value) => value || "—" },
                { title: "版本", dataIndex: "version" },
                { title: "变更原因", dataIndex: "change_reason" },
              ]} /></>,
            },
            {
              key: "assignments",
              label: `组织职务 ${archive.assignments.length}`,
              children: <><Space wrap size={8} className="tab-actions">{canAdmin && <Button type="primary" disabled={!archive.employments.length} onClick={() => openAction("assignment")}>新增关系</Button>}</Space><Table rowKey="id" pagination={false} dataSource={[...archive.assignments]} columns={[
                { title: "关系类型", dataIndex: "relation_type" },
                { title: "组织", dataIndex: "organization_id", render: (value) => organizations.find((item) => item.id === value)?.name ?? value },
                { title: "职务", dataIndex: "job_id", render: (value) => jobs.find((item) => item.id === value)?.name ?? value ?? "—" },
                { title: "职级", dataIndex: "level_code", render: (value: string | null) => value || "—" },
                { title: "职等", dataIndex: "grade_code", render: (value: string | null) => value || "—" },
                { title: "生效日期", dataIndex: "effective_from" },
                { title: "失效日期", dataIndex: "effective_to", render: (value) => value || "—" },
              ]} /></>,
            },
            {
              key: "work-locations", label: "任职工作地",
              children: <AssignmentLocations key={archive.person.id} token={token} person={archive.person.id} editable={canAdmin}/>,
            },
            {
              key: "agreements",
              label: `协议关系 ${archive.agreements.length}`,
              children: <><Space wrap size={8} className="tab-actions">{canAdmin && <Button type="primary" onClick={() => openAction("agreement")}>登记协议关系</Button>}</Space><Table rowKey="id" pagination={false} dataSource={[...archive.agreements]} columns={[
                { title: "协议类型", dataIndex: "agreement_type_code" },
                { title: "法人主体", dataIndex: "legal_entity_id", render: (value) => legalEntities.find((item) => item.id === value)?.name ?? value ?? "—" },
                { title: "合作方", dataIndex: "counterparty_name", render: (value) => value || "—" },
                { title: "生效日期", dataIndex: "effective_from" },
                { title: "失效日期", dataIndex: "effective_to", render: (value) => value || "—" },
              ]} /></>,
            },
          ]} />
        )}
        {archive && drawerMode === "edit" && (
          // Requirement: D-095 — 编辑态直接覆盖主档，改完立即生效，不产生版本。
          <Form
            form={editForm}
            layout="vertical"
            requiredMark={false}
            onFinish={(values) => void saveEdit(values)}
          >
            <Form.Item label="法定姓名" name="legal_name" rules={[{ required: true }]}><Input /></Form.Item>
            <Form.Item label="显示姓名" name="display_name" rules={[{ required: true }]}><Input /></Form.Item>
            <Form.Item label="曾用名" name="former_name"><Input /></Form.Item>
            <Form.Item label="性别代码" name="gender_code"><Input /></Form.Item>
            <Form.Item label="出生日期" name="birth_date"><Input type="date" /></Form.Item>
            <Form.Item label="国籍代码" name="nationality_code"><Input maxLength={3} /></Form.Item>
            <Form.Item label="国家/地区代码" name="country_code"><Input maxLength={3} /></Form.Item>
            <Form.Item label="民族代码" name="ethnicity_code"><Input /></Form.Item>
            <Form.Item label="婚姻状况代码" name="marital_status_code"><Input /></Form.Item>
            <Form.Item label="政治面貌代码" name="political_status_code"><Input /></Form.Item>
            <Form.Item label="变更原因" name="change_reason" rules={[{ required: true, message: "请填写变更原因" }]}>
              <Input.TextArea rows={2} />
            </Form.Item>
          </Form>
        )}
        {archive && drawerMode === "correction" && (
          // Requirement: D-095 — 修正态不改主档，只登记带生效日期的修正记录。
          <Form
            form={correctionForm}
            layout="vertical"
            requiredMark={false}
            onFinish={(values) => void saveCorrection(values)}
          >
            <Form.Item label="待修正字段" name="field_code" rules={[{ required: true, message: "请选择待修正字段" }]}>
              <Select aria-label="待修正字段" options={CORRECTABLE_FIELD_OPTIONS} />
            </Form.Item>
            {correctionField ? (
              <Descriptions bordered size="small" column={1} items={[
                { key: "registered", label: "登记值", children: registeredValue || "—" },
                { key: "effective", label: "当前生效值", children: effectiveValue || "—" },
              ]} />
            ) : null}
            <Form.Item label="修正后值" name="new_value">
              <Input type={correctionField === "birth_date" ? "date" : "text"} />
            </Form.Item>
            <Form.Item label="生效日期" name="effective_from" rules={[{ required: true, message: "请选择生效日期" }]}>
              <DatePicker aria-label="选择生效日期" style={{ width: "100%" }} />
            </Form.Item>
            <Form.Item label="修正原因" name="change_reason">
              <Input.TextArea rows={2} />
            </Form.Item>
          </Form>
        )}
      </Drawer>

      <Modal
        destroyOnHidden
        title={action ? modalTitle[action] : ""}
        open={Boolean(action)}
        okText="保存"
        confirmLoading={saving}
        onOk={() => form.submit()}
        onCancel={() => setAction(null)}
      >
        <Form
          form={form}
          layout="vertical"
          requiredMark={false}
          onValuesChange={(changedValues) => {
            if (action === "person" && changedValues.legal_name && !form.getFieldValue("display_name")) {
              form.setFieldValue("display_name", changedValues.legal_name)
            }
          }}
          onFinish={(values) => void save(values)}
        >
          {action === "person" && <>
            <Form.Item label="法定姓名" name="legal_name" rules={[{ required: true }]}><Input /></Form.Item>
            <Form.Item label="显示姓名（留空则同法定姓名）" name="display_name"><Input /></Form.Item>
            <Form.Item label="曾用名" name="former_name"><Input /></Form.Item>
            <Form.Item label="性别代码" name="gender_code"><Input /></Form.Item>
            <Form.Item label="出生日期" name="birth_date"><Input type="date" /></Form.Item>
            <Form.Item label="国籍代码" name="nationality_code"><Input maxLength={3} /></Form.Item>
            <Form.Item label="国家/地区代码" name="country_code"><Input maxLength={3} /></Form.Item>
            <Form.Item label="民族代码" name="ethnicity_code"><Input /></Form.Item>
            <Form.Item label="婚姻状况代码" name="marital_status_code"><Input /></Form.Item>
            <Form.Item label="政治面貌代码" name="political_status_code"><Input /></Form.Item>
          </>}
          {action === "employment" && <>
            <Form.Item label="人员类型" name="employee_type_code" rules={[{ required: true }]}><Input placeholder="例如 REGULAR、CAMPUS" /></Form.Item>
            <Form.Item label="计划入职日期" name="planned_start_date" initialValue={businessDate()} rules={[{ required: true }]}><Input type="date" /></Form.Item>
            <Form.Item label="劳动合同主体" name="contract_legal_entity_id" rules={[{ required: true }]}><Select showSearch optionFilterProp="label" options={legalOptions} /></Form.Item>
            <Form.Item label="发薪主体（留空则同合同主体）" name="payroll_legal_entity_id"><Select allowClear showSearch optionFilterProp="label" options={legalOptions} /></Form.Item>
            <Form.Item label="社保主体（留空则同合同主体）" name="social_insurance_legal_entity_id"><Select allowClear showSearch optionFilterProp="label" options={legalOptions} /></Form.Item>
            <Form.Item label="个税主体（留空则同合同主体）" name="tax_legal_entity_id"><Select allowClear showSearch optionFilterProp="label" options={legalOptions} /></Form.Item>
          </>}
          {action === "legalEntityRelation" && <>
            <Form.Item label="劳动关系" name="employment_id" rules={[{ required: true }]}><Select options={archive?.employments.map((item) => ({ label: `${item.employee_type_code} · ${item.planned_start_date}`, value: item.id }))} /></Form.Item>
            <Form.Item label="主体类型" name="relation_kind" rules={[{ required: true }]}><Select options={[
              { value: "contract", label: "劳动合同主体" }, { value: "payroll", label: "发薪主体" }, { value: "social_insurance", label: "社保主体" }, { value: "tax", label: "个税主体" },
            ]} /></Form.Item>
            <Form.Item label="法人主体" name="legal_entity_id" rules={[{ required: true }]}><Select showSearch optionFilterProp="label" options={legalOptions} /></Form.Item>
            <Form.Item label="生效日期" name="effective_from" initialValue={businessDate()} rules={[{ required: true }]}><Input type="date" /></Form.Item>
          </>}
          {action === "assignment" && <>
            <Form.Item label="劳动关系" name="employment_id" rules={[{ required: true }]}><Select options={archive?.employments.map((item) => ({ label: `${item.employee_type_code} · ${item.planned_start_date}`, value: item.id }))} /></Form.Item>
            <Form.Item label="关系类型" name="relation_type" initialValue="primary" rules={[{ required: true }]}><Select options={[
              { value: "primary", label: "主组织/主职务" }, { value: "concurrent", label: "兼岗" }, { value: "secondment", label: "借调" }, { value: "project", label: "项目" }, { value: "virtual", label: "虚拟组织" },
            ]} /></Form.Item>
            <Form.Item label="组织" name="organization_id" rules={[{ required: true }]}><Select showSearch optionFilterProp="label" options={organizationOptions} /></Form.Item>
            <Form.Item label="职务" name="job_id"><Select allowClear showSearch optionFilterProp="label" options={jobOptions} /></Form.Item>
            <Form.Item label="生效日期" name="effective_from" initialValue={businessDate()} rules={[{ required: true }]}><Input type="date" /></Form.Item>
            <Form.Item label="失效日期" name="effective_to"><Input type="date" /></Form.Item>
          </>}
          {action === "agreement" && <>
            <Form.Item label="协议关系类型" name="agreement_type_code" rules={[{ required: true }]}><Input placeholder="例如 COOPERATION、DISPATCH" /></Form.Item>
            <Form.Item label="关联法人" name="legal_entity_id"><Select allowClear showSearch optionFilterProp="label" options={legalOptions} /></Form.Item>
            <Form.Item label="合作方名称" name="counterparty_name"><Input /></Form.Item>
            <Form.Item label="生效日期" name="effective_from" initialValue={businessDate()} rules={[{ required: true }]}><Input type="date" /></Form.Item>
            <Form.Item label="失效日期" name="effective_to"><Input type="date" /></Form.Item>
          </>}
          {action && <Form.Item label="变更原因" name="change_reason" rules={[{ required: true }]}><Input.TextArea rows={2} /></Form.Item>}
        </Form>
      </Modal>
    </WorkspaceShell>
  )
}
