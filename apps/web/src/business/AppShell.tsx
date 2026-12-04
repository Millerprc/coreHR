// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import {
  Alert,
  Button, Dropdown,
  Layout,
  Menu,
  Tabs,
  Tooltip,
  Typography,
} from "antd"
import { ChevronsUpDown, LogOut, PanelLeft } from "lucide-react"
import { useCallback, useEffect, useMemo, useState } from "react"

import { getLicense, logout } from "./client"
import { WorkspaceIcon } from "./components/WorkspaceIcon"
import { WorkbenchInbox } from "./features/workbench/WorkbenchInbox"
import { DictionaryWorkspace } from "./features/configuration/DictionaryWorkspace"
import { GovernanceWorkspace } from "./features/governance/GovernanceWorkspace"
import { LicenseBadge } from "./features/license/LicenseBadge"
import { LicenseBanner } from "./features/license/LicenseBanner"
import { LicenseWorkspace } from "./features/license/LicenseWorkspace"
import { licenseModuleNames } from "./features/license/licenseLabels"
import {
  bakedWatermarkText,
  licenseWatermarkText,
  moduleWriteAllowed,
  normalizeLicenseState,
} from "./features/license/licenseState"
import { AccountWorkspace } from "./features/platform/AccountWorkspace"
import { AuditLogWorkspace } from "./features/platform/AuditLogWorkspace"
import { AttendanceWorkspace } from "./features/attendance/AttendanceWorkspace"
import { LifecycleWorkspace } from "./features/lifecycle/LifecycleWorkspace"
import { ApplicationPanel } from "./features/lifecycle/ApplicationPanel"
import { CandidatePanel } from "./features/lifecycle/CandidatePanel"
import { WorkflowPanel } from "./features/lifecycle/WorkflowPanel"
import { BpmsWorkspace } from "./features/bpms/BpmsWorkspace"
import { MessageBell } from "./features/messaging/MessageBell"
import { OrganizationDetailWorkspace } from "./features/organization/OrganizationDetailWorkspace"
import { OrganizationWorkspace } from "./features/organization/OrganizationWorkspace"
import { PositionWorkspace } from "./features/organization/PositionWorkspace"
import { ReportingWorkspace } from "./features/organization/ReportingWorkspace"
import { HeadcountWorkspace } from "./features/workforce/HeadcountWorkspace"
import { PeopleWorkspace } from "./features/workforce/PeopleWorkspace"
import { PeopleBasicData } from "./features/workforce/PeopleBasicData"
import { RecruitmentWorkspace } from "./features/workforce/RecruitmentWorkspace"
import { RecruitmentBasicData } from "./features/workforce/RecruitmentBasicData"
import {
  isWorkspaceKey,
  lifecycleRoutes,
  organizationDetailRouteFromHash,
  organizationWorkspaceKeys,
  peopleWorkspaceKeys,
  recruitmentWorkspaceKeys,
  peopleHistoryFromHash,
  workspaceFromHash,
  workspaces,
} from "./navigation"
import type { OrganizationDetailRoute, WorkspaceDefinition } from "./navigation"
import type { WorkspaceKey } from "./navigation"
import type { LicenseModuleKey, LicenseState, UserProfile } from "./types"


const { Content, Header, Sider } = Layout


interface AppShellProps {
  readonly token: string
  readonly user: UserProfile
  readonly onSignedOut: () => void
}




function PendingWorkspace({ label }: { readonly label: string }) {
  return (
    <section className="workspace-section">
      <Typography.Title level={2}>{label}</Typography.Title>
      <Alert type="info" showIcon title="该工作区将在第一阶段后续批次开放" description="当前不会显示假功能或占位业务表单。" />
    </section>
  )
}


