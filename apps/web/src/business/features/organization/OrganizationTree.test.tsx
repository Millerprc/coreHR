// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { render } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import type { TreeProps } from "antd"
import { canMoveOrganization, organizationMoveIndex, siblingOrder, OrganizationTree } from "./OrganizationTree"
import type { OrganizationTreeNode } from "./types"

let treeProps: TreeProps
vi.mock("antd", async (importOriginal) => ({
  ...await importOriginal<typeof import("antd")>(),
  Tree: (props: TreeProps) => { treeProps = props; return <div /> },
}))

const node = (id: string, children: OrganizationTreeNode[] = []): OrganizationTreeNode => ({
  id, name: id, code: id, status: "active", organization_type_code: "DEPT", children,
})
const a = node("a", [node("child")])
const b = node("b")
const nodes = [node("root", [a, b, { ...node("inactive"), status: "inactive" }])]

describe("organization reparenting", () => {
  it("sorts siblings without changing their parent and rejects cross-parent gaps", () => {
    const index = organizationMoveIndex(nodes)
    expect(siblingOrder(index, "b", "a", false)).toEqual({ parentId: "root", organizationIds: ["b", "a", "inactive"] })
    expect(siblingOrder(index, "a", "b", true)).toEqual({ parentId: "root", organizationIds: ["b", "a", "inactive"] })
    expect(siblingOrder(index, "a", "b", false)).toBeNull()
    expect(siblingOrder(index, "child", "b", false)).toBeNull()
    expect(siblingOrder(index, "root", "b", false)).toBeNull()
  })

  it("uses the relative AntD gap position for persisted sibling ordering", () => {
    const onReorder = vi.fn()
    const onMove = vi.fn()
    render(<OrganizationTree nodes={nodes} selectedId={null} onSelect={vi.fn()} onMove={onMove} onReorder={onReorder} />)
    // 绝对位置 2，目标节点位置1，表示后方；不要将全部正数理解为之后。
    treeProps.onDrop!({ dragNode: { key: "a" }, node: { key: "b", pos: "0-0-1" }, dropToGap: true, dropPosition: 2 } as Parameters<NonNullable<TreeProps["onDrop"]>>[0])
    expect(onReorder).toHaveBeenCalledWith("root", ["b", "a", "inactive"])
    expect(onMove).not.toHaveBeenCalled()
    expect(treeProps.allowDrop!({ dragNode: { key: "child" }, dropNode: { key: "b" }, dropPosition: -1 } as Parameters<NonNullable<TreeProps["allowDrop"]>>[0])).toBe(false)
  })
  beforeEach(() => vi.clearAllMocks())
  it.each([
    ["a", "b", true], ["child", "root", true],
    ["root", "b", false], ["a", "a", false], ["a", "child", false],
    ["a", "root", false], ["a", "missing", false], ["missing", "b", false],
    ["a", "inactive", false], ["inactive", "b", false],
  ])("allows %s → %s: %s", (from, to, allowed) => {
    expect(canMoveOrganization(organizationMoveIndex(nodes), from, to)).toBe(allowed)
  })

  it("defaults to read-only dragging", () => {
    render(<OrganizationTree nodes={nodes} selectedId={null} onSelect={vi.fn()} />)
    expect(treeProps.draggable).toBe(false)
  })

  it("only accepts dropping onto a valid parent and leaves data unchanged until confirmation", () => {
    const onMove = vi.fn()
    render(<OrganizationTree nodes={nodes} selectedId={null} onSelect={vi.fn()} onMove={onMove} />)
    const config = treeProps.draggable as { nodeDraggable: (node: { key: string }) => boolean }
    expect(config.nodeDraggable({ key: "root" })).toBe(false)
    expect(config.nodeDraggable({ key: "a" })).toBe(true)
    const drop = { dragNode: { key: "a" }, node: { key: "b" }, dropToGap: false }
    treeProps.onDrop!(drop as Parameters<NonNullable<TreeProps["onDrop"]>>[0])
    expect(onMove).toHaveBeenCalledWith(a, b)
    expect(nodes[0].children[0]).toBe(a)
    onMove.mockClear()
    treeProps.onDrop!({ ...drop, dropToGap: true } as Parameters<NonNullable<TreeProps["onDrop"]>>[0])
    expect(onMove).not.toHaveBeenCalled()
    const allow = { dragNode: { key: "a" }, dropNode: { key: "b" }, dropPosition: 1 }
    expect(treeProps.allowDrop!(allow as Parameters<NonNullable<TreeProps["allowDrop"]>>[0])).toBe(false)
    expect(treeProps.allowDrop!({ ...allow, dropPosition: 0 } as Parameters<NonNullable<TreeProps["allowDrop"]>>[0])).toBe(true)
  })
})
