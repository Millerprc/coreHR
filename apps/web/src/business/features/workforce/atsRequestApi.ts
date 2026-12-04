// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// ATS-REQUEST-20261202: 旧招聘需求保留原接口，新需求只允许通过绑定的审批流程发布。
import { apiRequest } from "../../client"
import { getBatches } from "./campusBatches"
import type { Version } from "../bpms/api"
import type { HeadcountResult, OrganizationOption, Page, RecruitmentRequest, RequestContact } from "./types"

const base = "/api/v1/lifecycle/ats-recruitment-requests"
// 局域网 HTTP 也能打开审批表单；同一次点击重试仍复用同一 UUID。
export function approvalKey() {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID()
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6]=(bytes[6]&15)|64
  bytes[8]=(bytes[8]&63)|128
  const hex=Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("")
  return [hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join("-")
}
export const atsRequestApi = {
  contacts:(token:string,q:string)=>apiRequest<{items:RequestContact[]}>(
    "/api/v1/lifecycle/ats-options/persons?"+new URLSearchParams({q,limit:"20"}),token),
  locations:(token:string)=>apiRequest<{items:{code:string;name:string;is_active:boolean}[]}>("/api/v1/ats/dictionaries/WORK_LOCATION/items",token),
  // 招聘管理员仅取有效主数据的编号、名称；编制只读取该需求的聚合参考。
  directory: async(token:string,kind:"organizations"|"jobs",effectiveAt?:string)=>{
    const all:OrganizationOption[]=[]
    for(let offset=0;;offset+=200){
      const params=new URLSearchParams({limit:"200",offset:String(offset)})
      if(effectiveAt)params.set("effective_at",effectiveAt)
      const page=await apiRequest<Page<OrganizationOption>>(`/api/v1/lifecycle/ats-options/${kind}?${params}`,token)
      all.push(...page.items)
      if(!page.items.length || all.length>=page.total)return all
    }
  },
  headcount:(token:string,id:string)=>apiRequest<HeadcountResult>(`${base}/${id}/headcount-reference`,token),
  types: (token: string) => apiRequest<{items: {code: string; name: string; is_active: boolean}[]}>("/api/v1/ats/dictionaries/RECRUITMENT_TYPE/items", token),
  batches: getBatches,
  versions: async (token: string) => {
    const items: Version[] = []
    for (let offset = 0; ; offset += 100) {
      const page = await apiRequest<{items: Version[]}>(`/api/v1/bpms/versions?adapter=recruitment_request&status=published&limit=100&offset=${offset}`, token)
      items.push(...page.items)
      if (page.items.length < 100) return items
    }
  },
  requests: (token: string, offset: number, limit: number) => apiRequest<Page<RecruitmentRequest>>(
    `/api/v1/lifecycle/recruitment-requests?limit=${limit}&offset=${offset}`,token),
  save: (token: string, id: string | undefined, body: unknown, revision?: number) => apiRequest<RecruitmentRequest>(id ? base + "/" + id + (revision === undefined ? "" : "?expected_revision="+revision) : base, token, { method: id ? "PUT" : "POST", body }),
  approvalVersion: (token:string,id:string) => apiRequest<Version>(`/api/v1/bpms/recruitment-requests/${id}/approval-version`,token),
  change: (token:string,id:string,body:unknown) => apiRequest<{id:string}>(`/api/v1/bpms/recruitment-requests/${id}/changes`,token,{method:"POST",body}),
  submit: (token: string, id: string, body: unknown) => apiRequest<{id: string}>(`/api/v1/bpms/recruitment-requests/${id}/submit`, token, { method: "POST", body }),
  publish: (token: string, id: string) => apiRequest<RecruitmentRequest>(base + "/" + id + "/publish", token, { method: "POST" }),
}
