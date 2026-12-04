// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { businessWallTime } from "../../../shared/businessDate"
import { Alert, Badge, Button, Drawer, Empty, Skeleton, Tag, Typography } from "antd"
import { Bell } from "lucide-react"
import { useCallback, useEffect, useMemo, useState } from "react"

import { messagingApi } from "./api"
import { openMessageStream } from "./stream"
import { inboxChanged, notifyInboxChanged } from "./inboxEvents"
import { fetchInboxCounts } from "../workbench/api"
import type { InboxMessage, MessageCategory } from "./types"


// Requirement: D-100 — 未读数走轮询兜底，实时推送由 SSE 承担，两者都以服务端为准。
const UNREAD_POLL_INTERVAL_MS = 30000
const MESSAGE_PAGE_SIZE = 20


export function formatMessageTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return businessWallTime(date).slice(5, 16).replace("T", " ")
}


export function MessageBell({ token, onOpenTasks }: { readonly token: string; readonly onOpenTasks: () => void }) {
  const [counts, setCounts] = useState<{task_count:number; unread_count:number} | null>(null)
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [messages, setMessages] = useState<readonly InboxMessage[]>([])
  const [categories, setCategories] = useState<readonly MessageCategory[]>([])

  const labelByCode = useMemo(
    () => new Map(categories.map((category) => [category.code, category.label])),
    [categories],
  )

  useEffect(() => {
    let active = true
    let sequence = 0
    const refresh = async (): Promise<void> => {
      const request = ++sequence
      try {
        const result = await fetchInboxCounts(token)
        if (active && request === sequence && typeof result.task_count === "number" && typeof result.unread_count === "number") {
          setCounts(result)
        }
      } catch {
        // 轮询失败不打断页面，实时推送与下次轮询会继续纠正未读数。
      }
    }
    void refresh()
    const changed = () => { void refresh() }
    window.addEventListener(inboxChanged, changed)
    const timer = window.setInterval(() => {
      void refresh()
    }, UNREAD_POLL_INTERVAL_MS)
    return () => {
      active = false
      window.removeEventListener(inboxChanged, changed)
      window.clearInterval(timer)
    }
  }, [token])

  useEffect(() => {
    const handle = openMessageStream(token, {
      onMessage: (message) => {
        notifyInboxChanged("bell")
        setMessages((current) =>
          current.some((item) => item.id === message.id)
            ? current
            : [message, ...current],
        )
      },
    })
    return () => handle.close()
  }, [token])

  const handleOpen = useCallback(async () => {
    setOpen(true)
    setLoading(true)
    setError(null)
    try {
      const [listing, catalog] = await Promise.all([
        messagingApi.list(token, { limit: MESSAGE_PAGE_SIZE }),
        messagingApi.categories(token),
      ])
      setMessages(listing.items)
      setCategories(catalog)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "消息加载失败")
    } finally {
      setLoading(false)
    }
  }, [token])

  const handleRead = useCallback(
    async (message: InboxMessage) => {
      if (message.read_at) return
      try {
        await messagingApi.markRead(token, message.id)
        setMessages((current) =>
          current.map((item) =>
            item.id === message.id
              ? { ...item, read_at: new Date().toISOString() }
              : item,
          ),
        )
        notifyInboxChanged("bell")
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "标记已读失败")
      }
    },
    [token],
  )

  return (
    <>
      <Badge count={counts ? counts.task_count + counts.unread_count : undefined} size="small" overflowCount={99}>
        {/* SIDEBAR-INBOX：角标合计待办和未读消息；抽屉分别列数，阅读通知不会审批。 */}
        <Button
          type="text"
          className="messaging-bell-button"
          aria-label={counts ? `待办与消息，待我处理 ${counts.task_count} 项，未读消息 ${counts.unread_count} 条` : "待办与消息"}
          onClick={() => void handleOpen()}
        >
          <Bell size={18} strokeWidth={1.7} aria-hidden="true" />
        </Button>
      </Badge>
      <Drawer
        title="待办与消息"
        open={open}
        size={420}
        onClose={() => setOpen(false)}
      >
        <div className="messaging-panel">
          <Button onClick={() => {setOpen(false); onOpenTasks()}}>待我处理{counts ? `（${counts.task_count}）` : ""}</Button>
          <Typography.Title level={5}>站内消息{counts ? `（未读 ${counts.unread_count}）` : ""}</Typography.Title>
          {error && <Alert type="error" showIcon title={error} />}
          {loading && <Skeleton active paragraph={{ rows: 3 }} />}
          {!loading && messages.length === 0 && !error && (
            <Empty description="暂无消息" />
          )}
          {messages.length > 0 && (
            <ul className="messaging-list">
              {messages.map((message) => (
                <li key={message.id} className="messaging-list-item">
                  <button
                    type="button"
                    className={
                      message.read_at
                        ? "messaging-item messaging-item-read"
                        : "messaging-item messaging-item-unread"
                    }
                    onClick={() => void handleRead(message)}
                  >
                    <span className="messaging-item-head">
                      <Tag color="processing">
                        {labelByCode.get(message.category) ?? message.category_label}
                      </Tag>
                      <span className="messaging-item-time">
                        {formatMessageTime(message.created_at)}
                      </span>
                    </span>
                    {/* Requirement: D-100 — 消息正文只按纯文本渲染，不解释 HTML。 */}
                    <Typography.Text strong className="messaging-item-title">
                      {message.title}
                    </Typography.Text>
                    <Typography.Text className="messaging-item-body">
                      {message.body}
                    </Typography.Text>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Drawer>
    </>
  )
}