export function AppShell({ token, user, onSignedOut }: AppShellProps) {
  const lifecycleAdmin = user.permissions.includes("*") || user.permissions.includes("LIFECYCLE_ADMIN")
  const [selected, setSelected] = useState<WorkspaceKey>(() => workspaceFromHash(window.location.hash, lifecycleAdmin))
  const [peopleHistoryEntry, setPeopleHistoryEntry] = useState(() => peopleHistoryFromHash(window.location.hash))
  const [organizationDetailRoute, setOrganizationDetailRoute] = useState<OrganizationDetailRoute | null>(
    () => organizationDetailRouteFromHash(window.location.hash),
  )
  const [signingOut, setSigningOut] = useState(false)
  const [navCollapsed, setNavCollapsed] = useState(false)
  const [narrow, setNarrow] = useState(false)
  const [accountOpen, setAccountOpen] = useState(false)
  const [openMenuKeys, setOpenMenuKeys] = useState<readonly string[]>(() =>
    recruitmentWorkspaceKeys.includes(selected) ? ["recruitment-management"] : ["organization-management"])
  // Requirement: D-108 — 授权状态只由后端给出；读取失败时按未授权（只读演示）处理。
  const [license, setLicense] = useState<LicenseState | null>(null)
  const [licenseLoaded, setLicenseLoaded] = useState(false)

  const can = useCallback(
    (permission: string) => user.permissions.includes("*") || user.permissions.includes(permission),
    [user.permissions],
  )

  const loadLicense = useCallback(async () => {
    try {
      setLicense(normalizeLicenseState(await getLicense(token)))
    } catch {
      setLicense(normalizeLicenseState(null))
    } finally {
      setLicenseLoaded(true)
    }
  }, [token])

  useEffect(() => { void loadLicense() }, [loadLicense])

  const isModuleLocked = useCallback(
    (module: LicenseModuleKey) => !moduleWriteAllowed(license, module),
    [license],
  )

  const navigate = useCallback((key: WorkspaceKey) => {
    window.location.hash = key
    setSelected(key)
    setOrganizationDetailRoute(null)
    setPeopleHistoryEntry(false)
  }, [])

  useEffect(() => {
    const handleHashChange = () => {
      const target = workspaceFromHash(window.location.hash, lifecycleAdmin)
      // LIFECYCLE-NAV-20261201: 旧书签保留；普通审批人继续进入自己的流程中心。
      if (window.location.hash.split("?", 1)[0] === "#lifecycle") {
        window.history.replaceState(null, "", `#${target}`)
      }
      setSelected(target)
      setPeopleHistoryEntry(peopleHistoryFromHash(window.location.hash))
      setOrganizationDetailRoute(organizationDetailRouteFromHash(window.location.hash))
    }
    handleHashChange()
    window.addEventListener("hashchange", handleHashChange)
    return () => window.removeEventListener("hashchange", handleHashChange)
  }, [lifecycleAdmin])

  // PEOPLE-TIMEPOINT-20261201: retain the old history bookmark without a duplicate menu.
  useEffect(() => {
    if (window.location.hash.replace(/^#/, "").split("?", 1)[0] === "historical-roster") {
      window.history.replaceState(null, "", "#people?view=history")
    }
  }, [selected, peopleHistoryEntry])

  const visibleWorkspaces = useMemo(
    // Requirement: WFC-POSITION-R20261118 — 基础资料是共享宿主页，各页签独立鉴权。
    () => workspaces.filter((workspace) => !workspace.permission || can(workspace.permission)
      || (workspace.key === "configuration" && (can("WORKFORCE_ADMIN") || can("ORGANIZATION_VIEW")))
      || (workspace.key === "people" && can("PERSON_VIEW"))),
    [can],
  )

  const menuItems = useMemo(() => {
    // Requirement: D-108 — 被锁模块的菜单项保留可见，带锁标与「需要 XX 模块授权」提示。
    const menuLabel = (workspace: WorkspaceDefinition): React.ReactNode => {
      const locked = (workspace.licensedModules ?? []).filter((module) => isModuleLocked(module))
      if (locked.length === 0) return workspace.label
      return (
        <Tooltip title={`需要 ${licenseModuleNames(locked)} 模块授权`}>
          <span className="workspace-menu-label">
            {workspace.label}
            <span className="license-lock" role="img" aria-label="需要授权" />
          </span>
        </Tooltip>
      )
    }
    const item = (key: WorkspaceKey) => {
      const workspace = visibleWorkspaces.find((candidate) => candidate.key === key)
      return workspace ? {
        key: workspace.key,
        label: menuLabel(workspace),
        disabled: !workspace.available,
      } : null
    }
    // UI-NAV-LEVEL：仅顶层入口带装饰图标；子菜单保留缩进、文字及必要的授权状态。
    const topItem = (key: WorkspaceKey) => {
      const entry = item(key)
      return entry && { ...entry, icon: <WorkspaceIcon name={key} /> }
    }
    const organizationChildren = organizationWorkspaceKeys
      .map(item)
      .filter((workspace): workspace is NonNullable<typeof workspace> => workspace !== null)
    const lifecycleChildren = lifecycleRoutes.map(({ key }) => item(key)).filter(child => child !== null)
    const standalone = visibleWorkspaces
      .filter((workspace) => workspace.key !== "dashboard" && !organizationWorkspaceKeys.includes(workspace.key) && !peopleWorkspaceKeys.includes(workspace.key))
      .map(workspace => {
        if (recruitmentWorkspaceKeys.includes(workspace.key)) return null
        if (!lifecycleRoutes.some(route => route.key === workspace.key)) return topItem(workspace.key)
        return workspace.key === lifecycleChildren[0]?.key
          ? { key: "lifecycle-management", icon: <WorkspaceIcon name="lifecycle-management" />, label: "员工生命周期", children: lifecycleChildren }
          : null
      })

    const peopleChildren = peopleWorkspaceKeys.map(item)
      .filter((workspace): workspace is NonNullable<typeof workspace> => workspace !== null)
    const recruitmentChildren = recruitmentWorkspaceKeys.map(item).filter(child => child !== null)
    // Requirement: ORG-PROT-001 — 组织管理菜单展开后呈现部门、职位、编制和基础资料入口。
    // PEOPLE-DICT-20261201: personnel dictionaries share the personnel navigation group.
    return [
      topItem("dashboard"),
      recruitmentChildren.length ? {
        key: "recruitment-management", label: "招聘管理", icon: <WorkspaceIcon name="recruitment-management" />,
        children: recruitmentChildren,
      } : null,
      organizationChildren.length ? {
        key: "organization-management",
        label: "组织管理",
        icon: <WorkspaceIcon name="organization-management" />,
        children: organizationChildren,
      } : null,
      peopleChildren.length ? { key: "people-management", label: "人员中心", icon: <WorkspaceIcon name="people-management" />, children: peopleChildren } : null,
      ...standalone,
    ].filter((workspace): workspace is NonNullable<typeof workspace> => workspace !== null)
  }, [visibleWorkspaces, isModuleLocked])

  const selectedWorkspace = workspaces.find((workspace) => workspace.key === selected)
  const selectedInOrganization = organizationWorkspaceKeys.includes(selected)
  const selectedInPeople = peopleWorkspaceKeys.includes(selected)
  const selectedInRecruitment = selected === "recruitment" || selected.startsWith("recruitment-")
  const lifecycleRoute = lifecycleRoutes.find(route => route.key === selected)
  // Requirement: D-091 — 面包屑分组与画板一致：组织管理分组内的入口带分组名，
  // 操作日志按画板归在「数据治理」分组下。
  const breadcrumbGroup = selectedInOrganization
    ? "组织管理"
    : selectedInPeople ? "人员中心" : selectedInRecruitment ? "招聘管理" : lifecycleRoute ? "员工生命周期" : selected === "audit" ? "数据治理" : null

  useEffect(() => {
    if (selectedInRecruitment) setOpenMenuKeys(keys => keys.includes("recruitment-management") ? keys : [...keys, "recruitment-management"])
  }, [selectedInRecruitment])

  useEffect(() => {
    if (!selectedInOrganization) return
    setOpenMenuKeys((current) => current.includes("organization-management")
      ? current
      : [...current, "organization-management"])
  }, [selected, selectedInOrganization])

  useEffect(() => {
    if (!selectedInPeople) return
    setOpenMenuKeys((current) => current.includes("people-management") ? current : [...current, "people-management"])
  }, [selected, selectedInPeople])

  useEffect(() => {
    if (lifecycleRoute && lifecycleAdmin) {
      setOpenMenuKeys(current => current.includes("lifecycle-management") ? current : [...current, "lifecycle-management"])
    }
  }, [lifecycleRoute, lifecycleAdmin])

  async function signOut(): Promise<void> {
    setSigningOut(true)
    await logout(token).catch(() => undefined)
    onSignedOut()
  }

  let content: React.ReactNode
  if (selected === "configuration") {
    content = <DictionaryWorkspace
      token={token}
      canAdminWorkforce={can("WORKFORCE_ADMIN")}
      canViewOrganization={can("ORGANIZATION_VIEW")}
      canAdminOrganization={can("ORGANIZATION_ADMIN")}
    />
  } else if (selected === "organization") {
    // Requirement: ORG-PROT-002 — 详情Hash在独立标签页直接打开，不先渲染部门列表。
    content = organizationDetailRoute ? (
      <OrganizationDetailWorkspace
        token={token}
        canAdmin={can("ORGANIZATION_ADMIN")}
        organizationId={organizationDetailRoute.organizationId}
        initialEffectiveAt={organizationDetailRoute.effectiveAt}
      />
    ) : (
      <OrganizationWorkspace token={token} canAdmin={can("ORGANIZATION_ADMIN")} />
    )
  } else if (selected === "people") {
    // A roster-only viewer must not gain sensitive archive or write access by consolidation.
    content = can("PERSON_VIEW") ? <PeopleWorkspace
      key={`${token}:${peopleHistoryEntry}`}
      token={token}
      canAdmin={can("WORKFORCE_ADMIN") && can("PERSON_SENSITIVE_VIEW")}
      canViewArchive={can("PERSON_SENSITIVE_VIEW")}
      canEditPersonalContacts={can("PERSON_VIEW") && can("PERSON_EDIT_BASIC") && can("PERSON_SENSITIVE_VIEW")}
      canRevealPersonal={can("PERSON_SENSITIVE_REVEAL")}
      canViewHistory={can("PERSON_VIEW")}
      canViewOrganizations={can("ORGANIZATION_VIEW")}
      initialHistoryMode={peopleHistoryEntry}
    /> : <Alert type="warning" title="无权访问人员档案" />
  } else if (selected === "people-configuration") {
    content = can("WORKFORCE_ADMIN") ? <PeopleBasicData token={token} /> : <Alert type="warning" title="无权访问人员基础资料" />
  } else if (selected === "positions") {
    content = <PositionWorkspace token={token} canAdmin={can("WORKFORCE_ADMIN")} />
  } else if (selected === "reporting") {
    content = <ReportingWorkspace token={token} canAdmin={can("WORKFORCE_ADMIN")} />
  } else if (selected === "audit") {
    content = <AuditLogWorkspace token={token} canAdmin={can("DATA_GOVERNANCE_ADMIN")} />
  } else if (selected === "headcount") {
    content = <HeadcountWorkspace token={token} canAdmin={can("WORKFORCE_ADMIN")} />
  } else if (selected === "recruitment") {
    content = <RecruitmentWorkspace token={token} canAdmin={can("LIFECYCLE_ADMIN")} />
  } else if (selected === "recruitment-configuration") {
    content = can("LIFECYCLE_ADMIN") ? <RecruitmentBasicData token={token} /> : <Alert type="warning" title="无权访问招聘基础资料" />
  } else if (selected === "recruitment-candidates") {
    content = lifecycleAdmin ? <CandidatePanel token={token} canAdmin={moduleWriteAllowed(license, "lifecycle")} /> : <Alert type="warning" title="无权查看候选人" />
  } else if (selected === "recruitment-applications" || selected === "recruitment-interviews" || selected === "recruitment-offers") {
    content = lifecycleAdmin ? <ApplicationPanel key={selected} token={token} canAdmin={moduleWriteAllowed(license, "lifecycle")}
      workspaceStage={selected === "recruitment-interviews" ? "interview" : selected === "recruitment-offers" ? "offer" : undefined} /> : <Alert type="warning" title="无权查看应聘记录" />
  } else if (selected === "bpms") {
    // BPMS-SCENARIOS-20261201: engine entry is shared; existing administration permission is not widened.
    const engine = <BpmsWorkspace token={token} canAdmin={lifecycleAdmin && moduleWriteAllowed(license, "workflow")} />
    // LIFECYCLE-NAV-20261201: 旧审批的历史模板与待办沿用原管理权限，仅迁移入口。
    content = lifecycleAdmin && moduleWriteAllowed(license, "lifecycle")
      ? <Tabs items={[
        { key: "engine", label: "流程与表单", children: engine },
        { key: "legacy", label: "历史流程", children: <WorkflowPanel token={token} canAdmin readOnlyTemplates /> },
      ]} />
      : engine
  } else if (lifecycleRoute) {
    content = !lifecycleAdmin ? <Alert type="warning" title="无权访问员工生命周期管理" />
      : moduleWriteAllowed(license, "lifecycle")
        ? <LifecycleWorkspace key={lifecycleRoute.section} token={token} canAdmin section={lifecycleRoute.section} />
        : null
  } else if (selected === "attendance") {
    content = (
      <AttendanceWorkspace
        token={token}
        canAdmin={can("ATTENDANCE_ADMIN") && moduleWriteAllowed(license, "attendance")}
      />
    )
  } else if (selected === "governance") {
    content = (
      <GovernanceWorkspace
        token={token}
        canAdmin={can("DATA_GOVERNANCE_ADMIN") && moduleWriteAllowed(license, "governance")}
      />
    )
  } else if (selected === "accounts") {
    content = <AccountWorkspace token={token} currentUserId={user.id} />
  } else if (selected === "license") {
    content = <LicenseWorkspace token={token} onLicenseChanged={() => void loadLicense()} />
  } else if (selected === "dashboard") {
    content = <WorkbenchInbox key={user.id} token={token} onNavigate={navigate} visible={visibleWorkspaces.map(item=>item.key)}
      canLegacy={lifecycleAdmin && moduleWriteAllowed(license, "lifecycle")} />
  } else {
    content = <PendingWorkspace label={workspaces.find((item) => item.key === selected)?.label ?? "工作区"} />
  }

  // Requirement: D-108 — 被锁模块进入后显示授权说明面板，而不是空白页或假表单。
  const lockedModules = (selectedWorkspace?.licensedModules ?? []).filter((module) => isModuleLocked(module))
  const licenseNotice = lockedModules.length > 0
    ? (
      <LicenseBanner
        modules={lockedModules}
        state={license}
        onOpenLicense={can("*") ? () => navigate("license") : undefined}
      />
    )
    : null

  return (
    <Layout className="business-shell">
      <Sider width={210} theme="dark" breakpoint="lg" collapsedWidth={0}
        collapsed={navCollapsed} onCollapse={setNavCollapsed} onBreakpoint={setNarrow}
        trigger={<button type="button" className="workspace-nav-toggle" aria-label={navCollapsed ? "展开导航" : "收起导航"}
          aria-expanded={!navCollapsed}><PanelLeft size={18} aria-hidden="true" /></button>}>
        <div className="business-brand" aria-label="coreHR">
          <WorkspaceIcon name="brand" />
          <strong>coreHR</strong>
          <small>实验版</small>
        </div>
        <Menu
          theme="dark"
          mode="inline"
          inlineIndent={16}
          openKeys={[...openMenuKeys]}
          onOpenChange={setOpenMenuKeys}
          selectedKeys={[selected]}
          items={menuItems}
          onClick={({ key }) => {
            if (isWorkspaceKey(key)) navigate(key)
          }}
        />
        <div className="workspace-sider-user">
          {/* UI-ACCOUNT-20261203：账号菜单和提醒在导航底部各保留一个入口，点击头像本身不退出。 */}
          <Dropdown trigger={["click"]} placement="topLeft" open={accountOpen} onOpenChange={setAccountOpen}
            menu={{items:[{key:"logout",label:"退出登录",icon:<LogOut size={16} aria-hidden="true" />,disabled:signingOut}],
              onClick:()=>{setAccountOpen(false); void signOut()}}}>
            <Button type="text" className="workspace-account-button" aria-label={`账号菜单：${user.display_name || user.username}`}
              aria-haspopup="menu" aria-expanded={accountOpen} disabled={signingOut}>
              <span className="workspace-avatar" aria-hidden="true">{Array.from(user.display_name || user.username)[0]}</span>
              <span className="workspace-account-name"><strong>{user.display_name || user.username}</strong><small>{user.roles.join("、")}</small></span>
              <ChevronsUpDown size={14} aria-hidden="true" />
            </Button>
          </Dropdown>
          <MessageBell token={token} onOpenTasks={()=>{
            window.location.hash = "dashboard?view=tasks"
            if (narrow) setNavCollapsed(true)
          }} />
        </div>
      </Sider>
      <Layout>
        <Header className="business-header">
          <nav className="business-breadcrumb" aria-label="当前位置">
            {breadcrumbGroup && (
              <>
                <Typography.Text className="business-breadcrumb-group" type="secondary">{breadcrumbGroup}</Typography.Text>
                <Typography.Text type="secondary">/</Typography.Text>
              </>
            )}
            <Typography.Text strong>{selectedWorkspace?.label ?? "工作台"}</Typography.Text>
            {organizationDetailRoute && (
              <>
                <Typography.Text type="secondary">/</Typography.Text>
                <Typography.Text strong>部门详情</Typography.Text>
              </>
            )}
          </nav>
          {licenseLoaded && <LicenseBadge state={license} />}
        </Header>
        <Content className="business-content">
          {/* Requirement: D-108 — 内容区水印层：斜向重复、低透明度，且不拦截任何交互。 */}
          {licenseLoaded && (
            <div className="corehr-watermark" aria-hidden="true">
              {Array.from({ length: 24 }, (_, index) => (
                <span className="corehr-watermark-text" key={index}>
                  {bakedWatermarkText() || licenseWatermarkText(license)}
                </span>
              ))}
            </div>
          )}
          <div className="business-content-body">
            {licenseNotice}
            {content}
          </div>
        </Content>
      </Layout>
    </Layout>
  )
}
