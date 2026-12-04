// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// PLT-HOME: 铃铛和工作台共享已读/推送刷新信号；计数始终以服务端返回为准。
export const inboxChanged = "corehr:inbox-changed"
export const notifyInboxChanged = (source: "bell" | "home" = "home") =>
  window.dispatchEvent(new CustomEvent(inboxChanged, {detail:source}))
