```text
                                                              ▒▓▓▒     ░▓▓▓   ▓▓▓▓▓▓▓▓▒░
                                                              ▒██▓     ░███   ████▓█████▓
     ░▒▓▓▓▓▓▓░     ░▒▓▓▓▓▓▒      ▒▓▓░░▒▓▓▓▒░      ░▒▓▓▓▓▒░    ▒██▓     ░███   ███▒   ░███▒
   ░▓████▓▓██▒    ▓████▓████▓    ▓█████▓▓███▒   ░███▓▓▓███▓   ▒██▓     ░███   ███▒   ░███▒
   ███▓          ▓██▓░   ░███▓   ▓███▒   ▒███   ███░    ▓██▓  ▒████████████   ███▓▓▓▓███▒
  ▒███          ░███░     ▒███   ▓██▓     ░░░  ▒███▓▓▓▓▓████  ▒███▒▒▒▒▒▓███   ████▓███▓░
  ▒███          ░███░     ▒███   ▓██▓          ▒███▒▒▒▒▒▒▒▒▒  ▒██▓     ░███   ███▒  ▓███░
  ░███▓░         ███▓    ░███▒   ▓██▓          ░███░          ▒██▓     ░███   ███▒   ▓███
     ░█████▓███▒═▬▬░▓████▓████▒═─══▓██▓           ░████▓▓▓▓▓█   ▒██▓     ░███   ███▒    ████
     ░▒▓▓▓▓▓▒░     ░▒▓▓▓▓▒░      ▒▓▓▒             ░▒▓▓▓▓▓▒▒   ░▓▓▒      ▓▓▓   ▒▓▓░    ░▓▓▓▒
```

*by Miller_PRC*

# coreHR

面向企业内部使用、按产品化方式建设的 HRIS。项目采用 AI Native Coding 方式开发，当前以 PostgreSQL、FastAPI、React 和 Ant Design 为技术基线。

## 当前状态

本项目是可运行的工程 MVP，不代表生产替换已验收。当前工作台按组织、人员、招聘、流程中心、员工生命周期、考勤等职责划分；菜单还受账号权限和模块授权影响。面向候选人的招聘门户是独立入口，不是员工自助。

### 已落地能力与入口

| 去哪里 | 当前能做什么 |
|---|---|
| 组织管理、人员中心 | 维护部门、职位、基础资料及编制；在人员中心维护员工档案、按时点查看任职、查询组织通讯录与汇报关系。 |
| 工作台 | 按接收时间查看和办理本人待办、读取消息；「我的申请」单独查看本人发起的流程。 |
| 招聘管理 | 招聘需求、应聘记录、候选人、面试管理、Offer 管理、基础资料。应聘记录可按环节筛选；面试、Offer 入口分别跟进该环节的投递。 |
| 流程中心、员工生命周期 | 流程中心配置表单、流程画布及审批；入职、转正、调动、离职、合同管理分别呈现业务台账。工作流执行取决于所部署的引擎。 |
| 考勤、数据治理、平台 | 规则与排班、打卡、假期余额、日报/月报、期间冻结；另有受控导入、账号与权限、操作日志、授权管理。 |
| 候选人门户（PC/移动） | 浏览社招/校招职位，登录后维护简历、投递和查看进度/站内信。公开浏览、演示登录有部署前提，见[门户指南](docs/requirements/ATS/ATS-候选人门户与校招批次验收.md)。 |

当前实现与未验收边界见[文档与功能核对记录](docs/review/document-function-audit-2026-12-03.md)。8 月复验报告只记录当时的版本。

### 界面预览

候选人门户是独立入口，桌面端与移动端分别适配；后台按画板组织工作区。

**候选人门户 · 移动端**

<img src="./docs/images/careers-portal-mobile-jobs.jpg" width="320" alt="候选人门户移动端职位列表" />

**候选人门户 · 桌面端**

![候选人门户首页](./docs/images/careers-portal-home.jpg)

| 汇报关系图 | 授权管理 |
|---|---|
| ![汇报关系图](./docs/images/reporting-graph.jpg) | ![授权管理](./docs/images/license-management.jpg) |

### 尚未宣称完成

- 未配置真实审批图时，只能验证通用流程能力，不能宣称企业审批链完成。
- 未配置企业考勤细则时，日报/月报仅用于技术验收，不能进入正式薪酬。
- 已开放八类非敏感现状主数据的批量导入、校验报告和有效快照导出，以及职务维度、职务、组织的向前追加历史版本导入；企业正式码表仍待输入。人员关系层、任职、编制等完整迁移、任意倒插历史、历史导出及批次回滚仍未完成。
- 尚未固化企业自动计提/跨年结转公式，也未完成真实打卡设备连接器、合同正式字段、附件归档和电子签章规则。
- 尚未完成一万人同时打卡、查询考勤或薪酬的容量验证。
- MySQL、Oracle、多租户和应用服务器中间件兼容性延后到第五阶段评估。

