// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen } from "@testing-library/react"
import { Button, ConfigProvider, Modal, Space } from "antd"
import { describe, expect, it, vi } from "vitest"

import { buttonTheme } from "./buttonTheme"

// UI-BUTTON-20261201: lock the shared size/color contract and preserve native
// button behavior, including disabled/loading controls and portal confirmation.
describe("shared button presentation", () => {
  it("keeps compact targets readable and primary/danger text contrast sufficient", () => {
    expect(buttonTheme.Button.controlHeight).toBe(32)
    expect(buttonTheme.Button.controlHeightSM).toBe(28)
    expect(buttonTheme.Button.controlHeightLG).toBe(40)
    expect(buttonTheme.Button.contentFontSizeSM).toBe(14)
    const contrastOnWhite = (hex: string) => {
      const rgb = [1, 3, 5].map((offset) => parseInt(hex.slice(offset, offset + 2), 16) / 255)
        .map((channel) => channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4)
      return 1.05 / (rgb[0] * 0.2126 + rgb[1] * 0.7152 + rgb[2] * 0.0722 + 0.05)
    }
    for (const color of [buttonTheme.Button.colorPrimary, buttonTheme.Button.colorPrimaryHover,
      buttonTheme.Button.colorLink, buttonTheme.Button.colorError, buttonTheme.Button.colorErrorHover]) {
      expect(contrastOnWhite(color)).toBeGreaterThanOrEqual(4.5)
    }
  })

  it("retains text labels, compact row actions and blocked button behavior", () => {
    const save = vi.fn()
    const blocked = vi.fn()
    render(<ConfigProvider theme={{ components: buttonTheme }} button={{ autoInsertSpace: false }}>
      <Space wrap size={8}>
        <Button type="primary" onClick={save}>保存</Button>
        <Button size="small" type="link" danger>禁用</Button>
        <Button disabled onClick={blocked}>删除</Button>
        <Button loading onClick={blocked}>处理中</Button>
      </Space>
    </ConfigProvider>)
    const saving = screen.getByRole("button", { name: "保存" })
    expect(saving.textContent).toBe("保存")
    fireEvent.click(saving)
    expect(save).toHaveBeenCalledOnce()
    expect(screen.getByRole("button", { name: "禁用" })).toHaveClass("ant-btn-sm", "ant-btn-link", "ant-btn-dangerous")
    fireEvent.click(screen.getByRole("button", { name: "删除" }))
    fireEvent.click(screen.getByRole("button", { name: /处理中/ }))
    expect(blocked).not.toHaveBeenCalled()
  })

  it("applies the same label and action hierarchy to portal modal buttons", () => {
    render(<ConfigProvider theme={{ components: buttonTheme }} button={{ autoInsertSpace: false }}>
      <Modal open title="按钮校准" okText="保存" cancelText="取消">表单内容</Modal>
    </ConfigProvider>)
    expect(screen.getByRole("button", { name: "保存" })).toHaveClass("ant-btn-primary")
    expect(screen.getByRole("button", { name: "取消" })).toHaveClass("ant-btn-default")
    expect(screen.getByRole("button", { name: "取消" }).textContent).toBe("取消")
  })
})
