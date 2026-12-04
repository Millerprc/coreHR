// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { apiRequest } from "../../client"
import { businessDate } from "../../../shared/businessDate"
import type { RecruitmentRequest } from "./types"

export const batchUrl="/api/v1/ats/campus-batches"
export const seasonLabels={spring:"春招",autumn:"秋招",demo:"演示",legacy:"历史批次"}
export const employmentLabels={intern:"实习",regular:"正式",unspecified:"未指定"}
export const batchLabels={active:"生效中",upcoming:"未开始",expired:"已到期",disabled:"已停用",unconfigured:"未配置有效期"}
export interface CampusBatch {
  code:string; name:string; season:keyof typeof seasonLabels; employment_type:keyof typeof employmentLabels
  valid_from:string|null; valid_to:string|null; is_active:boolean; status:keyof typeof batchLabels; etag:string
}
export const getBatches=(token:string)=>apiRequest<{items:CampusBatch[]}>(batchUrl,token)

// ATS-CAMPUS：流程的「已发布」不因跨日被改写；候选人能否投递按职位与批次有效期的交集展示。
export function campusVisibility(row:RecruitmentRequest,batches:CampusBatch[]|null,today=businessDate()) {
  if(row.recruitment_type_code!=="CAMPUS" || row.status!=="published")return null
  if(!batches)return "批次状态未读取"
  const batch=batches.find(x=>x.code===row.campus_batch_code)
  if(!batch)return "不可投递：批次未配置"
  if(batch.status!=="active")return "不可投递：批次"+batchLabels[batch.status]
  if(!row.valid_from||!row.valid_to)return "不可投递：职位有效期未配置"
  if(today<row.valid_from)return "不可投递：职位未开始"
  if(today>row.valid_to)return "不可投递：职位已到期"
  return "在有效期内"
}
