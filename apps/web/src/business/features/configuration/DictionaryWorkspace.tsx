// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 操作组支持换行与8px间距，统一主次及行操作按钮。

import {
  Alert,
  Button,
  Drawer,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Skeleton,
  Space,
  Tag,
  Tabs,
  Tree,
  Typography,
} from "antd"
import { useCallback, useEffect, useMemo, useState } from "react"
import type { DataNode } from "antd/es/tree"

import { ApiClientError, apiRequest } from "../../client"
import { OrganizationTypeMaintenance } from "./OrganizationTypeMaintenance"
import { FlatDictionaryEditor } from "../workforce/PeopleBasicData"
import { LegalEntityMaintenance } from "./LegalEntityMaintenance"
import { PositionBasicData } from "../organization/PositionBasicData"


interface Dictionary {
  readonly id: string
  readonly code: string
  readonly name: string
  readonly english_name: string | null
  readonly description: string | null
  readonly source: string
  readonly is_active: boolean
}


interface DictionaryItem {
  readonly id: string
  readonly dictionary_id: string
  readonly parent_item_id: string | null
  readonly code: string
  readonly name: string
  readonly english_name: string | null
  readonly sort_order: number
  readonly level: number
  readonly description: string | null
  readonly is_active: boolean
}


interface DictionaryListResponse {
  readonly items: readonly Dictionary[]
  readonly total: number
}


interface DictionaryItemListResponse {
  readonly items: readonly DictionaryItem[]
  readonly total: number
}


interface DictionaryWorkspaceProps {
  readonly canAdminWorkforce?: boolean
  readonly token: string
  readonly canViewOrganization?: boolean
  readonly canAdminOrganization?: boolean
}


type EditorState =
  | { readonly kind: "dictionary"; readonly dictionary?: Dictionary }
  | { readonly kind: "item"; readonly item?: DictionaryItem }
  | null


function itemTree(items: readonly DictionaryItem[], query: string): DataNode[] {
  const normalized = query.trim().toLocaleLowerCase()
  const matches = (item: DictionaryItem) =>
    !normalized ||
    item.name.toLocaleLowerCase().includes(normalized) ||
    item.code.toLocaleLowerCase().includes(normalized)
  const visible = normalized ? items.filter(matches) : [...items]
  const visibleIds = new Set(visible.map((item) => item.id))
  if (normalized) {
    for (const item of visible) {
      let parentId = item.parent_item_id
      while (parentId) {
        visibleIds.add(parentId)
        parentId = items.find((candidate) => candidate.id === parentId)?.parent_item_id ?? null
      }
    }
  }
  const children = new Map<string | null, DictionaryItem[]>()
  for (const item of items) {
    if (!visibleIds.has(item.id)) continue
    const group = children.get(item.parent_item_id) ?? []
    group.push(item)
    children.set(item.parent_item_id, group)
  }
  const build = (parentId: string | null): DataNode[] =>
    (children.get(parentId) ?? [])
      .sort((left, right) => left.sort_order - right.sort_order || left.code.localeCompare(right.code))
      .map((item) => ({
        key: item.id,
        title: (
          <span className={item.is_active ? undefined : "inactive-text"}>
            {item.name} <Typography.Text code>{item.code}</Typography.Text>
            {!item.is_active && <Tag>已停用</Tag>}
          </span>
        ),
        children: build(item.id),
      }))
  return build(null)
}


// 2026-11-18：在基础资料中区分组织专用资料与通用字典；写权限不互相替代。
export function DictionaryWorkspace(props: DictionaryWorkspaceProps) {
  // Requirement: WFC-POSITION-R20261118 — 不因进入共享宿主页就加载无权读取的字典。
  // PEOPLE-DICT-MOVE-20261201: 仅保留组织、法人、职位页签；移除通用入口但保留共享字典服务。
  const items = [
    ...(props.canViewOrganization ? [{ key: "organization", label: "组织管理基础资料", children: <section className="workspace-section">
      <Typography.Title level={2}>部门类型</Typography.Title>
      <OrganizationTypeMaintenance token={props.token} canAdmin={props.canAdminOrganization ?? false} />
      {props.canAdminOrganization && <FlatDictionaryEditor title="工作地" endpoint="/api/v1/organization-work-locations" token={props.token} help="招聘需求支持多选；员工每条任职选择一个实际工作地。"/>}
    </section> }] : []),
    ...(props.canAdminWorkforce ? [
      { key: "legal-entities", label: "法人主体", children: <LegalEntityMaintenance token={props.token} /> },
      { key: "positions", label: "职位基础资料", children: <PositionBasicData token={props.token} canAdmin={props.canAdminWorkforce} /> },
    ] : []),
  ]
  return items.length ? <Tabs items={items} /> : <Alert type="warning" title="无权访问基础资料" showIcon />
}

