# 本地开发与专项运维补充

启动与业务操作以[业务运行手册](business-runbook.md)为准。这里补充隔离测试、消息投递和原型维护。

## 启动

```powershell
$env:COREHR_DB_PASSWORD = "本地随机数据库密码"
$env:COREHR_BOOTSTRAP_TOKEN = "一次性随机初始化凭证"
./scripts/dev-business-up.ps1
```

## 访问

- 主管理员工作台：`http://127.0.0.1:5173/business.html`
- API文档：`http://127.0.0.1:8000/docs`

## 完整检查

使用会继承Compose数据库密码的可移植检查脚本：

```powershell
./scripts/check-business-portable.ps1
```

不要把初始化凭证、管理员密码或数据库密码提交到仓库。

## 后端集成测试（临时库）

优先使用上面的检查脚本。单独运行集成测试时，`TEST_DATABASE_URL` 必须指向库名含 `test` 的专用数据库，并先执行完整业务迁移；不要用业务库代替。

## 两种 Worker 不同

基础 Compose 自带的 `worker` 运行 `hris.modules.platform.task_worker`，负责后台任务。消息投递由单独的 `hris.modules.messaging.worker` 消费，不是同一个服务。需要投递站内消息时，在已配置好的业务栈中单独运行（常驻运行去掉 `--once`）：

```powershell
docker compose -f deploy/compose.yaml -f deploy/compose.business.yaml run --rm --no-deps api python -m hris.modules.messaging.worker --once
```

### 实时推送（SSE）

端点 `GET /api/v1/messaging/stream`，用现有 Bearer 令牌鉴权：

```powershell
curl.exe -N -H "Authorization: Bearer <token>" "http://127.0.0.1:8000/api/v1/messaging/stream"
```

- 只推送**本人**的消息；带 `Last-Event-ID` 头可从断点续传。
- 默认连接时长 **120 秒**，到时服务端主动断开，客户端应自动重连（前端已实现指数退避重连）。
- 并发连接上限：全局 20、单用户 3，超限返回 503。
- **不要用 `EventSource`**（无法带 `Authorization` 头），前端用 `fetch` + `ReadableStream` 消费。

## 外部产品调研约束（Moka 等）

> 产品决策人 2026-10-24 追加的硬约束。

- **可以点开 Moka 看界面与流程**（只读浏览，用于功能结构对标）。
- **不得保存、删除或提交任何信息**：不点任何保存 / 删除 / 提交 / 确认类按钮，不在 Moka 里新建或修改任何数据，不触发任何写操作。
- 调研产出只作为**分析输入**，按 `docs/design/antd-page-interaction-standard.md` §9 转成 coreHR 自己的需求与视觉方案，不复制对方代码、商标、图标资产或整页成品。

---

## Pencil 原型保存与评审

在 Pencil 中编辑目标画板，用当前连接提供的保存操作写回打开的文档；用画板截图核对布局。不再通过文本脚本解析或改写整个 `.pen`。登记画板 ID、版本、评审状态；待审不能视为已批准，更不能视为已上线。见[原型门禁](../adr/ADR-0005-pencil-prototype-gate.md)与[登记表](../review/pen-artboard-registry.json)。
