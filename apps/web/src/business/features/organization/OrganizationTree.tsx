// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Empty, Tag, Tree, Typography } from "antd"
import { useMemo } from "react"
import type { DataNode } from "antd/es/tree"

import type { OrganizationTreeNode } from "./types"


interface OrganizationTreeProps {
  readonly nodes: readonly OrganizationTreeNode[]
  readonly selectedId: string | null
  readonly onSelect: (organizationId: string) => void
  readonly label?: string
  readonly onMove?: (source: OrganizationTreeNode, target: OrganizationTreeNode) => void
  readonly onReorder?: (parentId: string, organizationIds: string[]) => void
}

// Requirement: ORG-SORT-20261119 — 节点上落点调整上级，同级节点间落点立即排序。
export function organizationMoveIndex(nodes: readonly OrganizationTreeNode[]) {
  const index = new Map<string, { node: OrganizationTreeNode; parent: string | null }>()
  function visit(items: readonly OrganizationTreeNode[], parent: string | null) {
    for (const item of items) {
      index.set(item.id, { node: item, parent })
      visit(item.children, item.id)
    }
  }
  visit(nodes, null)
  return index
}

export function canMoveOrganization(index: ReturnType<typeof organizationMoveIndex>, sourceId: string, targetId: string): boolean {
  const source = index.get(sourceId)
  if (!source?.parent || source.node.status !== "active" || index.get(targetId)?.node.status !== "active"
    || source.parent === targetId) return false
  for (let ancestor: string | null | undefined = targetId; ancestor; ancestor = index.get(ancestor)?.parent) {
    if (ancestor === sourceId) return false
  }
  return true
}

function collectIds(nodes: readonly OrganizationTreeNode[]): string[] {
  return nodes.flatMap((node) => [node.id, ...collectIds(node.children)])
}

export function siblingOrder(index: ReturnType<typeof organizationMoveIndex>, sourceId: string, targetId: string, after: boolean) {
  const source = index.get(sourceId)
  const target = index.get(targetId)
  if (!source?.parent || sourceId === targetId || target?.parent !== source.parent
    || source.node.status !== "active" || target.node.status !== "active") return null
  const siblings = index.get(source.parent)!.node.children
  const ids = siblings.filter((item) => item.id !== sourceId).map((item) => item.id)
  ids.splice(ids.indexOf(targetId) + (after ? 1 : 0), 0, sourceId)
  if (ids.every((id, i) => siblings[i].id === id)) return null
  return { parentId: source.parent, organizationIds: ids }
}


function toTreeData(nodes: readonly OrganizationTreeNode[]): DataNode[] {
  return nodes.map((node) => ({
    key: node.id,
    title: (
      <span className="organization-tree-title">
        <span>{node.name}</span>
        <Typography.Text code>{node.code}</Typography.Text>
        <Tag>{node.organization_type_code}</Tag>
      </span>
    ),
    children: toTreeData(node.children),
  }))
}


export function OrganizationTree({
  nodes,
  selectedId,
  onSelect,
  label = "当前有效组织树",
  onMove,
  onReorder,
}: OrganizationTreeProps) {
  const data = useMemo(() => toTreeData(nodes), [nodes])
  // 缓存索引，拖动过程中仅沿祖先链检查，不在每次鼠标移动时遍历整棵树。
  const moveIndex = useMemo(() => organizationMoveIndex(nodes), [nodes])
  // Requirement: D-103 — 切换查看时点后组织结构会变化，
  // 用结构键重建树，保证新时点的节点按默认全部展开。
  const structureKey = useMemo(() => collectIds(nodes).join("|"), [nodes])
  if (!data.length) return <Empty description="尚未建立有效组织树" />
  return (
    <Tree
      key={structureKey}
      aria-label={label}
      blockNode
      defaultExpandAll
      selectedKeys={selectedId ? [selectedId] : []}
      treeData={data}
      draggable={onMove || onReorder ? { nodeDraggable: (node) =>
        Boolean(moveIndex.get(String(node.key))?.parent) && moveIndex.get(String(node.key))?.node.status === "active",
      } : false}
      allowDrop={({ dragNode, dropNode, dropPosition }) => dropPosition === 0
        ? Boolean(onMove) && canMoveOrganization(moveIndex, String(dragNode.key), String(dropNode.key))
        : Boolean(onReorder && siblingOrder(moveIndex, String(dragNode.key), String(dropNode.key), dropPosition > 0))}
      onDrop={({ dragNode, node, dropToGap, dropPosition }) => {
        if (dropToGap) {
          if (!onReorder) return
          // AntD onDrop 的位置包含节点索引，需还原为节点前/后，不能直接判断正负。
          const offset = dropPosition - Number(node.pos.split("-").at(-1))
          const order = siblingOrder(moveIndex, String(dragNode.key), String(node.key), offset > 0)
          if (order && onReorder) onReorder(order.parentId, order.organizationIds)
          return
        }
        if (!onMove || dropToGap || !canMoveOrganization(moveIndex, String(dragNode.key), String(node.key))) return
        const source = moveIndex.get(String(dragNode.key))?.node
        const target = moveIndex.get(String(node.key))?.node
        if (source && target) onMove(source, target)
      }}
      onSelect={(keys) => {
        const key = String(keys[0] ?? "")
        if (key) onSelect(key)
      }}
    />
  )
}