## 授权与商业使用

> **本软件不是 OSI 认可的开源软件。** coreHR 采用自研的
> [coreHR Sustainable Use License v1.0](./LICENSE)（源码可见，Source Available），
> 不是 MIT / Apache-2.0 等 OSI 开源许可证。第三方组件各自适用其原始许可证，
> 清单与协议兼容性结论见 [NOTICE](./NOTICE)。

### 社区版能做什么

- 源码可见范围和使用条件以 [LICENSE](./LICENSE) 为准。数据读取仍需满足登录、角色权限和数据范围要求；公开招聘入口只提供允许公开的内容。
- 平台按模块控制授权，不是全站禁止写入。考勤、流程、生命周期和治理等受控模块需区分路由授权与底层引擎：开发配置的路由开关默认关闭，不等于获得商业授权，也不会令公开流程引擎具备写能力。Workforce Core 与绩效属于免费层。

### 商业版解锁什么

- 按**模块授权**解锁上述模块的写能力（License Token 的 `entitlements` 逐模块授予
  read / write），授权范围外的模块读取能力仍然开放。
- 本机可选私有包提供流程引擎实现；授权范围、软件是否已交付并部署是两回事。不要将授权路线图中的考勤、生命周期和治理拆包目标视为本仓库均已提供。
- 授权以 **Ed25519 离线签名**的 License Token 授予，验证过程**不需要联网**，
  私有化离线部署不受影响。

### 如何申请

- 商业授权、签发流程与部署步骤见仓库根目录的 [LICENSE](./LICENSE) 第 11 节
  与 [Open Core 开源发布与模块级授权实施计划](./docs/implementation/open-core-licensing-plan.md)。
- 提交贡献前请先阅读 [CONTRIBUTING.md](./CONTRIBUTING.md)。
- 源码版权头由 `node scripts/check-license-header.mjs` 守卫；批量补头用
  `node scripts/apply-license-header.mjs`。

## 技术栈

- PostgreSQL 16
- Redis 7
- Python / FastAPI / SQLAlchemy / Alembic
- React / TypeScript / Vite / Ant Design
- Docker Compose

## 快速开始

详细步骤以[业务切片运行手册](./docs/implementation/business-runbook.md)为准。

PowerShell：

```powershell
$env:COREHR_DB_PASSWORD = "本地随机数据库密码"
$env:COREHR_BOOTSTRAP_TOKEN = "一次性随机初始化凭证"
./scripts/dev-business-up.ps1
```

Linux 或 macOS：

```bash
export COREHR_DB_PASSWORD="本地随机数据库密码"
export COREHR_BOOTSTRAP_TOKEN="一次性随机初始化凭证"
./scripts/dev-business-up.sh
```

启动脚本会构建容器、等待 PostgreSQL 和 Redis 就绪、启动 API 与 Web，并执行数据库迁移。首次启动后还需按照运行手册初始化主管理员。

## 访问地址

- 主管理员工作台：<http://127.0.0.1:5173/business.html>
- 项目建设状态：<http://127.0.0.1:5173/>
- 候选人招聘门户：<http://127.0.0.1:5173/careers.html>；可选独立端口部署见[业务运行手册](docs/implementation/business-runbook.md)。
- API 文档：<http://127.0.0.1:8000/docs>
- 服务就绪状态：<http://127.0.0.1:8000/health/ready>

## 验证与停止

运行完整业务检查：

```powershell
./scripts/check-business-portable.ps1
```

检查会使用并自动清理独立临时测试库，运行全部后端数据库集成测试，不会读写现有业务数据；任一步失败都会返回失败码。

停止本地服务：

```powershell
./scripts/dev-down.ps1
```

停止服务不会删除 PostgreSQL 数据卷。

## 目录结构

```text
apps/api/                FastAPI 服务、业务模块、迁移和后端测试
apps/web/                React 管理端、候选人门户、状态页和前端测试
deploy/                  Docker Compose 与环境变量示例
docs/01-foundation/      产品总体PRD、功能文档规范、阶段规格和决策记录
docs/archive/            已被新基线替代但仍需追溯的历史文档
docs/adr/                架构决策记录
docs/delivery/           阶段交付回执
docs/implementation/     实施计划与运行手册
docs/review/             实现、架构和文档符合性审查
scripts/                 启动、停止和自动检查脚本
```

## 文档入口

