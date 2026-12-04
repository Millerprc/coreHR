// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Alert, Tabs, Typography } from "antd"

import { ContractPanel } from "./ContractPanel"
import { HrEventPanel } from "./HrEventPanel"
import type { LifecycleSection } from "./api"


interface LifecycleWorkspaceProps {
  readonly token: string
  readonly canAdmin: boolean
  readonly section: LifecycleSection
}


const sections = {
  onboarding: ["入职管理", "查看预入职、到岗确认及撤回入职记录。"],
  confirmation: ["转正管理", "查看试用期转正、实习生转正式和外包转正式记录。"],
  movement: ["调动管理", "查看调动、借调、兼岗、结束任职及劳动关系更正记录。"],
  departure: ["离职管理", "查看离职与离职交接记录。交接独立办理。"],
  contracts: ["合同管理", "维护合同与协议，查看签订、续签及变更记录。"],
} as const

export function LifecycleWorkspace({ token, canAdmin, section }: LifecycleWorkspaceProps) {
  // 生命周期仅呈现业务台账；流程配置、通用待办在流程中心维护。
  const [title, description] = sections[section]
  const events = <HrEventPanel key={section} token={token} canAdmin={canAdmin} section={section} />
  return <section className="workspace-section" aria-labelledby="lifecycle-title">
    <div className="workspace-heading">
      <div>
        <Typography.Title id="lifecycle-title" level={2}>{title}</Typography.Title>
        <Typography.Paragraph type="secondary">{description}</Typography.Paragraph>
      </div>
    </div>
    {!canAdmin ? <Alert type="info" title="此业务台账仅对管理员开放。个人申请与待办请前往流程中心。" /> :
      section === "contracts" ? <Tabs key={section} className="lifecycle-tabs" items={[
        { key: "contracts", label: "合同与协议", children: <ContractPanel token={token} canAdmin /> },
        { key: "events", label: "合同事件", children: events },
      ]} /> : events}
  </section>
}
