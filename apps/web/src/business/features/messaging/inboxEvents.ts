// PLT-HOME: 铃铛和工作台共享已读/推送刷新信号；计数始终以服务端返回为准。
export const inboxChanged = "corehr:inbox-changed"
export const notifyInboxChanged = (source: "bell" | "home" = "home") =>
  window.dispatchEvent(new CustomEvent(inboxChanged, {detail:source}))