- [正式文档目录](./docs/01-foundation/00-正式文档目录.md)
- [coreHR 产品总体 PRD（父级权威入口）](./docs/01-foundation/16-coreHR产品总体PRD.md)
- [模块功能需求文档规范](./docs/01-foundation/17-模块功能需求文档规范.md)
- [当前产品架构图、运行拓扑与数据边界](./docs/architecture/product-architecture.md)
- [平台内核架构适配审查（2026-08-18 快照）](./docs/review/platform-kernel-architecture-fit-review-2026-08-18.md)
- [foundation文档重新定基线报告](./docs/review/foundation-document-rebaseline-2026-08-18.md)
- [第一阶段需求规格](./docs/01-foundation/01-第一阶段需求规格.md)
- [第二阶段需求规格](./docs/01-foundation/12-第二阶段需求规格.md)
- [第三阶段需求规格](./docs/01-foundation/14-第三阶段需求规格.md)
- [项目决策](./docs/01-foundation/03-项目决策.md)
- [代码结构与编码规范](./docs/01-foundation/10-代码结构与编码规范.md)
- [Ant Design页面与交互载体规范](./docs/design/antd-page-interaction-standard.md)
- [历史foundation文档归档](./docs/archive/2026-08-18-foundation-rebaseline/README.md)
- [一至三阶段整体 Review 报告（2026-08-12 快照）](./docs/review/phase-1-3-overall-review-2026-08-12.md)
- [一至三阶段工程复验记录（2026-08-13）](./docs/review/phase-1-3-engineering-reverification-2026-08-13.md)
- [一至三阶段实现符合性审查（前一快照）](./docs/review/phase-1-3-implementation-conformance-review.md)
- [一至三阶段整体 Review 指南](./docs/review/phase-1-3-user-review-guide.md)
- [第一阶段人员档案实施 Review](./docs/review/phase-1-personnel-record-implementation-review-2026-08-12.md)
- [企业输入包 01：主数据与稳定编码对照](./docs/input-packs/01-master-code-mapping.md)
- [一至三阶段企业输入顺序](./docs/input-packs/00-enterprise-input-sequence.md)
- [已确认首个样本：职务体系与职务目录](./docs/input-packs/04-job-architecture-input.md)
- [人员档案字段验收（已实现，待业务 UAT）](./docs/input-packs/05-personnel-record-field-acceptance.md)
- [人员档案字段实施计划](./docs/implementation/personnel-record-field-delivery-plan.md)
- [ADR-0004：人员敏感字段应用层保护](./docs/adr/ADR-0004-personnel-sensitive-field-protection.md)
- [人员敏感字段密钥运行手册](./docs/implementation/personnel-sensitive-key-runbook.md)
- [人事流程图与审批规则输入包](./docs/input-packs/06-hr-workflow-input.md)
- [考勤、班次与假期规则输入包](./docs/input-packs/07-attendance-rule-input.md)
- [打卡来源与接口契约输入包](./docs/input-packs/08-punch-interface-input.md)
- [部署、安全、备份与容量验收输入包](./docs/input-packs/09-nonfunctional-acceptance-input.md)
- [旧EHR完整字典处置与coreHR映射基线](./docs/input-packs/03-ehr-lookup-full-extraction-and-mapping.md)
- [企业输入包 02：合同/协议正式字段与附件规则](./docs/input-packs/02-contract-agreement-fields-and-attachments.md)
- [第一阶段数据治理导入交付回执](./docs/delivery/P1-DATA-GOVERNANCE-IMPORT.md)
- [第一阶段组织历史版本导入交付回执](./docs/delivery/P1-ORGANIZATION-VERSION-IMPORT.md)
- [组织历史版本导入 Review 报告](./docs/review/organization-version-import-review-2026-08-13.md)
- [第一阶段有效日期职务体系交付回执](./docs/delivery/P1-JOB-ARCHITECTURE.md)
- [第三阶段考勤期间冻结交付回执](./docs/delivery/P3-ATTENDANCE-PERIOD-FREEZE.md)
- [第三阶段假期余额交付回执](./docs/delivery/P3-LEAVE-BALANCE.md)
- [第二阶段合同/协议生命周期交付回执](./docs/delivery/P2-CONTRACT-LIFECYCLE.md)
- [第一至第三阶段首批交付回执（历史快照）](./docs/delivery/P1-P3-BATCH-A.md)
- [待确认问题](./docs/01-foundation/99-待确认问题.md)

## 数据与安全

- 不提交密钥、Personal Access Token、`.env`、真实人员数据、本地数据库或构建产物。
- 示例配置只用于本地开发；生产环境必须使用独立强密码、HTTPS 和受控的凭据管理方式。
- 导入企业数据前必须完成脱敏、字段映射和校验规则确认。
- “数据治理”入口当前接收十一类受控导入任务：八类现状主数据（含 Person 非敏感基础层）和三类向前追加历史版本；单批最多 1000 行，未知列和人员敏感字段会被拒绝。
