# coreHR 产品架构与运行架构

核对日期：2026-12-03。先看产品职责，再看这些能力在本地业务版里如何运行。沿用[旧版架构图](../archive/2026-12-03-doc-reconciliation/product-architecture.md)的系统上下文、模块、容器及数据边界视角；旧图中的端口、迁移版本和当期交付范围不是当前依据。完整目标与部署分档见[产品总体 PRD §5](../01-foundation/16-coreHR产品总体PRD.md)。

## 1. 产品总览：谁用什么，哪些能力共用

![coreHR 产品总览：管理端与候选人门户、业务套件、组织人事主数据及共享流程、平台内核；右侧为规划能力](diagram/product-overview.svg)

[查看高清 PNG](diagram/product-overview@2x.png)。这张图是产品职责图，不是微服务清单，也不是功能完成率图。

- **一套人事主数据**：组织、职位和任职由 Workforce Core 维护。招聘需求引用部门和职位；编制作为参考，不是发布招聘的强制门槛。候选人档案不等于员工档案。
- **一套审批能力**：例如，HR 在 ATS 提报招聘需求，BPMS 按配置办理审批，批准后由 HR 在 ATS 发布。流程中心管“怎么审”，招聘管理管“招什么、是否已发布”。生命周期同理；不表示考勤、薪酬的所有审批场景均已接入。
- **区分平台和业务**：身份权限、审计与任务属于平台；组织人事是必需的业务底座，不是数据库中间件。“可组合”是套件边界，不表示每个套件今天都可以独立热插拔。

## 2. 运行视图：哪些是进程，哪些只是模块

```mermaid
flowchart LR
    Admin["管理工作台"] --> Web["Web 开发服务"]
    Candidate["候选人浏览器 · PC / 移动"] --> Web
    Candidate --> Lan["可选：招聘门户 Nginx"]
    Web --> API["业务 API · FastAPI"]
    Lan -->|"仅代理候选人接口"| API
    API --> Pg[("PostgreSQL · 业务事实")]
    Worker["后台任务 Worker"] --> Pg
    Msg["消息投递 Worker · 单独启动"] --> Pg
    API -->|"就绪检查、授权状态缓存"| Redis[("Redis · 基础服务")]
```

工作台和候选人门户共用业务 API，不共用用户身份。部门、人事、ATS、BPMS 等路由在同一业务进程内装配；可选私有流程引擎通过工厂加载，不是新增一个流程服务器。独立招聘端口只发布招聘前台和候选人接口。部署依据：[基础 Compose](../../deploy/compose.yaml)、[业务覆盖配置](../../deploy/compose.business.yaml)、[门户代理白名单](../../deploy/careers-lan.conf)、[后台任务与消息投递说明](../implementation/current-runbook.md)。

## 3. 数据边界：迁移输入不等于第二业务库

```mermaid
flowchart LR
    Source[("旧 EHR / MySQL")] -.->|"离线取样与映射，不是在线依赖"| Mapping["来源对照与受控导入"]
    Mapping -->|"仅写已支持且通过校验的数据"| Core[("coreHR / PostgreSQL")]
    Core --- HR["组织、雇佣及任职历史"]
    Core --- ATS["候选人、简历及历次投递"]
    Core --- Ops["流程、考勤、审计等业务记录"]
```

右侧是同一业务库里的不同记录，不是三套数据库。**审计日志不能替代有生效日期的业务历史；当前简历也不能替代某次投递所留的版本。** 该图不表示旧系统全量数据已经迁入。

## 4. 实现核对入口

| 入口或服务 | 实际职责 | 实现依据 |
|---|---|---|
| 管理端 | 组织管理、人员中心、招聘管理、五类生命周期台账、流程中心、考勤及治理等；菜单受权限和模块授权影响 | [菜单](../../apps/web/src/business/navigation.ts)、[页面装配](../../apps/web/src/business/AppShell.tsx) |
| 候选人门户 | 独立招聘前台，支持 PC／移动；公开的职位、校招和运营内容与需要候选人身份的简历、投递、进度等区分。不是员工自助门户 | [前台](../../apps/web/src/careers/)、[业务版容器定义](../../deploy/compose.business.yaml) |
| 业务 API | 同一 FastAPI 进程装配平台、组织人事、招聘、审批、考勤等路由。流程中心管理表单／定义版本，经业务适配器调用流程运行时，不要求各业务启动独立流程服务 | [启动入口](../../apps/api/src/hris/business_main.py)、[业务路由](../../apps/api/src/hris/api/business_router.py)、[流程中心操作指南](../requirements/BPMS/BPMS-20261201-operation-guide.md) |
| 运行时授权 | 公开流程引擎壳允许其读操作，拒绝引擎写操作；安装私有实现时由同一工厂解析，模块授权仍独立检查。不能以「看见页面」推定可以发起、审批或写入 | [解析工厂](../../apps/api/src/hris/modules/workflow/engine.py)、[公开实现](../../apps/api/src/hris/modules/workflow/demo_engine.py)、[可选 overlay](../../deploy/compose.enterprise.yaml) |
| 数据和后台作业 | PostgreSQL 为业务主库；Compose 配有 Redis 和独立 worker。旧 EHR 的 MySQL 是迁移输入，不是可切换的运行主库 | [基础服务](../../deploy/compose.yaml)、[迁移边界](../adr/ADR-0002-ehr-source-migration-boundary.md)、[迁移目录](../../apps/api/alembic/versions/) |

管理端与候选人前台均使用业务 API，但候选人身份不等于管理员账号。默认主机端口和可选招聘门户的局域网绑定分别见基础与业务 Compose 配置；不要将管理端或数据库一并暴露。业务日期按 UTC+8 解释，不改变时间戳的存储约定。

各模块的鉴权、幂等键、版本检查、原因和审计字段由对应接口分别规定，并非每个写操作都要求同一组参数。MySQL／Oracle 生产兼容、多租户、员工移动门户、异地高可用和高并发指标仍不能从这套开发配置推断为已交付。