const personnelDictionaryCodes = new Set(["EMPLOYEE_TYPE", "PERSON_LABEL_LIBRARY"])

// PEOPLE-DICT-MOVE-20261201: 复用同一维护界面和字典数据，人员入口通过受限接口授权。
export function GeneralDictionaryWorkspace({ token, canAdmin, personnelLabels = false }: { readonly token: string; readonly canAdmin: boolean; readonly personnelLabels?: boolean }) {
  const apiBase = personnelLabels ? "/api/v1/workforce/label-library-maintenance" : "/api/v1/configuration"
  const [dictionaries, setDictionaries] = useState<readonly Dictionary[]>([])
  const [items, setItems] = useState<readonly DictionaryItem[]>([])
  const [selectedDictionaryId, setSelectedDictionaryId] = useState<string | null>(null)
  const [selectedItemId, setSelectedItemId] = useState<string | null>(null)
  const [query, setQuery] = useState("")
  const [loading, setLoading] = useState(true)
  const [itemsLoading, setItemsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [forbidden, setForbidden] = useState(false)
  const [editor, setEditor] = useState<EditorState>(null)
  const [saving, setSaving] = useState(false)
  const [deactivating, setDeactivating] = useState<DictionaryItem | null>(null)
  const [deactivateReason, setDeactivateReason] = useState("")
  const [form] = Form.useForm()

  const selectedDictionary = dictionaries.find(
    (dictionary) => dictionary.id === selectedDictionaryId,
  )
  const selectedItem = items.find((item) => item.id === selectedItemId)

  const loadDictionaries = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const result = await apiRequest<DictionaryListResponse>(
        `${apiBase}/dictionaries?limit=200&offset=0`,
        token,
      )
      const visible = result.items.filter((item) => personnelLabels ? item.code === "PERSON_LABEL_LIBRARY" : !personnelDictionaryCodes.has(item.code))
      setDictionaries(visible)
      setSelectedDictionaryId((current) =>
        current && visible.some((item) => item.id === current)
          ? current
          : visible[0]?.id ?? null,
      )
    } catch (caught) {
      if (caught instanceof ApiClientError && caught.status === 403) {
        setForbidden(true)
      } else {
        setError(caught instanceof Error ? caught.message : "字典加载失败")
      }
    } finally {
      setLoading(false)
    }
  }, [token, apiBase, personnelLabels])

  const loadItems = useCallback(async () => {
    if (!selectedDictionaryId) {
      setItems([])
      return
    }
    setItemsLoading(true)
    setError(null)
    try {
      const result = await apiRequest<DictionaryItemListResponse>(
        `${apiBase}/dictionaries/${selectedDictionaryId}/items`,
        token,
      )
      setItems(result.items)
      setSelectedItemId((current) =>
        current && result.items.some((item) => item.id === current) ? current : null,
      )
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "字典项加载失败")
    } finally {
      setItemsLoading(false)
    }
  }, [selectedDictionaryId, token, apiBase])

  useEffect(() => {
    void loadDictionaries()
  }, [loadDictionaries])

  useEffect(() => {
    void loadItems()
  }, [loadItems])

  const filteredDictionaries = useMemo(() => {
    const normalized = query.trim().toLocaleLowerCase()
    if (!normalized) return dictionaries
    return dictionaries.filter(
      (dictionary) =>
        dictionary.name.toLocaleLowerCase().includes(normalized) ||
        dictionary.code.toLocaleLowerCase().includes(normalized),
    )
  }, [dictionaries, query])

  const treeData = useMemo(() => itemTree(items, query), [items, query])

  function openDictionaryEditor(dictionary?: Dictionary): void {
    form.resetFields()
    if (personnelLabels) form.setFieldsValue({ code: "PERSON_LABEL_LIBRARY", name: "员工标签库" })
    if (dictionary) form.setFieldsValue({ code: dictionary.code, name: dictionary.name, english_name: dictionary.english_name, description: dictionary.description })
    setEditor({ kind: "dictionary", dictionary })
  }

  function openItemEditor(item?: DictionaryItem): void {
    form.resetFields()
    form.setFieldsValue(
      item
        ? {
            code: item.code,
            name: item.name,
            english_name: item.english_name,
            parent_item_id: item.parent_item_id,
            sort_order: item.sort_order,
            description: item.description,
          }
        : { sort_order: 0, parent_item_id: selectedItemId },
    )
    setEditor({ kind: "item", item })
  }

  async function save(values: Record<string, unknown>): Promise<void> {
    if (!editor) return
    setSaving(true)
    setError(null)
    try {
      if (editor.kind === "dictionary") {
        const created = await apiRequest<Dictionary>(
          editor.dictionary ? `${apiBase}/dictionaries/${editor.dictionary.id}` : `${apiBase}/dictionaries`,
          token,
          { method: editor.dictionary ? "PATCH" : "POST", body: values },
        )
        setEditor(null)
        await loadDictionaries()
        setSelectedDictionaryId(created.id)
      } else if (editor.item) {
        await apiRequest<DictionaryItem>(
          `${apiBase}/dictionary-items/${editor.item.id}`,
          token,
          { method: "PATCH", body: { ...values, parent_item_id: values.parent_item_id ?? null } },
        )
        setEditor(null)
        await loadItems()
      } else if (selectedDictionaryId) {
        await apiRequest<DictionaryItem>(
          `${apiBase}/dictionaries/${selectedDictionaryId}/items`,
          token,
          { method: "POST", body: values },
        )
        setEditor(null)
        await loadItems()
      }
    } catch (caught) {
      // EDIT-UNUSED-20261126: preserve input and the server's concrete reference/duplicate message.
      setError(caught instanceof Error ? caught.message : "保存失败")
    } finally {
      setSaving(false)
    }
  }

  async function deactivate(): Promise<void> {
    if (!deactivating || !deactivateReason.trim()) return
    setSaving(true)
    try {
      await apiRequest<DictionaryItem>(
        `${apiBase}/dictionary-items/${deactivating.id}/deactivate`,
        token,
        { method: "POST", body: { reason: deactivateReason } },
      )
      setDeactivating(null)
      setDeactivateReason("")
      await loadItems()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "停用失败")
    } finally {
      setSaving(false)
    }
  }

  if (forbidden) {
    return (
      <section aria-labelledby="configuration-title">
        <Typography.Title id="configuration-title" level={2}>基础资料</Typography.Title>
        <Alert type="error" showIcon title="无权查看基础资料" description="请联系主管理员分配基础资料查看权限。" />
      </section>
    )
  }

  return (
    <section aria-labelledby="configuration-title" className="workspace-section">
      <div className="workspace-heading">
        <div>
          {/* Requirement: ORG-PROT-001 — 配置工作区在组织管理中统一显示为“基础资料”。 */}
          <Typography.Title id="configuration-title" level={2}>{personnelLabels ? "员工标签库" : "基础资料"}</Typography.Title>
          <Typography.Paragraph type="secondary">
            {personnelLabels ? "一级为标签类型，二级为该类型下的标签项。与员工档案共用后台标签库，历史标签保留原展示信息。" : "维护稳定业务代码、层级关系和启停状态。历史业务记录不会因显示名称变化而改写。"}
          </Typography.Paragraph>
        </div>
        {canAdmin && (!personnelLabels || (!loading && !dictionaries.length)) && <Button type="primary" onClick={() => openDictionaryEditor()}>{personnelLabels ? "初始化员工标签库" : "新建字典"}</Button>}
      </div>
      {error && <Alert closable={{ onClose: () => setError(null) }} type="error" showIcon title={error} />}
      <Input.Search
        aria-label="搜索字典和字典项"
        allowClear
        placeholder="搜索名称或代码"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        className="workspace-search"
      />
      {loading ? (
        <Skeleton active paragraph={{ rows: 8 }} />
      ) : (
        <div className="dictionary-layout">
          <aside className="dictionary-list" aria-label="字典列表">
            {filteredDictionaries.length === 0 ? (
              <Empty description="没有匹配的字典" image={Empty.PRESENTED_IMAGE_SIMPLE} />
            ) : (
              // Requirement: D-090 — antd 的 List 在 6.5.2 已整体废弃、下个大版本移除，
              // 改用语义化列表承载字典行，保留「点击行切换选中 + selected-row 高亮」的行为。
              <ul className="dictionary-list-items">
                {filteredDictionaries.map((dictionary) => (
                  <li
                    key={dictionary.id}
                    className={
                      dictionary.id === selectedDictionaryId
                        ? "dictionary-list-item selected-row"
                        : "dictionary-list-item"
                    }
                    onClick={() => setSelectedDictionaryId(dictionary.id)}
                  >
                    <button type="button" className="plain-row-button">
                      <span>{dictionary.name}</span>
                      <Typography.Text code>{dictionary.code}</Typography.Text>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </aside>
          <div className="dictionary-detail">
            {!selectedDictionary ? (
              <Empty description="请选择字典，或新建第一个字典" />
            ) : (
              <>
                <div className="detail-toolbar">
                  <div>
                    <Typography.Title level={4}>{selectedDictionary.name}</Typography.Title>
                    <Typography.Text type="secondary">{selectedDictionary.code}</Typography.Text>
                  </div>
                  {canAdmin && (
                    <Space wrap size={8}>
                      {!personnelLabels && <Button onClick={() => openDictionaryEditor(selectedDictionary)}>编辑字典</Button>}
                      <Button disabled={!selectedItem} onClick={() => selectedItem && openItemEditor(selectedItem)}>编辑</Button>
                      <Button danger disabled={!selectedItem?.is_active} onClick={() => selectedItem && setDeactivating(selectedItem)}>停用</Button>
                      <Button type="primary" onClick={() => openItemEditor()}>新建字典项</Button>
                    </Space>
                  )}
                </div>
                {itemsLoading ? (
                  <Skeleton active paragraph={{ rows: 6 }} />
                ) : treeData.length ? (
                  <Tree
                    aria-label={`${selectedDictionary.name}字典项`}
                    blockNode
                    defaultExpandAll
                    selectedKeys={selectedItemId ? [selectedItemId] : []}
                    treeData={treeData}
                    onSelect={(keys) => setSelectedItemId(String(keys[0] ?? "") || null)}
                  />
                ) : (
                  <Empty description="当前字典还没有字典项" />
                )}
              </>
            )}
          </div>
        </div>
      )}

      <Drawer
        title={editor?.kind === "dictionary" ? (editor.dictionary ? "编辑字典" : "新建字典") : editor?.item ? "编辑字典项" : "新建字典项"}
        size="large"
        open={editor !== null}
        onClose={() => setEditor(null)}
        destroyOnHidden
        extra={<Button autoInsertSpace={false} type="primary" loading={saving} onClick={() => form.submit()}>保存</Button>}
      >
        {error && <Alert type="error" showIcon title={error} />}
        <Form form={form} layout="vertical" requiredMark={false} onFinish={(values) => void save(values)}>
          <Form.Item label="代码" name="code" rules={[
            { required: true, message: "请输入稳定代码" },
            { validator: (_, value) => editor?.kind === "dictionary" && !personnelLabels && personnelDictionaryCodes.has(value) ? Promise.reject(new Error("员工基础资料请到人员中心维护")) : Promise.resolve() },
          ]}>
            <Input disabled={personnelLabels && editor?.kind === "dictionary"} placeholder={personnelLabels ? "例如 SKILL" : "例如 CUSTOM_TYPE"} />
          </Form.Item>
          <Form.Item label="中文名称" name="name" rules={[{ required: true, message: "请输入中文名称" }]}>
            <Input />
          </Form.Item>
          <Form.Item label="英文名称" name="english_name"><Input /></Form.Item>
          {editor?.kind === "item" && (
            <>
              <Form.Item label="上级字典项" name="parent_item_id">
                <Select
                  allowClear
                  options={items
                    .filter((item) => item.id !== editor.item?.id && item.is_active)
                    .map((item) => ({ label: `${item.name} (${item.code})`, value: item.id }))}
                />
              </Form.Item>
              <Form.Item label="排序号" name="sort_order"><InputNumber min={0} precision={0} /></Form.Item>
            </>
          )}
          <Form.Item label="说明" name="description"><Input.TextArea rows={4} /></Form.Item>
        </Form>
      </Drawer>

      <Modal
        title="停用字典项"
        open={deactivating !== null}
        okText="确认停用"
        okButtonProps={{ danger: true, disabled: !deactivateReason.trim(), loading: saving }}
        onOk={() => void deactivate()}
        onCancel={() => setDeactivating(null)}
      >
        <Typography.Paragraph>
          停用后不能用于新业务记录，已有历史记录保持不变。
        </Typography.Paragraph>
        <label className="field-label" htmlFor="deactivate-reason">停用原因</label>
        <Input.TextArea
          id="deactivate-reason"
          rows={3}
          value={deactivateReason}
          onChange={(event) => setDeactivateReason(event.target.value)}
        />
      </Modal>
    </section>
  )
}
