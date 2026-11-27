// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, expect, it, vi } from "vitest"
import { PositionBasicData } from "./PositionBasicData"
import { positionApi } from "./position-api"

afterEach(() => vi.restoreAllMocks())
it("edits an unused code without asking a reason or creating another version", async () => {
  const item = { id: "dimension", code: "EXPERT", name: "专家", dimension_type: "DUTY" as const, version: 1, parent_dimension_id: null, parent_dimension_type: null, parent_dimension_code: null, effective_from: "2020-01-01", effective_to: null, sort_order: 0, status: "active", notes: null, edit_token: "token" }
  vi.spyOn(positionApi, "dimensions").mockResolvedValue({ items: [item], total: 1, limit: 200, offset: 0 })
  const edit = vi.spyOn(positionApi, "editDimension").mockResolvedValue(item)
  render(<PositionBasicData token="synthetic" canAdmin />)
  fireEvent.click(await screen.findByRole("button", { name: "编辑" }))
  expect(screen.queryByLabelText("变更原因")).not.toBeInTheDocument()
  expect(screen.getByLabelText("生效日期")).toBeDisabled()
  fireEvent.change(screen.getByLabelText("编号"), { target: { value: "SPECIALIST" } })
  await waitFor(() => expect(screen.getByRole("button", { name: /保\s*存/ })).toBeEnabled())
  fireEvent.click(screen.getByRole("button", { name: /保\s*存/ }))
  await waitFor(() => expect(edit).toHaveBeenCalled())
  expect(edit.mock.calls[0][2]).toMatchObject({ code: "SPECIALIST", target_version: 1, edit_token: "token" })
  expect(edit.mock.calls[0][2]).not.toHaveProperty("change_reason")
})
