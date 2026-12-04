// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { render, screen } from "@testing-library/react"
import { expect, it } from "vitest"
import { emptyDefinition } from "./designer"
import { BusinessEffectStatus } from "./BusinessEffectStatus"
import type { Submission } from "./api"

const detail: Submission = {id:"s",version_id:"v",definition:{...emptyDefinition(),adapter:"contract_signing"},values:{},value_labels:{},status:"completed",current_node:null,tasks:[],business_status:"scheduled",signature_status:"simulated_signed"}
it("distinguishes signed simulation from business effectiveness",()=>{
  render(<BusinessEffectStatus detail={{...detail,business_effective_date:"2027-01-01"}}/>)
  expect(screen.getByText("业务：待生效")).toBeInTheDocument()
  expect(screen.getByText("已完成模拟签署（非真实电子签）")).toBeInTheDocument()
  expect(screen.getByText("生效日期：2027-01-01")).toBeInTheDocument()
})
it("does not render a date removed by field policy",()=>{
  render(<BusinessEffectStatus detail={detail}/>)
  expect(screen.queryByText(/生效日期：/)).not.toBeInTheDocument()
})
it("向办理人展示招聘变更原因，不补出未返回的批次",()=>{
  render(<BusinessEffectStatus detail={{...detail,definition:{...detail.definition,adapter:"recruitment_request"},recruitment_change:{change_reason:"提前开放投递",target_month:"2027-01-01"}}}/>)
  expect(screen.getByText("变更原因：提前开放投递")).toBeInTheDocument()
  expect(screen.getByText("拟用目标月份：2027-01")).toBeInTheDocument()
  expect(screen.queryByText(/拟用校招批次/)).not.toBeInTheDocument()
  expect(screen.queryByText(/拟用上级领导|拟用 HRG/)).not.toBeInTheDocument()
})
it("仅显示服务端授权返回的联系人，区分清空与不展示",()=>{
  render(<BusinessEffectStatus detail={{...detail,definition:{...detail.definition,adapter:"recruitment_request"},
    recruitment_change:{change_reason:"人员调整",leader_person_names:["合成甲","合成乙"],hrg_person_names:[]}}}/>)
  expect(screen.getByText("拟用上级领导：合成甲、合成乙")).toBeInTheDocument()
  expect(screen.getByText("拟用 HRG：未设置")).toBeInTheDocument()
})
