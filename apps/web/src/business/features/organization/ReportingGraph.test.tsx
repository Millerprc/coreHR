// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen, within } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { ReportingGraph } from "./ReportingGraph"
import type { ReportingRelation } from "./reporting-api"
vi.mock("../workforce/PersonAvatar", () => ({ PersonAvatar: ({ name }: { name: string }) => <span aria-label={`${name}头像`} /> }))
const edge = (a: string, b: string, relationType: "direct" | "dotted" = "direct"): ReportingRelation => ({
  status: "active",
  id: `${a}-${b}`, managerPersonId: a, subordinatePersonId: b, managerName: a, subordinateName: b,
  relationType, effectiveFrom: "2026-01-01", effectiveTo: null, managerEmployeeNumber: "000001", managerJobName: "专家",
})
describe("REPORTING-GRAPH-A-20261201", () => {
  it("REPORTING-SEARCH-PATH-20261201 filters to both upstream chains and clear restores branches", async () => {
    render(<ReportingGraph token="synthetic" relations={[
      edge("马云", "蔡崇信"), edge("蔡崇信", "蒋方"), edge("蒋方", "石旻", "dotted"),
      edge("蔡崇信", "蒋凡"), edge("蒋凡", "吴泽明"), edge("吴泽明", "石旻"),
      edge("蔡崇信", "其他分支"), edge("石旻", "下属"),
    ]} />)
    fireEvent.click(screen.getByRole("button", { name: "展开全部" }))
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "查找图中人员" }))
    fireEvent.click(await screen.findByText("石旻 · 000001", { selector: ".ant-select-item-option-content" }))
    expect(screen.queryByRole("button", { name: /其他分支，.*查看汇报摘要/ })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /下属，.*查看汇报摘要/ })).not.toBeInTheDocument()
    expect(screen.getByText("共 6 人 · 6 条关系")).toBeInTheDocument()
    const lines = screen.getByLabelText("汇报关系连线")
    expect(lines.querySelectorAll("path[marker-end]")).toHaveLength(6)
    expect(lines.querySelectorAll("path[stroke-dasharray]")).toHaveLength(1)
    // Opening an ancestor's summary must not change the search target or graph scope.
    fireEvent.click(screen.getByRole("button", { name: /蒋方，.*查看汇报摘要/ }))
    expect(screen.getByText("共 6 人 · 6 条关系")).toBeInTheDocument()
    fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: /关\s*闭/ }))
    fireEvent.click(screen.getByRole("button", { name: "清除搜索" }))
    expect(screen.getByRole("button", { name: /其他分支，.*查看汇报摘要/ })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: /下属，.*查看汇报摘要/ })).toBeInTheDocument()
  })
  it("routes simultaneous direct and dotted edges separately", () => {
    render(<ReportingGraph token="synthetic" relations={[edge("甲", "乙"), edge("甲", "乙", "dotted")]} />)
    const paths = screen.getByLabelText("汇报关系连线").querySelectorAll("path[marker-end]")
    expect(paths).toHaveLength(2)
    expect(paths[0].getAttribute("d")).not.toBe(paths[1].getAttribute("d"))
  })
  it("does not let a hidden wide rank shrink the visible canvas", () => {
    render(<ReportingGraph token="synthetic" relations={[edge("甲", "乙"), edge("乙", "丙"), ...Array.from({ length: 30 }, (_, i) => edge("丙", `下属${i}`))]} />)
    expect(screen.getByLabelText("汇报关系连线")).toHaveAttribute("width", "340")
    fireEvent.click(screen.getByRole("button", { name: "展开全部" }))
    expect(screen.getByLabelText("汇报关系连线")).toHaveAttribute("width", "7880")
  })
  it("uses unique keyboard buttons, arrow edges, and same-page relationship summary", () => {
    render(<ReportingGraph token="synthetic" relations={[edge("甲", "丙"), edge("乙", "丙"), edge("丙", "甲", "dotted")]} />)
    expect(screen.getAllByRole("button", { name: /丙，.*查看汇报摘要/ })).toHaveLength(1)
    const svg = screen.getByLabelText("汇报关系连线")
    expect(svg.querySelectorAll("path[marker-end]")).toHaveLength(3)
    expect(svg.querySelectorAll("path[stroke-dasharray]")).toHaveLength(1)
    fireEvent.click(screen.getByRole("button", { name: /丙，.*查看汇报摘要/ }))
    const modal = screen.getByRole("dialog")
    expect(within(modal).getByText("上级：甲")).toBeInTheDocument()
    expect(within(modal).getByText("上级：乙")).toBeInTheDocument()
    expect(within(modal).getByText("下级：甲")).toBeInTheDocument()
  })
  it("defaults to root plus two levels and can expand or zoom without changing data", () => {
    render(<ReportingGraph token="synthetic" relations={[edge("甲", "乙"), edge("乙", "丙"), edge("丙", "丁")]} />)
    expect(screen.getByRole("button", { name: /丙，.*查看汇报摘要/ })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: /丁，.*查看汇报摘要/ })).not.toBeInTheDocument()
    expect(screen.getByText(/已隐藏 1 人/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "展开全部" }))
    expect(screen.getByRole("button", { name: /丁，.*查看汇报摘要/ })).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "缩小关系图" }))
    expect(screen.getByText("90%")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "展开2层" }))
    expect(screen.queryByRole("button", { name: /丁，.*查看汇报摘要/ })).not.toBeInTheDocument()
  })
  it("shows unknown metadata as dash, not invented job or employee numbers", () => {
    render(<ReportingGraph token="synthetic" relations={[{ ...edge("甲", "乙"), managerJobName: null, managerEmployeeNumber: null }]} />)
    expect(screen.getByRole("button", { name: "甲，—，部门—，工号—，查看汇报摘要" })).toBeInTheDocument()
  })
  it("REPORTING-DEPARTMENT-20261201 shows primary department on cards and summary", () => {
    render(<ReportingGraph token="synthetic" relations={[{ ...edge("甲", "乙"), managerOrganizationName: "产品部", subordinateOrganizationName: "研发部" }]} />)
    const card = screen.getByRole("button", { name: /甲，.*部门产品部/ })
    expect(within(card).getByText("部门：产品部")).toBeInTheDocument()
    expect(card).toHaveStyle({ height: "116px" })
    fireEvent.click(card)
    expect(within(screen.getByRole("dialog")).getByText("部门：产品部")).toBeInTheDocument()
  })

  it("searching a hidden person expands the graph and highlights that unique card", async () => {
    render(<ReportingGraph token="synthetic" relations={[edge("甲", "乙"), edge("乙", "丙"), edge("丙", "丁")]} />)
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "查找图中人员" }))
    fireEvent.click(await screen.findByText("丁 · —", { selector: ".ant-select-item-option-content" }))
    expect(screen.getByRole("button", { name: "丁，—，部门—，工号—，查看汇报摘要" })).toHaveClass("is-selected")
    expect(screen.queryByText(/已隐藏 1 人/)).not.toBeInTheDocument()
  })
})
