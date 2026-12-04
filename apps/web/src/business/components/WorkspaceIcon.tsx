// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import {
  Boxes, Building2, CalendarCheck, ClipboardList, Database,
  House, KeyRound, ScrollText, ShieldCheck, Users,
  Workflow, type LucideIcon,
} from "lucide-react"
import type { WorkspaceKey } from "../navigation"

// UI-NAV-20261203：管理端各模块使用同一组 Pencil 线性图标；纯装饰，不重复朗读菜单名。
type IconKey = WorkspaceKey | "brand" | `${"organization" | "people" | "recruitment" | "lifecycle"}-management`
const icons: Partial<Record<IconKey, LucideIcon>> = {
  brand: Boxes, dashboard: House, "organization-management": Building2,
  "people-management": Users, "recruitment-management": Building2,
  bpms: Workflow, "lifecycle-management": ClipboardList, attendance: CalendarCheck,
  governance: Database, accounts: KeyRound, audit: ScrollText, license: ShieldCheck,
}

export function WorkspaceIcon({ name }: { readonly name: IconKey }) {
  const Icon = icons[name]
  if (!Icon) return null
  return <Icon className="workspace-nav-icon" aria-hidden="true" size={name === "brand" ? 24 : 17} strokeWidth={1.7} />
}
