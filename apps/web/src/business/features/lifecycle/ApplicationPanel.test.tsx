// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { ApplicationPanel } from "./ApplicationPanel"


const page = (items: readonly unknown[]) => ({ items, total: items.length, limit: 200, offset: 0 })


describe("ApplicationPanel", () => {
  beforeEach(() => vi.restoreAllMocks())

  it.each([["interview","面试管理","面试失败"],["offer","Offer 管理","拒绝 Offer"]] as const)(
    "serves a focused %s workspace without cross-stage registration", async (status,title,action) => {
      const fetchMock = vi.fn(async (url: RequestInfo | URL,init?: RequestInit) => {
        if(init?.method==="PATCH")return Response.json({})
        return Response.json({items:[{id:"synthetic",candidate_name:"演示",applied_at:"2026-12-03T03:00:00Z",status}],
          total:1,limit:10,offset:0,stage_counts:{[status]:1,all:1}})
      })
      vi.stubGlobal("fetch",fetchMock)
      render(<ApplicationPanel token="demo" canAdmin workspaceStage={status}/>)
      expect(await screen.findByRole("heading",{name:title})).toBeInTheDocument()
      fireEvent.click(await screen.findByRole("button",{name:"查看详情"}))
      expect(fetchMock.mock.calls[0][0]).toContain("stage_group="+status)
      expect(screen.queryByRole("group",{name:"按应聘环节筛选"})).not.toBeInTheDocument()
      expect(screen.queryByRole("button",{name:"登记应聘"})).not.toBeInTheDocument()
      fireEvent.click(screen.getByRole("button",{name:action}))
      await waitFor(()=>expect(fetchMock.mock.calls.some(([,init])=>init?.method==="PATCH" &&
        JSON.parse(String(init.body)).status===(status==="offer"?"offer_declined":"rejected"))).toBe(true))
    })

  it("filters and pages by submitted records while keeping global counts and Shanghai time", async () => {
    const counts = {all:22, active:19, screening:0, interview:2, offer:0, hired:0, ended:1}
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = new URL(String(input), "http://localhost")
      const group = url.searchParams.get("stage_group") as keyof typeof counts
      const row = {id:"synthetic", candidate_name:"合成人员",job_title:"合成职位",organization_name:"合成部门",
        status:group==="ended"?"withdrawn":"active",paused:group!=="ended",attempt_no:2,applied_at:"2026-12-02T17:20:00Z"}
      return Response.json({items:[row],total:counts[group],stage_counts:counts,limit:10,offset:Number(url.searchParams.get("offset"))})
    })
    vi.stubGlobal("fetch", fetchMock)
    render(<ApplicationPanel token="test" canAdmin={false}/>)
    expect(await screen.findByText("合成职位")).toBeInTheDocument()
    const resumeLink=screen.getByRole("link",{name:"合成人员"})
    expect(resumeLink).toHaveAttribute("href","#resume-screening/synthetic")
    expect(resumeLink).toHaveAttribute("target","_blank")
    expect(resumeLink).toHaveAttribute("rel","opener")
    expect(screen.getByText("2026-12-03 01:20")).toBeInTheDocument()
    expect(screen.getByText("暂停推进")).toBeInTheDocument()
    expect(screen.getByText("第 2 次")).toBeInTheDocument()
    fireEvent.click(screen.getByTitle("2"))
    await waitFor(()=>expect(fetchMock.mock.calls.some(([url])=>String(url).includes("offset=10"))).toBe(true))
    fireEvent.click(screen.getByRole("button",{name:/已结束.*1/}))
    expect(await screen.findByText("已撤回")).toBeInTheDocument()
    expect(fetchMock.mock.lastCall?.[0]).toContain("stage_group=ended&limit=10&offset=0")
    expect(screen.getByRole("button",{name:/全部.*22/})).toHaveAttribute("aria-pressed","false")
    expect(screen.queryByRole("button",{name:"登记应聘"})).not.toBeInTheDocument()
  })

  it("confirms an offer through the pending-start hire command", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input)
      if (path.includes("/lifecycle/candidates?")) return Response.json(page([{
        id: "candidate-1",
        candidate_number: "C000000001",
        display_name: "Synthetic candidate",
        contact_payload: {},
        status: "active",
        linked_person_id: null,
        created_at: "2026-08-09T00:00:00Z",
        updated_at: "2026-08-09T00:00:00Z",
      }]))
      if (path.includes("/lifecycle/applications?")) return Response.json(page([{
        id: "application-1",
        is_legacy_request:true, candidate_name:"Synthetic candidate", job_title:"测试职位",
        organization_name:"测试部门", applied_at:"2026-12-02T17:20:00Z", attempt_no:1,
        candidate_id: "candidate-1",
        recruitment_request_id: "request-1",
        status: "offer",
        current_stage: "offer",
        offer_payload: {},
      }]))
      if (path.includes("/lifecycle/recruitment-requests?")) return Response.json(page([{
        id: "request-1",
        request_number: "R000000001",
        organization_id: "organization-1",
        job_id: "job-1",
        requested_count: 1,
        target_month: "2026-09-01",
        status: "submitted",
        reason: "Synthetic request",
        workflow_instance_id: null,
      }]))
      if (path.includes("/workforce/legal-entities?")) return Response.json(page([{
        id: "legal-1",
        code: "LE-SYN",
        name: "Synthetic legal entity",
        country_code: "CN",
        status: "active",
        effective_from: "2026-01-01",
        effective_to: null,
      }]))
      if (path.includes("/workforce/persons?")) return Response.json(page([]))
      if (path.endsWith("/lifecycle/applications/application-1/hire") && init?.method === "POST") {
        return Response.json({
          id: "conversion-1",
          application_id: "application-1",
          candidate_id: "candidate-1",
          person_id: "person-1",
          employment_id: "employment-1",
          assignment_id: "assignment-1",
          idempotency_key: "00000000-0000-4000-8000-000000000001",
          planned_start_date: "2026-09-01",
          employee_type_code: "REGULAR",
          converted_by: "admin-1",
          converted_at: "2026-08-09T00:00:00Z",
          created_at: "2026-08-09T00:00:00Z",
          updated_at: "2026-08-09T00:00:00Z",
        }, { status: 201 })
      }
      return Response.json({}, { status: 404 })
    })
    vi.stubGlobal("fetch", fetchMock)

    render(<ApplicationPanel token="synthetic-token" canAdmin />)

    fireEvent.click(await screen.findByRole("button", { name: "查看详情" }))
    fireEvent.click(await screen.findByRole("button", { name: "确认录用" }))
    const dialog = await screen.findByRole("dialog", { name: "确认录用并创建待入职档案" })
    fireEvent.change(within(dialog).getByLabelText("计划入职日期"), {
      target: { value: "2026-09-01" },
    })
    fireEvent.change(within(dialog).getByLabelText("证件号码"), {
      target: { value: "SYN-HIRE-UI-0001" },
    })
    fireEvent.change(within(dialog).getByLabelText("录用原因"), {
      target: { value: "Synthetic accepted offer" },
    })
    fireEvent.click(within(dialog).getByRole("button", { name: "确认录用" }))

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/lifecycle/applications/application-1/hire",
        expect.objectContaining({ method: "POST" }),
      )
    })
    const hireCall = fetchMock.mock.calls.find(([input, init]) => (
      String(input).endsWith("/lifecycle/applications/application-1/hire")
      && init?.method === "POST"
    ))
    const body = JSON.parse(String(hireCall?.[1]?.body)) as Record<string, unknown>
    expect(body).toMatchObject({
      planned_start_date: "2026-09-01",
      employee_type_code: "REGULAR",
      contract_legal_entity_id: "legal-1",
      primary_document_type_code: "NATIONAL_ID",
      primary_document_number: "SYN-HIRE-UI-0001",
      primary_document_issuing_country_code: "CN",
      reason: "Synthetic accepted offer",
    })
    expect(body.idempotency_key).toMatch(/^[0-9a-f-]{36}$/)
  }, 45_000)
})
