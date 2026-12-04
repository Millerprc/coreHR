// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { PositionWorkspace } from "./PositionWorkspace"
import { PositionBasicData } from "./PositionBasicData"
import { positionApi } from "./position-api"
import { allDimensions, validateRanges } from "./position-data"
import { parseCsv, PositionDataImport } from "./PositionDataImport"
import * as client from "../../client"
import type { PositionDimension } from "./position-api"

vi.mock("./position-api", () => ({
  positionApi: {
    positions: vi.fn(),
    dimensions: vi.fn(),
    createPosition: vi.fn(),
    createPositionVersion: vi.fn(),
    editPosition: vi.fn(),
  },
}))
const ds: PositionDimension[] = [
  ["FAMILY", "GROUP", "集团", null, null, 0],
  ["CATEGORY", "PRODUCT", "产品", "FAMILY", "GROUP", 0],
  ["SUBCATEGORY", "PLATFORM", "平台型", "CATEGORY", "PRODUCT", 0],
  ["DUTY", "EXPERT", "专家", null, null, 0],
  ["LEVEL", "P7", "P7", null, null, 7],
  ["LEVEL", "P8", "P8", null, null, 8],
  ["GRADE", "LOW", "低", null, null, 1],
  ["GRADE", "MID", "中", null, null, 2],
  ["GRADE", "HIGH", "高", null, null, 3],
].map(([type, code, name, pt, pc, sort]) => ({
  id: String(code),
  dimension_type: type as PositionDimension["dimension_type"],
  code: String(code),
  name: String(name),
  parent_dimension_id: pc as string | null,
  parent_dimension_type: pt as PositionDimension["dimension_type"] | null,
  parent_dimension_code: pc as string | null,
  sort_order: Number(sort),
  status: "active",
  effective_from: "2026-01-01",
  effective_to: null,
  version: 1,
  notes: null,
}))
const ranges = [
  { level_code: "P7", grade_min_code: "MID", grade_max_code: "HIGH" },
  { level_code: "P8", grade_min_code: "LOW", grade_max_code: "MID" },
]
beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(positionApi.dimensions).mockResolvedValue({
    items: ds,
    total: ds.length,
    limit: 500,
    offset: 0,
  })
  vi.mocked(positionApi.positions).mockResolvedValue({
    items: [
      {
        id: "1",
        edit_token: "snapshot",
        code: "HRIS",
        name: "HRIS专家",
        duty_code: "EXPERT",
        subclass_code: "PLATFORM",
        grade_ranges: ranges,
        level_code: "P7",
        grade_code: "MID",
        class_code: "",
        sequence_code: "",
        status: "active",
        effective_from: "2026-01-01",
        effective_to: null,
        version: 1,
        source_job_id: null,
        notes: null,
        attributes: {},
      },
    ],
    total: 1,
    offset: 0,
    limit: 20,
  })
})
describe("职位资料拆分", () => {
  it("directly edits an unused position code without a change reason", async () => {
    vi.mocked(positionApi.editPosition).mockResolvedValue({} as never)
    render(<PositionWorkspace token="test" canAdmin />)
    fireEvent.click(await screen.findByRole("button", { name: "HRIS专家" }))
    fireEvent.click(screen.getByRole("button", { name: /编\s*辑/ }))
    expect(screen.queryByLabelText("变更原因")).not.toBeInTheDocument()
    expect(screen.getByLabelText("生效日期")).toBeDisabled()
    fireEvent.change(screen.getByLabelText("职位编号"), { target: { value: "HRIS_NEW" } })
    await waitFor(() => expect(screen.getByRole("button", { name: /保\s*存/ })).toBeEnabled())
    fireEvent.click(screen.getByRole("button", { name: /保\s*存/ }))
    await waitFor(() => expect(positionApi.editPosition).toHaveBeenCalledWith("test", "1", expect.objectContaining({ code: "HRIS_NEW", edit_token: "snapshot", target_version: 1, level_code: "P7", grade_ranges: ranges })))
    expect(vi.mocked(positionApi.editPosition).mock.calls[0][2]).not.toHaveProperty("change_reason")
    expect(positionApi.createPositionVersion).not.toHaveBeenCalled()
  })
  it("shows combined ranges and classification with no independent sequence", async () => {
    render(<PositionWorkspace token="test" canAdmin />)
    expect(
      await screen.findByText("P7（中～高）、P8（低～中）"),
    ).toBeInTheDocument()
    expect(screen.getByText("集团 / 产品 / 平台型")).toBeInTheDocument()
    expect(
      screen.queryByRole("tab", { name: "职务维度" }),
    ).not.toBeInTheDocument()
  })
  it("edits within the same detail drawer and cancel restores view", async () => {
    render(<PositionWorkspace token="test" canAdmin />)
    fireEvent.click(await screen.findByRole("button", { name: "HRIS专家" }))
    fireEvent.click(screen.getByRole("button", { name: "新增版本" }))
    await waitFor(() => expect(screen.getAllByRole("dialog")).toHaveLength(1))
    expect(screen.getAllByRole("button", { name: "移除区间" })).toHaveLength(2)
    fireEvent.click(screen.getByRole("button", { name: /取\s*消/ }))
    expect(screen.getByRole("button", { name: "新增版本" })).toBeInTheDocument()
  })
  it("rejects reversed and overlapping intervals", () => {
    expect(validateRanges(ranges, ds)).toBeNull()
    expect(
      validateRanges(
        [{ level_code: "P7", grade_min_code: "HIGH", grade_max_code: "LOW" }],
        ds,
      ),
    ).toContain("下限")
    expect(validateRanges([ranges[0], ranges[0]], ds)).toContain("重叠")
  })
  it("retains edited values after failed save and submits both ranges together", async () => {
    vi.mocked(positionApi.createPositionVersion).mockRejectedValue(
      new Error("保存冲突"),
    )
    render(<PositionWorkspace token="test" canAdmin />)
    fireEvent.click(await screen.findByRole("button", { name: "HRIS专家" }))
    fireEvent.click(screen.getByRole("button", { name: "新增版本" }))
    fireEvent.change(screen.getByLabelText("职位名称"), {
      target: { value: "HRIS高级专家" },
    })
    fireEvent.change(screen.getByLabelText("变更原因"), {
      target: { value: "测试调整" },
    })
    fireEvent.change(screen.getByLabelText("失效日期"), {
      target: { value: "2099-12-31" },
    })
    fireEvent.change(screen.getByLabelText("失效日期"), {
      target: { value: "" },
    })
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: /保\s*存/ }),
      ).not.toBeDisabled(),
    )
    fireEvent.click(screen.getByRole("button", { name: /保\s*存/ }))
    expect(await screen.findByText("保存冲突")).toBeInTheDocument()
    expect(screen.getByLabelText("职位名称")).toHaveValue("HRIS高级专家")
    expect(positionApi.createPositionVersion).toHaveBeenCalledWith(
      "test",
      "1",
      expect.objectContaining({
        duty_code: "EXPERT",
        subclass_code: "PLATFORM",
        grade_ranges: ranges,
        effective_to: undefined,
      }),
    )
  })
  it("paginates all reference data", async () => {
    vi.mocked(positionApi.dimensions)
      .mockResolvedValueOnce({
        items: ds.slice(0, 2),
        total: ds.length,
        offset: 0,
        limit: 2,
      })
      .mockResolvedValueOnce({
        items: ds.slice(2),
        total: ds.length,
        offset: 2,
        limit: 500,
      })
    expect(await allDimensions("x", "2026-01-01")).toHaveLength(ds.length)
    expect(positionApi.dimensions).toHaveBeenLastCalledWith(
      "x",
      expect.objectContaining({ offset: 2 }),
    )
  })
  it("has six independently maintained tabs without legacy classes", async () => {
    render(<PositionBasicData token="test" canAdmin />)
    expect(screen.getAllByRole("tab")).toHaveLength(6)
    fireEvent.click(screen.getByRole("tab", { name: "职位类（序列）" }))
    fireEvent.click(screen.getByRole("button", { name: "新增职位类（序列）" }))
    expect(screen.getByText("上级职位族")).toBeInTheDocument()
    expect(screen.queryByText("维度类型")).not.toBeInTheDocument()
  })
  it("reads quoted JSON and multiline notes in CSV", () => {
    const rows = parseCsv(
      'code,grade_ranges,notes\r\nHRIS,"[{""level_code"":""P7""}]","a\nb"',
    )
    expect(JSON.parse(rows[0].grade_ranges)[0].level_code).toBe("P7")
    expect(rows[0].notes).toBe("a\nb")
    expect(() => parseCsv('a,b\n"x')).toThrow("引号")
    expect(() => parseCsv("code, code\nx,y")).toThrow("重复")
    expect(() => parseCsv("code,\nx,y")).toThrow("表头")
    expect(() => parseCsv('code\nfoo"bar"')).toThrow("引号")
    expect(() => parseCsv('code\n"foo"bar')).toThrow("闭引号")
  })
  it.each(["cancel", "escape", "mask"])(
    "protects dirty basic data when closing via %s",
    async (method) => {
      render(<PositionBasicData token="test" canAdmin />)
      fireEvent.click(screen.getByRole("button", { name: "新增职务" }))
      fireEvent.change(screen.getByLabelText("名称"), {
        target: { value: "新职务" },
      })
      if (method === "cancel")
        fireEvent.click(screen.getByRole("button", { name: /取\s*消/ }))
      else {
        const dialog = screen.getByRole("dialog")
        const wrapper = dialog.closest(".ant-modal-wrap")!
        if (method === "escape")
          fireEvent.keyDown(dialog, {
            key: "Escape",
            code: "Escape",
            keyCode: 27,
          })
        else {
          fireEvent.mouseDown(wrapper)
          fireEvent.click(wrapper)
        }
      }
      expect(
        (await screen.findAllByText("放弃未保存的修改？")).length,
      ).toBeGreaterThan(0)
      fireEvent.click(screen.getByRole("button", { name: "继续编辑" }))
      expect(screen.getByLabelText("名称")).toHaveValue("新职务")
    },
  )
  it("ignores older file reads and never commits them with a newer preview", async () => {
    const request = vi
      .spyOn(client, "apiRequest")
      .mockResolvedValue({ total: 1, valid: 1, errors: [], committed: false })
    let resolveOld!: (value: string) => void
    const oldText = new Promise<string>((resolve) => {
      resolveOld = resolve
    })
    const oldFile = new File([""], "old.csv", { type: "text/csv" })
    Object.defineProperty(oldFile, "text", { value: () => oldText })
    const newFile = new File([""], "new.csv", { type: "text/csv" })
    Object.defineProperty(newFile, "text", {
      value: async () => "code,name\nB,new",
    })
    render(
      <PositionDataImport token="test" kind="jobs" onDone={() => undefined} />,
    )
    fireEvent.click(screen.getByRole("button", { name: "导入 Excel/CSV" }))
    fireEvent.change(screen.getByLabelText("选择Excel或CSV文件"), {
      target: { files: [oldFile] },
    })
    expect(screen.getByRole("button", { name: "校验预览" })).toBeDisabled()
    expect(screen.getByRole("button", { name: /确认导入/ })).toBeDisabled()
    fireEvent.change(screen.getByLabelText("选择Excel或CSV文件"), {
      target: { files: [newFile] },
    })
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "校验预览" }),
      ).not.toBeDisabled(),
    )
    fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: /确认导入/ }),
      ).not.toBeDisabled(),
    )
    await act(async () => {
      resolveOld("code,name\nA,old")
      await oldText
    })
    fireEvent.click(screen.getByRole("button", { name: /确认导入/ }))
    await waitFor(() =>
      expect(request).toHaveBeenLastCalledWith(
        "/api/v1/workforce/jobs/import",
        "test",
        expect.objectContaining({
          body: { rows: [{ code: "B", name: "new" }], dry_run: false },
        }),
      ),
    )
    request.mockRestore()
  })
  it("previews Chinese category values using canonical English fields", async () => {
    const request = vi.spyOn(client, "apiRequest").mockResolvedValue({ total: 1, valid: 1, errors: [], committed: false })
    const file = new File([""], "categories.csv", { type: "text/csv" })
    Object.defineProperty(file, "text", { value: async () => "dimension_type,code,name,parent_dimension_type,parent_dimension_code,status,effective_from\n 职位类（序列）,CAT1,合成分类,职位族,FAM1,启用,2026/11/30" })
    render(<PositionDataImport token="test" kind="job-dimensions" dimensionType="CATEGORY" onDone={() => undefined} />)
    fireEvent.click(screen.getByRole("button", { name: "导入 Excel/CSV" }))
    fireEvent.change(screen.getByLabelText("选择Excel或CSV文件"), { target: { files: [file] } })
    await waitFor(() => expect(screen.getByRole("button", { name: "校验预览" })).not.toBeDisabled())
    fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
    await waitFor(() => expect(request).toHaveBeenCalledWith("/api/v1/workforce/job-dimensions/import", "test", { method: "POST", body: { dry_run: true, rows: [{ dimension_type: "CATEGORY", code: "CAT1", name: "合成分类", parent_dimension_type: "FAMILY", parent_dimension_code: "FAM1", status: "active", effective_from: "2026-11-30" }] } }))
    request.mockRestore()
  })
})
