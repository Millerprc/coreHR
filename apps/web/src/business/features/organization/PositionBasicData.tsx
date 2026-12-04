// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 操作组支持换行与8px间距，统一主次及行操作按钮。
import {
  Alert,
  Button,
  Form,
  Input,
  InputNumber,
  Modal,
  Select,
  Space,
  Table,
  Tabs,
  Typography,
} from "antd"
import { useEffect, useState } from "react"
import { positionApi } from "./position-api"
import type {
  PositionDimension,
  PositionDimensionType,
  PositionDimensionVersionPayload,
} from "./position-api"
import {
  allDimensions,
  dimensionLabels,
  editableTypes,
  parentType,
  nextDate,
  today,
} from "./position-data"
import { downloadPositionExcel, PositionDataImport } from "./PositionDataImport"

// Requirement: WFC-POSITION-R20261118 — 六类资料独立维护，父级必须人工选择，不预置映射。
export function PositionBasicData({
  token,
  canAdmin,
}: {
  token: string
  canAdmin: boolean
}) {
  const [type, setType] = useState<PositionDimensionType>("DUTY"),
    [date, setDate] = useState(today),
    [rows, setRows] = useState<PositionDimension[]>([]),
    [error, setError] = useState<string | null>(null),
    [revision, setRevision] = useState(0)
  const [loading, setLoading] = useState(false)
  const [directEdit, setDirectEdit] = useState(false)
  const [parentReady, setParentReady] = useState(false)
  const [dirty, setDirty] = useState(false)
  const [confirmModal, confirmContext] = Modal.useModal()
  const [open, setOpen] = useState(false),
    [selected, setSelected] = useState<PositionDimension | null>(null),
    [saving, setSaving] = useState(false),
    [editorError, setEditorError] = useState<string | null>(null),
    [parents, setParents] = useState<PositionDimension[]>([])
  const [form] = Form.useForm<
      PositionDimensionVersionPayload & { code: string }
    >(),
    formDate = Form.useWatch("effective_from", form) as string | undefined
  useEffect(() => {
    let active = true
    setError(null)
    setLoading(true)
    setRows([])
    allDimensions(token, date)
      .then((ds) => {
        if (active) setRows(ds)
      })
      .catch((e) => {
        if (active) setError(String(e))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [token, date, revision])
  useEffect(() => {
    if (!open || !formDate) return
    let active = true
    setParents([])
    setParentReady(false)
    allDimensions(token, formDate)
      .then((ds) => {
        if (active) {
          setParents(ds)
          setParentReady(true)
        }
      })
      .catch((e) => {
        if (active) setEditorError(String(e))
      })
    return () => {
      active = false
    }
  }, [token, open, formDate])
  function edit(record: PositionDimension | null, direct = false) {
    setDirectEdit(direct)
    setDirty(false)
    setSelected(record)
    setEditorError(null)
    setOpen(true)
    form.resetFields()
    form.setFieldsValue(
      record
        ? {
            ...record,
            notes: record.notes ?? undefined,
            parent_dimension_type: record.parent_dimension_type ?? undefined,
            parent_dimension_code: record.parent_dimension_code ?? undefined,
            effective_from: direct ? record.effective_from : nextDate(record.effective_from),
            effective_to: record.effective_to ?? undefined,
            change_reason: "",
          }
        : { sort_order: 0, status: "active", effective_from: date },
    )
  }
  // Requirement: WFC-POSITION-R20261118 — 取消、Esc、遮罩和关闭按钮统一保护未保存输入。
  function closeEditor() {
    if (saving) return
    const discard = () => {
      setDirty(false)
      setOpen(false)
    }
    if (dirty)
      confirmModal.confirm({
        title: "放弃未保存的修改？",
        okText: "放弃修改",
        cancelText: "继续编辑",
        onOk: discard,
      })
    else discard()
  }
  async function save(
    values: PositionDimensionVersionPayload & { code: string },
  ) {
    if (!parentReady) {
      setEditorError("基础资料尚未成功加载，请重试")
      return
    }
    setSaving(true)
    setEditorError(null)
    try {
      const body = {
        ...values,
        parent_dimension_type: parentType(type),
        parent_dimension_code: parentType(type)
          ? values.parent_dimension_code
          : undefined,
      }
      if (selected && directEdit) {
        // DATA-EDIT-20261126: edit in place, retain dates and require the displayed snapshot.
        const { change_reason: _reason, ...editBody } = body
        await positionApi.editDimension(token, selected.id, { ...editBody,
          effective_to: selected.effective_to, target_version: selected.version, edit_token: selected.edit_token })
      } else if (selected)
        await positionApi.createDimensionVersion(token, selected.id, body)
      else
        await positionApi.createDimension(token, {
          ...body,
          dimension_type: type,
        })
      setOpen(false)
      if (!directEdit) setDate(values.effective_from)
      setRevision((v) => v + 1)
    } catch (e) {
      setEditorError(e instanceof Error ? e.message : "保存失败")
    } finally {
      setSaving(false)
    }
  }
  const parent = parentType(type)
  return (
    <section className="workspace-section">
      {confirmContext}
      <Typography.Title level={2}>职位基础资料</Typography.Title>
      <Typography.Paragraph>
        职位族 → 职位类（序列） → 职位子类。关联由管理员逐项选择，不自动建立。
      </Typography.Paragraph>
      <Tabs
        activeKey={type}
        onChange={(key) => setType(key as PositionDimensionType)}
        items={editableTypes.map((key) => ({
          key,
          label: dimensionLabels[key],
        }))}
      />
      <Space wrap size={8}>
        <label>
          按日期查看
          <Input
            type="date"
            aria-label="基础资料查看日期"
            value={date}
            onChange={(e) => setDate(e.target.value)}
          />
        </label>
        <Button disabled={!canAdmin} onClick={() => void downloadPositionExcel(token, "job-dimensions", date, type).catch(e => setError(e instanceof Error ? e.message : "模板下载失败"))}>
          下载Excel模板
        </Button>
        {canAdmin && (
          <PositionDataImport
            key={type}
            token={token}
            kind="job-dimensions"
            dimensionType={type}
            onDone={() => setRevision((v) => v + 1)}
          />
        )}
        <Button disabled={!canAdmin} type="primary" onClick={() => edit(null)}>
          新增{dimensionLabels[type]}
        </Button>
      </Space>
      {error && <Alert type="error" title={error} />}
      <Table<PositionDimension>
        loading={loading}
        rowKey="id"
        dataSource={rows
          .filter((r) => r.dimension_type === type)
          .sort((a, b) => a.sort_order - b.sort_order)}
        columns={[
          { title: "编号", dataIndex: "code" },
          { title: "名称", dataIndex: "name" },
          ...(parent
            ? [
                {
                  title: "上级",
                  render: (_: unknown, r: PositionDimension) =>
                    rows.find((p) => p.id === r.parent_dimension_id)?.name ??
                    r.parent_dimension_code,
                },
              ]
            : []),
          { title: "排序", dataIndex: "sort_order" },
          {
            title: "状态",
            render: (_, r) => (r.status === "active" ? "启用" : "停用"),
          },
          { title: "备注", dataIndex: "notes" },
          {
            title: "操作",
            render: (_, r) => (
              <Space wrap size={8}>
              <Button type="link" size="small" disabled={!canAdmin || !r.edit_token || Boolean(r.effective_to && r.effective_to < today())} onClick={() => edit(r, true)}>编辑</Button>
              <Button type="link" size="small" disabled={!canAdmin} onClick={() => edit(r)}>
                新增版本
              </Button>
              </Space>
            ),
          },
        ]}
      />
      <Modal
        okButtonProps={{ disabled: !parentReady }}
        title={`${directEdit ? "编辑" : selected ? "新增版本" : "新增"} · ${dimensionLabels[type]}`}
        open={open}
        confirmLoading={saving}
        onCancel={closeEditor}
        onOk={() => form.submit()}
        okText="保存"
        cancelText="取消"
      >
        {editorError && <Alert type="error" title={editorError} />}
        {directEdit && <Alert type="info" title="编辑立即保存，不填写原因。已引用资料仅支持名称和备注修改；历史版本及历史编号受到保护。" />}
        <Form
          form={form}
          layout="vertical"
          onValuesChange={() => setDirty(true)}
          onFinish={(v) => void save(v)}
        >
          <Form.Item label="编号" name="code" rules={[{ required: !selected }]}>
            <Input disabled={!!selected && !directEdit} />
          </Form.Item>
          <Form.Item label="名称" name="name" rules={[{ required: true }]}>
            <Input />
          </Form.Item>
          {parent && (
            <Form.Item
              label={`上级${dimensionLabels[parent]}`}
              name="parent_dimension_code"
              rules={[{ required: true }]}
            >
              <Select
                showSearch
                optionFilterProp="label"
                options={parents
                  .filter(
                    (p) => p.dimension_type === parent && p.status === "active",
                  )
                  .map((p) => ({
                    label: `${p.name} (${p.code})`,
                    value: p.code,
                  }))}
              />
            </Form.Item>
          )}
          <Form.Item
            label="排序（职等按低到高递增）"
            name="sort_order"
            rules={[{ required: true }]}
          >
            <InputNumber min={0} />
          </Form.Item>
          <Form.Item label="状态" name="status">
            <Select
              options={[
                { value: "active", label: "启用" },
                { value: "inactive", label: "停用" },
              ]}
            />
          </Form.Item>
          <Form.Item
            label="生效日期"
            name="effective_from"
            rules={[{ required: true }]}
          >
            <Input type="date" disabled={directEdit} />
          </Form.Item>
          {!directEdit && <Form.Item
            label="变更原因"
            name="change_reason"
            rules={[{ required: true, whitespace: true }]}
          >
            <Input.TextArea />
          </Form.Item>}
          <Form.Item label="备注" name="notes">
            <Input.TextArea />
          </Form.Item>
        </Form>
      </Modal>
    </section>
  )
}
