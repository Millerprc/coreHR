// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Alert, Space, Tag } from "antd"
import type { Submission } from "./api"

// BPMS-SCENARIOS-20261201: approval, simulated signing and dated business effects are distinct.
export function BusinessEffectStatus({ detail }: { detail: Submission }) {
  const labels: Record<string,string> = {pending_approval:"待审批",ready:"待执行",scheduled:"待生效",completed:"已生效",failed:"执行失败",rejected:"已驳回"}
  const contract = ["contract_signing","contract_renewal"].includes(detail.definition.adapter)
  // 已发布需求再审批：让办理人区分变更原因与原单的用人原因，仅展示服务端允许的补充信息。
  const change = detail.recruitment_change
  return <Space orientation="vertical" style={{marginBottom:16}}>
    {change && <Alert type="info" title="已发布招聘需求变更" description={<>
      <div>变更原因：{change.change_reason}</div>
      {change.work_location_names && <div>拟用工作地：{change.work_location_names.join("、") || "未指定"}</div>}
      {/* ATS-CONTACT-20261203：省略字段代表没有可见变更；空数组才表示明确清空。 */}
      {change.leader_person_names && <div>拟用上级领导：{change.leader_person_names.join("、") || "未设置"}</div>}
      {change.hrg_person_names && <div>拟用 HRG：{change.hrg_person_names.join("、") || "未设置"}</div>}
      {change.campus_batch_code && <div>拟用校招批次：{change.campus_batch_code}</div>}
      {change.target_month && <div>拟用目标月份：{change.target_month.slice(0,7)}</div>}
    </>}/>}
    {detail.business_status && <Space><Tag>业务：{labels[detail.business_status] ?? detail.business_status}</Tag>{detail.business_effective_date && <span>生效日期：{detail.business_effective_date}</span>}</Space>}
    {contract && <Alert type="warning" title={detail.signature_status==="simulated_signed"?"已完成模拟签署（非真实电子签）":"尚未完成模拟签署"} description="模拟签署只用于本项目流程验证，不代表真实电子签署。业务是否生效请查看业务状态。"/>}
  </Space>
}
