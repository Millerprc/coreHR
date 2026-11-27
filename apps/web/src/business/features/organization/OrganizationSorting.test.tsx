// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, expect, it, vi } from "vitest"
import { organizationApi } from "./api"
import { OrganizationWorkspace } from "./OrganizationWorkspace"
import type { Organization } from "./types"

vi.mock("./OrganizationTree", () => ({ OrganizationTree: ({ onReorder }: { onReorder?: (parent: string, ids: string[]) => void }) =>
  <button disabled={!onReorder} onClick={() => onReorder?.("root", ["b", "a"])}>模拟同级拖放</button> }))
vi.mock("./OrganizationRelationsTabs", () => ({ OrganizationRelationsTabs: () => null }))
afterEach(() => vi.restoreAllMocks())

async function setup() {
  const tree = vi.spyOn(organizationApi, "tree").mockResolvedValue([{ id: "root", code: "ROOT", name: "根", status: "active", organization_type_code: "GROUP", children: [] }])
  vi.spyOn(organizationApi, "types").mockResolvedValue([])
  vi.spyOn(organizationApi, "organization").mockResolvedValue({ id: "root", name: "根", version: 1, planned_events: [] } as unknown as Organization)
  const save = vi.spyOn(organizationApi, "reorderSiblings").mockResolvedValue({})
  render(<OrganizationWorkspace token="synthetic-token" canAdmin />)
  fireEvent.click(await screen.findByRole("tab", { name: "组织架构树" }))
  await screen.findByRole("button", { name: "模拟同级拖放" })
  return { tree, save }
}

it("persists sibling order without reason or effective date then reloads the shared tree", async () => {
  const { tree, save } = await setup()
  fireEvent.click(screen.getByRole("button", { name: "模拟同级拖放" }))
  await screen.findByText("部门排序已保存")
  expect(save).toHaveBeenCalledExactlyOnceWith("synthetic-token", "root", ["b", "a"])
  await waitFor(() => expect(tree).toHaveBeenCalledTimes(2))
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
})

it("keeps the existing tree and reports a failed ordering write", async () => {
  const { tree, save } = await setup()
  save.mockRejectedValue(new Error("兄弟部门已变化，请刷新后重试"))
  fireEvent.click(screen.getByRole("button", { name: "模拟同级拖放" }))
  await screen.findByText("兄弟部门已变化，请刷新后重试")
  expect(tree).toHaveBeenCalledTimes(1)
  expect(screen.queryByText("部门排序已保存")).not.toBeInTheDocument()
})
