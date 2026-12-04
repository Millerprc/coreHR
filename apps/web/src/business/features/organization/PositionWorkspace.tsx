// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
// UI-BUTTON-20261201: 操作组支持换行与8px间距，统一主次及行操作按钮。
import {
  Alert,
  Button,
  Descriptions,
  Drawer,
  Form,
  Input,
  Modal,
  Select,
  Space,
  Table,
  Typography,
} from "antd"
import { useCallback, useEffect, useRef, useState } from "react"
import { WorkspaceShell } from "../../components/WorkspaceShell"
import { positionApi } from "./position-api"
import type {
  Position,
  PositionDimension,
  PositionVersionPayload,
} from "./position-api"
import { allDimensions, nextDate, today, validateRanges } from "./position-data"
import { downloadPositionExcel, PositionDataImport } from "./PositionDataImport"

// Requirement: WFC-POSITION-R20261118 — 职位组合引用，序列即职位类，详情和版本表单共用抽屉。
export function PositionWorkspace({
  token,
  canAdmin,
}: {
  token: string
  canAdmin: boolean
}) {
  const [date, setDate] = useState(today),
    [page, setPage] = useState(1),
    [total, setTotal] = useState(0)
  const [rows, setRows] = useState<readonly Position[]>([]),
    [dimensions, setDimensions] = useState<PositionDimension[]>([]),
    [candidates, setCandidates] = useState<PositionDimension[]>([])
  const [busy, setBusy] = useState(false),
    [candidateBusy, setCandidateBusy] = useState(false),
    [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null),
    [editorError, setEditorError] = useState<string | null>(null)
  const [selected, setSelected] = useState<Position | null>(null),
    [open, setOpen] = useState(false),
    [editing, setEditing] = useState(false),
    [search, setSearch] = useState("")
  const [form] = Form.useForm<PositionVersionPayload & { code: string }>()
  const loadSequence = useRef(0)
  const [dirty, setDirty] = useState(false)
  const [directEdit, setDirectEdit] = useState(false)
  const [candidateReady, setCandidateReady] = useState(false)
  const [confirmModal, confirmContext] = Modal.useModal()
  function leaveEditor(close: boolean) {
    const leave = () => {
      setDirty(false)
      setEditing(false)
      if (close || !selected) setOpen(false)
    }
    if (saving) return
    if (dirty)
      confirmModal.confirm({
        title: "放弃未保存的修改？",
        okText: "放弃修改",
        cancelText: "继续编辑",
        onOk: leave,
      })
    else leave()
  }
  const formDate = Form.useWatch("effective_from", form) as string | undefined,
    subclass = Form.useWatch("subclass_code", form) as string | undefined
  const load = useCallback(async () => {
    const sequence = ++loadSequence.current
    setBusy(true)
    setRows([])
    setDimensions([])
    setError(null)
    try {
      const [jobs, ds] = await Promise.all([
        positionApi.positions(token, {
          effectiveAt: date,
          limit: 20,
          offset: (page - 1) * 20,
        }),
        allDimensions(token, date),
      ])
      if (sequence !== loadSequence.current) return
      setRows(jobs.items)
      setTotal(jobs.total)
      setDimensions(ds)
    } catch (e) {
      if (sequence === loadSequence.current)
        setError(e instanceof Error ? e.message : "加载失败")
    } finally {
      if (sequence === loadSequence.current) setBusy(false)
    }
  }, [token, date, page])
  useEffect(() => {
    void load()
    return () => {
      loadSequence.current++
    }
  }, [load])
  useEffect(() => {
    if (!editing || !formDate) return
    let cancelled = false
    setCandidateBusy(true)
    setCandidateReady(false)
    setCandidates([])
    allDimensions(token, formDate)
      .then((ds) => {
        if (!cancelled) {
          setCandidates(ds)
          setCandidateReady(true)
        }
      })
      .catch((e) => {
        if (!cancelled) setEditorError(String(e))
      })
      .finally(() => {
        if (!cancelled) setCandidateBusy(false)
      })
    return () => {
      cancelled = true
    }
  }, [editing, formDate, token])
  const name = (type: string, code?: string | null, ds = dimensions) =>
    ds.find((d) => d.dimension_type === type && d.code === code)?.name ??
    code ??
    "未配置"
  const path = (code?: string | null, ds = dimensions) => {
    const sub = ds.find(
        (d) => d.dimension_type === "SUBCATEGORY" && d.code === code,
      ),
      cat = ds.find(
        (d) =>
          d.dimension_type === "CATEGORY" &&
          d.code === sub?.parent_dimension_code,
      )
    return sub
      ? [name("FAMILY", cat?.parent_dimension_code, ds), cat?.name, sub.name]
          .filter(Boolean)
          .join(" / ")
      : "待补分类"
  }
  const ranges = (p: Position) =>
    (p.grade_ranges?.length
      ? p.grade_ranges
      : [
          {
            level_code: p.level_code,
            grade_min_code: p.grade_code,
            grade_max_code: p.grade_code,
          },
        ]
    )
      .map(
        (r) =>
          `${name("LEVEL", r.level_code)}（${name("GRADE", r.grade_min_code)}～${name("GRADE", r.grade_max_code)}）`,
      )
      .join("、")
  const recordPath = (p: Position) =>
    p.family_code && p.category_code && p.subclass_code
      ? [
          name("FAMILY", p.family_code),
          name("CATEGORY", p.category_code),
          name("SUBCATEGORY", p.subclass_code),
        ].join(" / ")
      : path(p.subclass_code)
  function edit(record: Position | null, direct = false) {
    // DATA-EDIT-20261126: correction reuses this drawer and period; only version changes ask for a reason.
    setDirectEdit(direct)
    setDirty(false)
    setSelected(record)
    setEditorError(null)
    setEditing(true)
    setOpen(true)
    form.resetFields()
    form.setFieldsValue(
      record
        ? {
            ...record,
            duty_code: record.duty_code ?? undefined,
            subclass_code: record.subclass_code ?? undefined,
            effective_to: record.effective_to ?? undefined,
            source_job_id: record.source_job_id ?? undefined,
            notes: record.notes ?? undefined,
            attributes: { ...record.attributes },
            effective_from: direct ? record.effective_from : nextDate(record.effective_from),
            grade_ranges: record.grade_ranges?.length
              ? [...record.grade_ranges]
              : [
                  {
                    level_code: record.level_code,
                    grade_min_code: record.grade_code,
                    grade_max_code: record.grade_code,
                  },
                ],
            change_reason: "",
          }
        : {
            status: "active",
            effective_from: date,
            grade_ranges: [
              { level_code: "", grade_min_code: "", grade_max_code: "" },
            ],
          },
    )
  }
  async function save(values: PositionVersionPayload & { code: string }) {
    if (!candidateReady) {
      setEditorError("候选资料尚未成功加载，请重试")
      return
    }
    const issue = validateRanges(values.grade_ranges ?? [], candidates)
    if (issue) {
      setEditorError(issue)
      return
    }
    setSaving(true)
    setEditorError(null)
    try {
      const payload = {
        ...values,
        // Requirement: WFC-POSITION-R20261118 — 清空可选日期表示无失效日，不传API无法解析的空字符串。
        effective_to: values.effective_to || undefined,
        attributes: { ...(selected?.attributes ?? {}) },
      }
      if (selected && directEdit) {
        const { change_reason: _reason, ...editBody } = payload
        await positionApi.editPosition(token, selected.id, { ...editBody,
          source_job_id: selected.source_job_id, level_code: selected.level_code, grade_code: selected.grade_code,
          class_code: selected.class_code, sequence_code: selected.sequence_code,
          effective_to: selected.effective_to, target_version: selected.version, edit_token: selected.edit_token })
      } else if (selected)
        await positionApi.createPositionVersion(token, selected.id, payload)
      else await positionApi.createPosition(token, payload)
      setOpen(false)
      setEditing(false)
      if (!directEdit && date !== values.effective_from) setDate(values.effective_from)
      else await load()
    } catch (e) {
      setEditorError(e instanceof Error ? e.message : "保存失败")
    } finally {
      setSaving(false)
    }
  }
  const options = (type: PositionDimension["dimension_type"]) =>
    candidates
      .filter((d) => d.dimension_type === type && d.status === "active")
      .sort((a, b) => a.sort_order - b.sort_order)
      .map((d) => ({ label: `${d.name} (${d.code})`, value: d.code }))
  return (
    <WorkspaceShell
      titleId="position-title"
      title="职位管理"
      subtitle="职位关联职务、职位分类与多个职级区间；序列在职位类中维护。"
      error={error}
      actions={
        <Button type="primary" disabled={!canAdmin} onClick={() => edit(null)}>
          新建职位
        </Button>
      }
    >
      {confirmContext}
      <Space wrap size={8}>
        <label>
          按日期查看
          <Input
            type="date"
            aria-label="按日期查看"
            value={date}
            onChange={(e) => {
              setDate(e.target.value)
              setPage(1)
            }}
          />
        </label>
        <Input.Search
          aria-label="搜索当前页职位"
          placeholder="搜索当前页职位名称或编号"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <Button
          disabled={!canAdmin}
          onClick={() =>
            void downloadPositionExcel(token, "jobs", date).catch(e => setError(e instanceof Error ? e.message : "模板下载失败"))
          }
        >
          下载Excel模板
        </Button>
        {canAdmin && (
          <PositionDataImport
            token={token}
            kind="jobs"
            onDone={() => void load()}
          />
        )}
      </Space>
      <Table<Position>
        rowKey="id"
        loading={busy}
        dataSource={rows.filter((p) =>
          `${p.name} ${p.code}`.toLowerCase().includes(search.toLowerCase()),
        )}
        scroll={{ x: 1000 }}
        pagination={{
          current: page,
          pageSize: 20,
          total,
          onChange: setPage,
          showSizeChanger: false,
        }}
        columns={[
          { title: "编号", dataIndex: "code" },
          {
            title: "职位名称",
            render: (_, p) => (
              <Button
                type="link"
                size="small"
                onClick={() => {
                  setSelected(p)
                  setOpen(true)
                  setEditing(false)
                  setEditorError(null)
                }}
              >
                {p.name}
              </Button>
            ),
          },
          { title: "职务", render: (_, p) => name("DUTY", p.duty_code) },
          {
            title: "职位族 / 职位类（序列） / 职位子类",
            render: (_, p) => recordPath(p),
          },
          { title: "职级 / 职等区间", render: (_, p) => ranges(p) },
          {
            title: "状态",
            render: (_, p) => (p.status === "active" ? "启用" : "停用"),
          },
        ]}
      />
      <Drawer
        title={
          editing ? (directEdit ? "编辑职位" : selected ? "新增职位版本" : "新建职位") : selected?.name
        }
        open={open}
        size="min(880px, 100vw)"
        onClose={() => leaveEditor(true)}
        extra={
          editing ? (
            <Space wrap size={8}>
              <Button disabled={saving} onClick={() => leaveEditor(false)}>
                取消
              </Button>
              <Button
                type="primary"
                loading={saving}
                disabled={candidateBusy || !candidateReady}
                onClick={() => form.submit()}
              >
                保存
              </Button>
            </Space>
          ) : (
            <Space wrap size={8}>
            <Button disabled={!canAdmin || !selected?.edit_token || Boolean(selected?.effective_to && selected.effective_to < today())} onClick={() => edit(selected, true)}>编辑</Button>
            <Button type="primary" disabled={!canAdmin} onClick={() => edit(selected)}>
              新增版本
            </Button>
            </Space>
          )
        }
      >
        {editorError && <Alert type="error" showIcon title={editorError} />}
        {!editing && selected ? (
          <Descriptions
            column={1}
            items={[
              { key: "code", label: "编号", children: selected.code },
              {
                key: "duty",
                label: "职务",
                children: name("DUTY", selected.duty_code),
              },
              {
                key: "path",
                label: "职位分类",
                children: recordPath(selected),
              },
              {
                key: "range",
                label: "职级 / 职等区间",
                children: ranges(selected),
              },
              {
                key: "date",
                label: "生效日期",
                children: selected.effective_from,
              },
              { key: "notes", label: "备注", children: selected.notes },
            ]}
          />
        ) : (
          <Form
            form={form}
            layout="vertical"
            onValuesChange={() => setDirty(true)}
            onFinish={(v) => void save(v)}
          >
            <Form.Item
              label="职位编号"
              name="code"
              rules={[{ required: !selected || directEdit }]}
            >
              <Input disabled={!!selected && !directEdit} />
            </Form.Item>
            <Form.Item
              label="职位名称"
              name="name"
              rules={[{ required: true }]}
            >
              <Input />
            </Form.Item>
            <Form.Item
              label="生效日期"
              name="effective_from"
              rules={[
                { required: true },
                {
                  validator: (_, v) =>
                    !directEdit && selected && v <= selected.effective_from
                      ? Promise.reject(new Error("新版本日期必须晚于现有版本"))
                      : Promise.resolve(),
                },
              ]}
            >
              <Input type="date" disabled={directEdit} />
            </Form.Item>
            <Form.Item
              label="失效日期"
              name="effective_to"
              dependencies={["effective_from"]}
              rules={[
                {
                  validator: (_, v) =>
                    v && v < form.getFieldValue("effective_from")
                      ? Promise.reject(new Error("失效日期不能早于生效日期"))
                      : Promise.resolve(),
                },
              ]}
            >
              <Input type="date" disabled={directEdit} />
            </Form.Item>
            <Form.Item
              label="职务"
              name="duty_code"
              rules={[{ required: true }]}
            >
              <Select
                showSearch
                optionFilterProp="label"
                loading={candidateBusy}
                options={options("DUTY")}
              />
            </Form.Item>
            <Form.Item
              label="职位子类"
              name="subclass_code"
              rules={[{ required: true }]}
            >
              <Select
                showSearch
                optionFilterProp="label"
                loading={candidateBusy}
                options={options("SUBCATEGORY")}
              />
            </Form.Item>
            <Typography.Paragraph type="secondary">
              分类路径：{path(subclass, candidates)}
            </Typography.Paragraph>
            <Form.List name="grade_ranges">
              {(fields, { add, remove }) => (
                <>
                  <Typography.Title level={5}>职级与职等区间</Typography.Title>
                  {fields.map((field) => (
                    <Space key={field.key} wrap size={8} align="start">
                      <Form.Item
                        name={[field.name, "level_code"]}
                        label="职级"
                        rules={[{ required: true }]}
                      >
                        <Select
                          style={{ width: 160 }}
                          options={options("LEVEL")}
                        />
                      </Form.Item>
                      <Form.Item
                        name={[field.name, "grade_min_code"]}
                        label="职等下限"
                        rules={[{ required: true }]}
                      >
                        <Select
                          style={{ width: 160 }}
                          options={options("GRADE")}
                        />
                      </Form.Item>
                      <Form.Item
                        name={[field.name, "grade_max_code"]}
                        label="职等上限"
                        rules={[{ required: true }]}
                      >
                        <Select
                          style={{ width: 160 }}
                          options={options("GRADE")}
                        />
                      </Form.Item>
                      <Button danger onClick={() => remove(field.name)}>
                        移除区间
                      </Button>
                    </Space>
                  ))}
                  <Button onClick={() => add()}>添加职级区间</Button>
                </>
              )}
            </Form.List>
            <Form.Item label="状态" name="status">
              <Select
                options={[
                  { value: "active", label: "启用" },
                  { value: "inactive", label: "停用" },
                ]}
              />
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
        )}
      </Drawer>
    </WorkspaceShell>
  )
}
