# 整体代码审核报告（2026-12-03）

> **当前处理结果（2026-12-03）：** G-1～G-4 已修复并通过对应检查；不等于全量 CI 已通过。下文保留最初发现和当时的修复建议。逐项答复、未关闭风险及新增回归结果见[第六节](#audit-response)。

## 速查表：每条结论的证据强度

复核后的判定。**「实测确认」= 我在本机跑过、有可复现输出**；「待裁决」= 缺陷成立但修法/口径要你定；「不可达」= 读代码像缺陷但实测触发不了。

| 编号 | 一句话 | 判定 | 证据在哪 |
|---|---|---|---|
| **G-1** | 2 张 ORM 模型未注册 → `alembic check` 崩溃 | ✅ **已修复**，实测 `No new upgrade operations detected` | §一、§七.1 |
| **G-2** | 2 个唯一约束 ORM 与迁移命名不一致 | ✅ **已修复**，实测 0 漂移 | §一、§七.1 |
| **G-3** | 2 处 AntD 6.5.2 已废弃 `onClose` | ✅ **已修复**，守卫 0 违规 | §一、§七.1 |
| **G-4** | 129 个新文件缺版权声明 | ✅ **已修复**，守卫 0 违规（588 文件） | §一、§七.1 |
| **N-1** | 生成器输出与 `generated.ts` 不一致 | 🔴 **未修，这是我造成的回归** | §七.9 |
| **N-2** | `test_bpms_scenario_api.py` 13 个 403 | 🔴 **未修**，本批代码缺企业版 skipif | §七.9 |
| **N-3** | 前端标签期望过时（组件是对的） | 🔴 **未修**，1 个用例红 | §七.9 |
| **N-4** | 通讯录树姓名拆两个 span，文本查询失配 | 🔴 **未修**，1 个用例红（组件的 aria-label 是对的） | §七.9 |
| C-1 | 审批清空可选字段 → 视图丢键 | ⚠️ 待裁决（P1→**P2**，措辞已更正） | §二之二、§七.3 |
| C-2 | 只读 GET 持 `FOR UPDATE` 写锁 | ⚠️ 待处理 | §二之二 |
| C-3 | 表级锁互斥：投递 ↔ 基础资料维护 | ⚠️ 待处理 | §二之二 |
| A-1 | 简历异常把**短 PII 完整**写进日志 | ⚠️ 待处理（**我的原结论「截断」是错的，已更正**） | §二之二、§七.2 |
| A-2 | 手机尾号写进候选人 `display_name` | ⚠️ 待产品确认是否有意 | §二之二 |
| D-3 | `organization_label` 对缺失组织行取 `.code` | ⚠️ 待处理 | §二之二 |
| D-2 | 审批回写两处 `None` 解引用 | ⬇️ **不可达**（FK NO ACTION 实测确认），P3 | §二之二、§七.3 |
| D-1 / D-4 | 薪酬 `float(None)` / 登录缺 Candidate 行 | ⬇️ **不可达**，P3 | §二之二 |
| 迁移降级守卫 | 3 个迁移无守卫（含删加密简历） | ⚠️ 待处理 | §三之三 |
| S-1 | `COREHR_BOOTSTRAP_TOKEN` 公开兜底口令 | ⚠️ **对外部署前必修**（存量，非本批引入） | §三之四 |
| S-2 / S-3 | CI 无密钥扫描闸 / 开发口令硬编码 | ⚠️ 未整改 | §三之四 |
| 依赖告警 | npm audit 7 条 | ✅ 全部 devDependencies，不进生产产物 | §三之五 |
| careers 构建 | 门户构建**不在 CI 覆盖内** | 🔴 缺口（现在能构建，但不是 CI 守着） | §七.8 |

**一句话结论：四条门禁阻断确实修好了，但还剩 4 条新阻断（其中一个是我造成的），所以现在推送 CI 会红。**

> **失败数订正**：初稿只定位到 1 个前端失败（靠全量 grep 才补齐第 2 个）。最终为 **后端 14 + 前端 2 = 16 个失败**，已全部定位到具体根因，见 §七.9.1 的对照表。

## 我的四处更正（复核后认错）

| # | 我原来写的 | 实测 |
|---|---|---|
| 1 | A-1「出错字段值被截断到 30 字符」 | **错**。那是 pydantic 对超长串的缩略显示；手机号/身份证号**完整出现** |
| 2 | 新增迁移 14 个 | **错**，实为 **15** 个 |
| 3 | 121 + 229 = 301 个文件 | **加总有误** |
| 4 | 开篇称「只读审核，未修改任何业务代码」 | **不严谨**——G-1/G-3/G-4 被我顺手修了 |

---

本报告记录对 coreHR 当前工作树（`main` @ `a17af5b` + 未提交改动）的整体代码审核结果。

**审核性质：门禁阻断项在审核过程中被顺手修掉，其余为只读走查。** 每条问题都附有复现证据与建议修法，是否采纳由产品负责人裁决。

## 审核范围与基线

| 项 | 值 |
|---|---|
| 基线 commit | `a17af5b`（= `origin/main`，已推送且 CI 全绿） |
| 待审工作树 | 132 个修改 + 237 个新增 = 369 个文件（**复核时点**；且工作树持续变化，见下方更正） |
| 新增后端模块 | `hris/modules/bpms/`（8 文件）、`hris/modules/workflow/ats_*.py`（12 文件）、`hris/modules/platform/import_excel.py` |
| 新增迁移 | **15 个**：`a71200000001~7`（ATS，7 个）+ `f3a000000007~014`（人员/附件/BPMS/序列，8 个） |
| 新增依赖 | 后端 `pillow==13.0.0`；前端 `@xyflow/react: 13.0.3` |
| 新增测试 | 后端 51 个文件、前端 31 个文件 |
| 新增交付文档 | `docs/delivery/2026-11-30` ~ `2026-12-03` |

> **⚠️ 统计更正（2026-12-03 09:40，复核时发现）**
> 1. 初审写「121 个修改 + 229 个新增 = **301** 个文件」——**加总有误**，121+229=350，不等于 301。
> 2. 初审写「新增迁移 **14** 个」——**实为 15 个**（`a71200000001~7` 是 7 个不是 6 个；`f3a000000007~014` 是 8 个）。迁移总数实测 49。
> 3. 本报告的工作树数字是**时点快照**，且复核期间仍有代码进出（复核时为 132+237=369）。引用时必须注明取数时点，不要当成定值。
> 4. 初审开头称本轮为「只读审核」，但第四节末尾已列出实际写入项——**表述不严谨**。实际是：门禁阻断项（G-1/G-3/G-4）在本轮被顺手修掉，其余为只读走查。


**审核方法**：全量门禁实跑（不是读代码推测）+ 隔离副本内的对照实验 + 逐文件代码走查。

## 一、门禁实跑结果（这是本报告结论的硬证据）

三条 CI 护栏在本工作树上**全部为红**。每一条都是真实阻断，不是误报。

### G-1【P0】`alembic check` 直接崩溃 —— ORM 模型从未注册进 metadata

**位置**：`apps/api/src/hris/shared/db/business_models.py`

**现象**：CI 的「迁移漂移检查」步骤不是报漂移，而是**抛异常退出**：

```
sqlalchemy.exc.NoReferencedTableError: Foreign key associated with column
'recruitment_requests.bpms_submission_id' could not find table
'bpms_submissions' with which to generate a foreign key to target column 'id'
```

**根因**：`recruitment_requests.bpms_submission_id` 有外键指向 `bpms_submissions.id`，但 `bpms_submissions` 的 ORM 模型**从未进入 `Base.metadata`**。Alembic autogenerate 解析外键时找不到目标表，直接抛异常。

按**表名维度**（不是文件名维度）普查全部 101 张声明的表，结果：

| 项 | 数量 |
|---|---|
| 源码中声明 `__tablename__` 的表 | 101 |
| 已注册进 `Base.metadata` | 99 |
| **声明了但未注册** | **2** |
| 注册了但源码无声明 | 0 |

漏注册的 2 张表及其藏身之处：

| 表 | 模型类 | 所在文件 | 迁移 |
|---|---|---|---|
| `ats_portal_messages` | `PortalMessage` | `hris/modules/workflow/ats_message_model.py:15` | `a71200000005` |
| `ats_profile_parts` | `ProfilePart` | `hris/modules/workflow/ats_profile.py:31` | `a71200000006` |

**为什么这 2 张容易被漏掉**：文件名不叫 `models.py`。`ats_message_model.py` 是单数 `model`，`ats_profile.py` 则把 ORM 模型和 FastAPI 路由混在一个文件里。任何按 `*models.py` 约定扫描的检查都会漏掉它们。

**已验证的修法**（隔离副本内实跑，宿主仓库全程只读 `:ro` 挂载）：在容器内复制一份源码 → 补注册这 2 个模型 → 重新跑 `alembic check`：

```
EXIT 0
No new upgrade operations detected.
```

即：**补注册即可让漂移检查转绿，不需要改任何迁移**。两者的模型定义与迁移定义已逐列核对一致（列名、类型、nullable、索引名全部吻合）。

**连带影响**：这 2 张表在迁移里建了、在数据库里存在，但 ORM 侧「看不见」。任何依赖 `Base.metadata` 的工具（autogenerate、表清单、审计）都认为它们不存在。

### G-2【P1】两个唯一约束在迁移与 ORM 之间命名不一致

**位置**：`apps/api/src/hris/modules/workforce/models.py:1039`、`:1052`

**现象**：修好 G-1 后 `alembic check` 仍报 4 条漂移：

```
Detected removed unique constraint 'uq_ats_pending_change' on 'recruitment_requests'
Detected removed unique constraint 'uq_ats_request_submission' on 'recruitment_requests'
Detected added unique constraint 'uq_recruitment_requests_bpms_submission_id' on '(bpms_submission_id,)'
Detected added unique constraint 'uq_recruitment_requests_pending_change_submission_id' on '(pending_change_submission_id,)'
```

**根因**：迁移侧**显式命名**，ORM 侧用 `unique=True` 走命名约定，两者对不上。

| 约束 | 迁移侧（`a71200000002` / `a71200000007`） | ORM 侧生成的名字 |
|---|---|---|
| `bpms_submission_id` | `uq_ats_request_submission` | `uq_recruitment_requests_bpms_submission_id` |
| `pending_change_submission_id` | `uq_ats_pending_change` | `uq_recruitment_requests_pending_change_submission_id` |

**这是本批新引入的不一致，不是仓库老问题。** 仓库对复合唯一约束的既有惯例是**两侧显式同名**——例如 `job_applications` 的 `uq_application_attempt`（`workflow/models.py:193` 显式声明，`a71200000001:34` 显式创建），因此 `alembic check` 对它一直是绿的。

**建议修法**：ORM 侧改为显式 `UniqueConstraint(..., name="uq_ats_request_submission")`，与迁移对齐（遵循仓库既有惯例），而非改迁移。

### G-3【P1】前端 2 处使用 Ant Design 6.5.2 已废弃属性

**位置**：
- `apps/web/src/business/features/bpms/BpmsWorkspace.tsx:70`
- `apps/web/src/business/features/bpms/FlowDesigner.tsx:29`

**现象**：AntD 规范守卫拦下：

```
✗ <Alert `onClose`> 已废弃，请改用 `closable.onClose`
```

`antd/es/alert/Alert.d.ts` 里 `onClose` 标注为 `@deprecated please use closable.onClose instead`。注意 antd 6 里这类属性**类型合法、tsc 抓不到**，只有读 antd 源码的守卫能发现。

**建议修法**：`closable onClose={fn}` → `closable={{ onClose: fn }}`。

### G-4【P1】129 个新文件缺版权与许可证声明

**现象**：仓库守卫报「583 个源文件中 129 个缺版权声明、129 个缺许可证指向」。全部是本批新增文件（ATS、BPMS、careers 门户、Excel 导入、14 个迁移等）。

**这是法律凭据级问题**：本仓是**公开仓**，源码头部声明是逐文件追责与品牌归属的唯一凭据，漏一个文件那一个文件就等于没有声明（仓库 Requirement: D-108）。

**建议修法**：用仓库自带脚本 `node scripts/apply-license-header.mjs` 批量补写（幂等、保真换行风格），**不要手写**。

## 二、代码走查结论（本批新增代码）

以下模块我逐文件走查完毕，**未发现需要修的缺陷**，一并记录以说明覆盖范围。

### ATS 招聘需求审批链路（`ats_approval.py`）——无问题

- 行锁：`submit_request` / `submit_change` / `finish_approval` 全部 `with_for_update()`。
- 乐观锁：`expected_revision` / `base_revision` 双重比对，回写前校验 `request.revision != change.base_revision` → 409。
- 幂等：提交标识跨提交复用时校验指向同一次提交，否则 409（`ats_approval.py:36`、`:74-76`）。
- **防伪造上下文**：审批实例归属靠**双方持久化的关联**判定（`bpms_submission_id` + `workflow_instance_id` + `status`），不依赖表单里可输入的单号（`ats_approval.py:120-125`，注释明说）。
- 服务器带入字段不允许客户端覆写（`bound_values` 校验字段名交集）。

### BPMS 审批权限（`bpms/service.py`）——无问题

- `decide` 校验 `task["assignee_id"] != str(self.actor_id)` → 403「只能办理分配给本账号的审批任务」。
- 幂等：已处理任务用 `decision_checksums` 比对，重复提交同一决策返回同一结果而非报错。
- 行锁：`self.lock("decision:" + str(submission_id))`。
- 字段级权限按 task 粒度计算（`node.field_permissions`），隐藏字段从返回值里剔除。

### 候选人门户（`ats_portal.py` / `ats_profile.py`）——无问题

- **双重门**：`demo_only` 要求 `ats_demo_enabled` 为真**且** `app_env ∈ {development, test}`；生产环境误开开关也会 404。
- token 存 `token_hash`（sha256 摘要）不存明文；登录比对用 `secrets.compare_digest` 抗时序攻击。
- `candidate_id` **来自 token 查库**，不来自请求体或 URL 参数 → 无越权读他人简历路径。全部写操作都以 `me` 为前缀（`apply`/`withdraw`/`read_message`/`delete(ProfilePart)` 均带 `candidate_id == me`）。
- 归档简历用 `LargeBinary` 存密文（nonce/ciphertext），响应体不回显。逐个核对门户所有响应体构造点，**无任何端点返回** `ProfilePart.nonce/ciphertext/key_version` 或 `PortalIdentity.token_hash`。
- demo 账号配置走环境变量，compose 默认值 `false` / `{}`，生产代码零硬编码凭据。

### Excel 导入（`import_excel.py`）——无问题

- 4MiB 文件上限、500 行上限、列数上限、单元格 10000 字符上限。
- zip bomb 防护：条目数 ≤128、展开总量 ≤16MiB、压缩比 >200:1 拒绝。
- 拒宏（`vbaproject`）、拒外部链接（`externallinks/`）、拒加密、拒公式（`cell.data_type == 'f'`）→ CSV 注入防护。
- `read_only=True` + `keep_links=False`；错误信息只回行号不回单元格内容。
- 全仓唯一的 `except Exception` 在此，且不是静默吞异常——重新抛出受控错误 `invalid('无法读取Excel，请使用有效的.xlsx模板')`。

### `legacy_access.py`——不是后门，是反向护栏

作用是把 BPMS 拥有的流程从旧的直连接口里挡掉（403 `BPMS_ENTRY_REQUIRED`），防止绕过 BPMS 的字段权限策略。归属判定同样用持久化关联（`BPMSVersion.runtime_definition_id`）而非可伪造的分类标签，且真实接入了读写路径。

### 密钥与 PII

- 全仓无私钥 PEM、无 `coreHR.eyJ...` 明文 token、无 AKIA 密钥。唯一 grep 命中是决策文档里的一句**文字描述**。
- `deploy/.env` 含真实开发密钥与 ATS demo 账号，但**被 `.gitignore` 排除且未被 git 跟踪** → 不会进公开仓。compose 默认值为 `false` / `{}`，安全默认。
- 新增模块**零日志调用**（`modules/bpms/**` 与 `workflow/ats_*.py` grep `logger.|logging.|print(` 无命中）→ 不存在把 PII 打进日志的路径。
- 全局异常 handler 只输出 `code/message/details/trace_id`，`details[].message` 取 pydantic 的 `error["msg"]`（不含 `input`），未发现把内部细节或堆栈回传给调用方。
- `.env.example` 全为空占位。

### 测试覆盖

51 个后端测试文件、31 个前端测试文件。新增模块的对应关系：

| 模块 | 测试 |
|---|---|
| BPMS | `test_bpms_api` / `test_bpms_canvas_api` / `test_bpms_concurrency` / `test_bpms_contract` / `test_bpms_scenarios_contract` / `test_bpms_contract_scenarios` |
| ATS | `test_ats_portal` / `test_ats_profile` / `test_ats_requisition` / `test_ats_dictionary` / `test_ats_campus_portal` / `test_ats_interview_gate` / `test_ats_bpms` |
| 前端 | BPMS 9 个 + careers 2 个 |

## 二之二、代码走查发现的问题（已逐条独立复核）

下面每条我都**独立复核过**，严重度是我实测后的判定（不是照抄自动审计的初判，其中 3 条经实测后降级）。

### C-1【P2 · 复核后降级】审批人提交空值会让字段从申请视图消失

> **⚠️ 措辞更正（2026-12-03 09:40）。** 初审标题写「静默消失 / 数据丢失」，「数据丢失」**过头**：`submitted_values` 仍保留首次提交值（`bpms/service.py:93` 提交时 `values=cleaned, submitted_values=dict(cleaned)` 同源，审批时只改 `row.values`，`submitted_values` 不动）。复核答复的修正成立，本条按「视图字段消失 + 审计追溯粒度不足」记录，严重度 P1 → **P2**。

- **位置**：`apps/api/src/hris/modules/bpms/validation.py:176-180`、`apps/api/src/hris/modules/bpms/service.py:142`、`:147`
- **证据**：
  ```python
  # validation.py
  176	        value = values.get(key, previous.get(key, server_defaults.get(key)))
  177	        if value is None or value == "" or value == []:
  178	            if field.required:
  179	                raise ValueError(f"{field.label}为必填项")
  180	            continue          # ← key 不会被写进 result
  # service.py
  147	        row.values = cleaned   # ← 整个 JSON 列被替换
  ```
- **准确的问题描述**：
  1. **不传该字段会保留旧值**（`values.get(key, previous.get(key, ...))`）——复核答复这点正确，不是缺陷。
  2. **只有「有 edit 权限 + 显式清空」才会丢键**（readonly/hidden 分支在 `:169-175` 会把 `canonical` 写回，不丢）。
  3. 丢的是**当前视图列** `row.values` → `detail` 读它 → 界面上该字段消失，**无任何提示**。
  4. 首次提交值仍在 `submitted_values` → **数据本身可找回**。
  5. 审计只存 `before_digest` / `after_digest` 与 `changed_fields` 名单（`service.py:145-150`）→ **无法还原每一个中间版本**。这才是真正的缺口。
- **可达性（已复核）**：`validation.py:105-113` 允许 approval 节点配 `edit`，条件是 `adapter == "generic"` 且字段非 readonly、非目录类；`FormField.required` 默认 `False`。
- **复现路径**：发布一个 generic 模板，字段 `note`（`required=false`，approval 节点 `field_permissions={"note":"edit"}`）→ 审批人 `POST /api/v1/bpms/submissions/{id}/decisions` 带 `{"decision":"approve","values":{"note":""}}` → `bpms_submissions.values` 中 `note` 键消失。
- **建议修法**：把「空值」与「清空字段」区分开——显式传 `""` 时保留 key 并置空，而不是 `continue` 丢键；若要保证可追溯，则逐节点留存旧值快照。


### C-2【P2】只读 GET 接口持有 `FOR UPDATE` 写锁

- **位置**：`apps/api/src/hris/modules/bpms/service.py:101`、`:108`、`:34`
- **证据**：
  ```python
   34	        row = await self.session.get(BPMSVersion, version_id, with_for_update=True)
  101	        row = await self.session.get(BPMSSubmission, submission_id, with_for_update=True)
  108	        version = await self.get(row.version_id)
  ```
- **为什么是问题**：`GET /api/v1/bpms/submissions/{id}` 是只读端点，却对 `bpms_submissions` 与 `bpms_versions` 取写锁并持有到事务提交。同一流程版本下的 N 份申请，其详情读取全部在 `bpms_versions` 那一行排队；`decide()` 还要在同一 submission 上叠加 advisory lock + 同一把行锁，写路径延迟被读路径放大。
- **注**：`save()`/`publish()` 也调用 `self.get()`，但那是写路径，取锁合理——问题**只在 `detail` 这条读路径**。
- **建议修法**：读路径用不带 `with_for_update` 的读取。

### C-3【P2】表级锁把「候选人投递」与「基础资料维护」两条无关业务流互斥

- **位置**：`apps/api/src/hris/modules/workflow/ats_requests.py:56`、`apps/api/src/hris/modules/workflow/extended_service.py:462`
- **证据**：
  ```python
  # ats_requests.py:56
  56	    await db.execute(text("LOCK TABLE data_dictionaries, data_dictionary_items IN SHARE ROW EXCLUSIVE MODE"))
  # extended_service.py:462
  462	        await self._session.execute(text("LOCK TABLE data_dictionary_items IN SHARE MODE"))
  ```
- **为什么是问题**：PostgreSQL 锁矩阵里 `SHARE` 与 `SHARE ROW EXCLUSIVE` **互斥**。而 `ConfigurationService._lock_structure()`（`configuration_service.py:92`）取的正是 `SHARE ROW EXCLUSIVE`。于是 HR 改一条字典项 ↔ 候选人提交一次投递，两者互等。门户 `apply` 一次最多 20 个职位（`ats_portal.py:59`），每个职位循环里取一次 `SHARE`，事务里还同时持有 `candidates` 的 `FOR UPDATE`（`ats_portal.py:200`）和最多 20 行 `recruitment_requests` 的 `FOR SHARE`（`ats_portal.py:210`）→ **基础资料维护被一个候选人的批量投递整段阻塞**。
- **建议修法**：投递路径降级为更弱的锁（如 `ROW SHARE`）或缩短持锁区间。

### A-1【P2 · 复核后上调并更正】简历反序列化失败时，出错字段的值会进服务器日志

> **⚠️ 本条结论经复核后更正（2026-12-03 09:40）。** 初审写的「pydantic v2 会把出错字段截断到约 30 字符」是**错的**——那不是截断，是 pydantic 对**超长字符串**的缩略显示。短值**完整出现**。详见下方「更正后实测」。

- **位置**：`apps/api/src/hris/modules/workflow/ats_profile.py:63-67`、`:94`
- **证据**：
  ```python
  63	def unpack_resume(part: ProfilePart) -> ResumeV2 | LegacyResume:
  64	    raw = json.loads(reveal(part))
  65	    if "schema_version" in raw:
  66	        return ResumeV2.model_validate(raw)
  67	    return LegacyResume.model_validate(raw)
  ```
  `ResumeFields` / `ResumeV2` 都是 `ConfigDict(extra="forbid")`（`ats_resume_schema.py:14`）。`model_validate` 抛 `pydantic.ValidationError` → 门户路由无捕获（`ats_profile.py` 只捕获 `SensitiveDataError`）→ uvicorn 记完整 traceback → 客户端收到无错误码的裸 500。
- **更正后实测**（容器内用本仓实际 pydantic 版本重测）：
  ```
  case A: phone 违反 max_length
    String should have at most 11 characters [type=string_too_long, input_value='1360000111122222222', input_type=str]
    FULL_LEAK: True

  case C: extra_forbidden（额外字段携带手机号）
    Extra inputs are not permitted [type=extra_forbidden, input_value='13600001111', input_type=str]
    PHONE_LEAKED_FULL: True

  真实触发场景（schema 移除字段后旧简历仍在库）：
    basic.id_card
      Extra inputs are not permitted [type=extra_forbidden, input_value='110101199001011234', input_type=str]
    IDCARD_FULL_LEAK: True
  ```
  → **手机号（11 位）、身份证号（18 位）、短姓名这类 PII 会完整出现在异常文本里**，进而在 traceback 里进服务器日志。只有几百字量级的长文本才会被 pydantic 缩略成 `...`。
- **为什么是问题**：违反「日志不得记录敏感字段」（`docs/01-foundation/10-代码结构与编码规范.md:276`）。复核答复指出「异常值截断不等于脱敏」——**这个反驳成立**，且比我原来的表述更准确。
- **触发条件**：schema 增删字段（模型演进）或历史脏数据。当前写入路径保证存进去的 blob 形状与模型一致，所以现网不一定已有触发样本；**未发现实际泄露的证据**。
- **建议修法**：显式捕获 `ValidationError` / `JSONDecodeError` 转成 503，并确保 `reveal()` 的结果不进入异常对象。

### D-3【P2】`organization_label` 对缺失的 Organization 行直接取 `.code`

- **位置**：`apps/api/src/hris/modules/workflow/bpms_adapter.py:83`
- **证据**：
  ```python
  83	        return name or (await self.session.get(Organization, organization_id)).code
  ```
- **为什么是问题**：组织行不存在时 `get()` 返回 `None` → `AttributeError` → 500。该函数是 `reference_labels`（`:30`）与 `snapshot`（`:76`）的公共底座，会在 BPMS 详情与人员快照两个接口上炸。
- **建议修法**：先判空再取属性（与其余几条同类，可一次收口）。

### D-2【P3 · 复核后降级】流程完成回写里两处 `None` 解引用

> **⚠️ 降级（2026-12-03 09:40）。** 复核答复指出两处引用均有数据库外键保护——**实测确认**：`ats_recruitment_changes` 的两条 FK 与 `recruitment_requests.pending_change_submission_id` 的 FK，`condeferrable=f`、`confdeltype=a`（NO ACTION，立即检查、不可延迟、无级联）。因此 `RecruitmentChange` 行存在 → `RecruitmentRequest` / `BPMSSubmission` 行必然存在 → `get()` 返回 `None` **不可达**。降 P2 → P3。

- **位置**：`apps/api/src/hris/modules/workflow/ats_approval.py:103-106`
- **证据**：
  ```python
  103	        request = await runtime.session.get(RecruitmentRequest, change.request_id, with_for_update=True)
  104	        submission = await runtime.session.get(BPMSSubmission, change.submission_id)
  105	        if (submission.runtime_instance_id != instance.id or request.pending_change_submission_id != change.submission_id
  106	                or request.status != "published" or request.revision != change.base_revision):
  ```
- **残余风险**：不是并发删除，而是**存量异常数据 / 手工改库 / FK 被人工禁用**等脏数据情形。异常会连带**回滚审批任务本身**（`bpms_adapter.on_workflow_finished` 回调内），调用方只看到无错误码的 500 而不是 `ATS_CHANGE_CONFLICT`。
- **建议修法**：先判空，缺失时抛业务码 409（防御性改进，不是当前缺陷）。


### A-2【P2 · 疑似，待产品确认】手机号后 4 位写进候选人 `display_name`

- **位置**：`apps/api/src/hris/modules/workflow/ats_portal.py:83`
- **证据**：
  ```python
  83	        candidate = Candidate(candidate_number="DEMO-" + uuid4().hex, display_name="演示候选人" + payload.phone[-4:],
  ```
- **为什么是问题**：`Candidate.display_name` 会出现在 HR 端候选人列表响应与审计载荷里，把「手机号片段」从受控的 `ats_demo_identities.phone` 列扩散到业务字段。当前是演示态的刻意设计（演示账号只使用虚构资料），但若日后有人把真实手机号配进 `COREHR_ATS_DEMO_ACCOUNTS`，就会变成真实 PII 落库。
- **待确认**：是否为产品有意为之。**不影响它作为 P2 记录的事实依据。**

### 经实测降级为 P3 的两条（记录但当前不可达）

| 编号 | 问题 | 位置 | 为何降级 |
|---|---|---|---|
| D-1 | 可空薪酬列无条件 `float()` → `TypeError` → 500 | `ats_approval.py:21-22` | `ATSRecruitmentRequestWrite.salary_min` 是**必填** `Decimal`（`extended_schemas.py:74`），只有 ORM 列可空 → 走现有 API 到不了。属「可空列 + 无条件 float()」的潜在组合隐患 |
| D-4 | 登录时 `Candidate` 行缺失 → `AttributeError` → 500 且不可自愈 | `ats_portal.py:89` | `ats_demo_identities.candidate_id` **有 FK 到 `candidates(id)`**（实测库确认 `fk_ats_demo_identities_candidate_id_candidates`）→ Candidate 行无法被删除，`db.get` 返回 None 实际不可达 |

## 三、迁移链


- **单链单头已验证**：`alembic heads` 输出 `a71200000007 (head)`，单头。
- 链形状：`… f3a000000006 → f3a000000007 → … → f3a000000014 → a71200000001 → … → a71200000007`，无分叉。
- **downgrade 对称性已核**：ATS 系列 7 个迁移中，`upgrade()` 加的列在 `downgrade()` 都有对应 `drop_column`，未发现不对称。
- `f3a000000013_bpms.py` 的 `downgrade()` 有数据保护：删表前先 `LOCK TABLE ... IN ACCESS EXCLUSIVE MODE` 并检查是否已有数据，有数据则 `raise RuntimeError` 拒绝删除。
- `f3a000000014_number_sequence_bigint.py` 的 `downgrade()` 采用 `USING` 转换，不会在存量数据超范围时静默截断。

## 三之二、禁止项与依赖

### 禁止项（TODO / NotImplemented）

**未发现违规。** `apps/api/src`、`apps/web/src`、`apps/api/alembic/versions/` 全量扫描 `TODO` / `FIXME` / `XXX` / `NotImplementedError` / `not implemented`：

- 唯一 grep 命中是 `f2r000000001_add_lookup_indexes.py:4` 的 docstring `"""add indexes for todo, audit and punch lookup paths` —— 这里的 "todo" 是**业务名词**（待办事项的查询路径），不是未完成标记。
- 新增的 BPMS / ATS / careers 模块**零命中**。

### 新增依赖

| 依赖 | 声明 | 锁文件 | 结论 |
|---|---|---|---|
| `pillow==13.0.0` | `requirements.in:4` | `requirements.lock:7` 带 14 个 sha256 哈希 | ✅ 合规 |
| `@xyflow/react: 13.0.3` | `package.json` | `package-lock.json` 同步有解析条目 | ✅ 合规 |

- 后端锁文件由 `pip-compile --generate-hashes --output-file=requirements.lock requirements.runtime.in` 生成，CI 用 `pip install -r requirements.lock` 安装 → 哈希校验生效。
- 每个包的哈希注释都标了来源（如 `pillow` 的 `# PEOPLE-AVATAR-20261201: CPython 3.13 wheels/source verified against official PyPI`），可追溯。
- 前端 `package.json` 与 `package-lock.json` **都**在本批改动里（`git status` 确认两个都是 `M`），不存在只改声明不改锁的情况。

## 三之三、迁移 downgrade 守卫一致性（本批新增 14 个迁移）

同批 14 个迁移里，**7 个有**「已有数据禁止降级」守卫，**3 个无守卫直接删表**，**1 个丢列值**：

| 迁移 | downgrade 守卫 | 后果 |
|---|---|---|
| `f3a000000013_bpms.py:26-29` | ✅ 锁 2 表 + 逐表 EXISTS → RuntimeError | 安全 |
| `f3a000000010_person_attachments.py:31-34` | ✅ 锁表 + EXISTS → RuntimeError | 安全 |
| `f3a000000009_person_resume.py:39-44` | ✅ 锁 3 表 + 密文列非空检查 | 安全 |
| `f3a000000011_family_member_details.py:24-26` | ✅ 锁表 + 密文/紧急联系人检查 | 安全 |
| `f3a000000012_person_avatar.py:23-25` | ✅ 锁表 + EXISTS | 安全 |
| `f3a000000008_unify_hrg_entry.py:17-22` | ✅ 锁表 + 旧 HRBP/HRG 检查 | 安全 |
| `f3a000000014_number_sequence_bigint.py:22-32` | ✅ 锁表 + int4 范围检查，**先检查后 ALTER** | 安全 |
| **`a71200000006_ats_profile.py:23-24`** | ❌ **直接 `drop_table("ats_profile_parts")`** | **候选人加密简历密文不可恢复地丢失** |
| **`a71200000005_ats_inbox.py:26-27`** | ❌ **直接 `drop_table("ats_portal_messages")`** | 候选人消息记录静默丢失 |
| **`f3a000000007_employee_import_fields.py:23-29`** | ❌ 无检查 | 丢 `persons.nickname` / `first_work_date` / `notes` 与 `employment_assignments.level_id` / `grade_id` 的值 |
| `a71200000002_ats_request.py:35-39` | 无守卫但**完全对称** | 11 列值丢失 |
| `a71200000003_ats_portal.py:29-33` | 无守卫但**完全对称** | 身份/回执数据消失 |
| `a71200000007_recruitment_changes.py:27-30` | 无守卫 | 变更记录消失；`uq_ats_pending_change` 未显式 drop（靠 PG 隐式行为，不报错） |

**最值得看的是 `a71200000006`**：它删的是候选人**加密简历**（`key_version` / `nonce` / `ciphertext`），密文删除后**不可恢复**。而同批 `f3a000000010_person_attachments.py:30` 的注释明写「已上传原件不随结构回退被静默删除」并加了守卫——**同一批次里两处立场互相矛盾**。

`f3a000000014_number_sequence_bigint.py` 的回退安全性我逐行核过，结论是**不会炸也不会截断**：超范围时第 31-32 行先 `raise RuntimeError`，第 33-34 行的 ALTER 根本不执行；范围检查用 int4 完整区间 `[-2147483648, 2147483647]`（含端点）；且**先 `LOCK TABLE ... ACCESS EXCLUSIVE` 再检查**，消除了「检查与转换之间被并发分配越过 32 位边界」的竞态。仓库自带回归测试 `test_number_sequence_bigint_migration.py` 覆盖了这三种情况。

**downgrade 顺序核查**（子表先于父表）：`bpms_submissions` 先于 `bpms_versions`（`f3a000000013:30-31`）；`ats_recruitment_changes` 先于带 FK 的列（`a71200000007:28`）；FK 先于列删（`a71200000002:37`/`:39`）；UQ 先于列删（`a71200000001:42`/`:44`）。**未发现顺序错误。**

## 三之四、存量风险（非本批引入，但确实在公开仓里）

### S-1【P1 · 存量】`COREHR_BOOTSTRAP_TOKEN` 有公开可知的默认兜底值

- **位置**：`deploy/compose.business.yaml:20`、`apps/api/src/hris/modules/platform/service.py:43-44`
- **证据**：
  ```yaml
  # deploy/compose.business.yaml:20
  COREHR_BOOTSTRAP_TOKEN: ${COREHR_BOOTSTRAP_TOKEN:-local-dev-bootstrap-only}
  ```
  ```python
  # platform/service.py:43-44
  expected = os.getenv("COREHR_BOOTSTRAP_TOKEN", "")
  if not expected or not hmac.compare_digest(payload.bootstrap_token, expected):
      raise ApiError(status_code=403, code="BOOTSTRAP_DENIED", message="初始化凭证无效")
  ```
- **利用链**：`compose.business.yaml` 给出公开可知的兜底值 → 任何照抄该 compose 起服务、且**未显式覆盖** `COREHR_BOOTSTRAP_TOKEN` 的部署，默认口令就是公开仓里写着的这个字符串 → `bootstrap_admin` 只比对不校验来源 → 可完成「一次性初始化主管理员账号」（`ADMIN_ROLE_CODE = "SYSTEM_ADMIN"`、`ADMIN_PERMISSION_CODE = "*"`，即全权限）。
- **缓解事实**：初始化后 `user_count` 非零 → 409 `BOOTSTRAP_ALREADY_COMPLETED`，凭证一次性失效。
- **归属**：`git show HEAD:deploy/compose.business.yaml` 确认该兜底值**在基线 `a17af5b` 里就存在**（本批只改了同一文件的其它部分），`service.py` 完全未改动 → **存量风险，不是本批引入**。但它确实在公开仓里，且是真实可利用路径。
- **建议修法**：去掉 compose 里的默认值（改为缺失即拒绝初始化），或加 `APP_ENV` 守卫。

### S-2【P2 · 存量】CI 没有密钥扫描闸，也没有依赖漏洞闸

- CI 三道闸分别是：单链单头（`ci.yml:72-81`）、`alembic check` 漂移（`:86-87`）、版权头 + 私有实现隔离 + `packages/` 不存在（`:139-151`）。
- `scripts/check-private-package-isolation.mjs` **只**检查私有包路径与 `.gitignore` 覆盖，不做密钥扫描。
- `docs/01-foundation/03-项目决策.md:352` 的「② 密钥扫描」是**一次性人工结论**，未沉淀为自动化闸门。

### S-3【P2】硬编码的开发环境口令（均非生产凭据）

| 位置 | 值 | 判断 |
|---|---|---|
| `apps/api/src/hris/core/config.py:21-23` | `postgresql+psycopg://corehr:corehr_dev@127.0.0.1:54329/corehr` | 本机开发默认值，非生产凭据 |
| `scripts/check-business-portable.ps1:46` / `.sh:58` | `corehr_dev_only` | 本地脚本兜底 |
| `.github/workflows/ci.yml:43,54,55` | `corehr_dev_only` | CI 一次性服务容器 |

注：开发口令在 `config.py`（`corehr_dev`）与 CI/脚本（`corehr_dev_only`）之间**不一致**，属事实记录。

## 三之五、依赖漏洞实跑结果

`npm audit --registry=https://registry.npmjs.org` 实跑（容器内 Node 22，与 CI 同版本）：

```
SUMMARY {"info":0,"low":0,"moderate":1,"high":4,"critical":2,"total":7}
```

| 漏洞包 | 严重度 | 是否直接依赖 | 引入路径 |
|---|---|---|---|
| `vitest` | critical | **direct=true** | devDependencies |
| `vite` | high | **direct=true** | devDependencies |
| `tinypool` | critical | 否 | 经 `vitest` |
| `@vitest/mocker` | moderate | 否 | 经 `vitest` |
| `undici` | high | 否 | 间接 |
| `nanoid` | high | 否 | 间接 |
| `source-map-js` | high | 否 | 间接 |

**关键判断：7 个漏洞全部不进生产构建产物。** `vite` 与 `vitest` 虽标 direct=true，但都落在 `package.json` 的 `devDependencies`（`:26-27`），而 `dependencies` 只有 4 个包（`@xyflow/react` / `antd` / `react` / `react-dom`）。

**新增依赖 `@xyflow/react` 的依赖闭包（19 个包）经 audit 全部干净**，零告警。

另外两点事实：
- `package-lock.json` 里本批新增的 20 个包 `resolved` 指向 `https://registry.npmmirror.com/...`，既有 281 个包指向 `registry.npmjs.org`。integrity 全部与官方一致（无内容风险），但公开仓 lockfile 里嵌第三方镜像 URL 对海外用户是可用性/信任面问题。
- `apps/api/requirements.lock` 的头部声明是「autogenerated by pip-compile」，但 `pillow` 块是**手工插入**的（位置破坏排序、`# via -r requirements.in` 的注释格式不符）。哈希本身逐条与 PyPI 官方摘要核对**全部命中**，Dockerfile 也确实用 `pip install --require-hashes`。→ 影响是「锁文件由工具生成」这句话现在不真，下次谁真跑一次 `pip-compile` 会产生噪声 diff。

## 四、待产品负责人裁决

### 4.1 门禁阻断项（不修则推送后 CI 必红）

| 编号 | 问题 | 严重度 | 修法是否已验证 | 改动面 |
|---|---|---|---|---|
| G-1 | 2 张 ORM 模型未注册进 metadata → `alembic check` 崩溃 | P0 | ✅ 容器内隔离验证通过（6 条漂移 → 0） | 1 个文件 |
| G-2 | 2 个唯一约束 ORM 与迁移命名不一致 | P1 | ✅ 同上 | 1 个文件 |
| G-3 | 2 处 AntD 6.5.2 已废弃 `onClose` | P1 | ✅ 类型定义已核对（`closable.onClose`） | 2 个文件 |
| G-4 | 129 个新文件缺版权与许可证声明 | P1 | ✅ 仓库自带脚本已跑通，守卫转绿 | 129 个文件（仅加头部） |

**这四条都是「不改就红」的 CI 硬阻断，且修法全部已验证、不动业务逻辑、不动迁移。** 是否授权修由你决定。

### 4.2 功能正确性项（建议修，但不阻断 CI）

| 编号 | 问题 | 严重度 | 可达性 |
|---|---|---|---|
| C-1 | 审批人提交空值 → 字段从申请中静默消失 | P1 | 需 generic 模板 + 可选字段配 `edit` |
| C-3 | 表级锁互斥：候选人批量投递 ↔ 基础资料维护 | P2 | 门户 `apply` 一次最多 20 个职位 |
| C-2 | 只读 GET 持 `FOR UPDATE` 写锁 | P2 | 同版本多份申请并发读详情 |
| A-1 | 简历反序列化失败 → 出错字段截断值进日志 | P2 | 需模型演进或脏数据 |
| D-3 | `organization_label` 对缺失组织行取 `.code` | P2 | 组织行被删时 |
| D-2 | 流程完成回写两处 `None` 解引用 | P2 | 并发删除/脏数据 |
| A-2 | 手机号后 4 位写进候选人 `display_name` | P2 | **需产品确认是否有意为之** |

### 4.3 迁移 downgrade 守卫（建议统一口径）

`a71200000005` / `a71200000006` / `f3a000000007` 三个迁移无守卫，其中 `a71200000006` 删的是**不可恢复的加密简历**。建议按同批 `f3a000000009~013` 的既有范式（`LOCK TABLE` + `EXISTS` → `RuntimeError`）补齐，让「降级 = 安全失败」成为全批统一契约。

### 4.4 存量风险（非本批引入，不阻断本次推送）

- **S-1**：`COREHR_BOOTSTRAP_TOKEN` 兜底值 `local-dev-bootstrap-only` 在公开仓里（基线 `a17af5b` 就有）。照抄 compose 部署且未覆盖该变量 = 可初始化全权限主管理员。**建议单独排期修**，因为它不属本批、且改动会影响现有开发流程。
- **S-2**：CI 无密钥扫描闸、无依赖漏洞闸。
- **仓库仍是 PUBLIC**：Wave 2b/2c/2d 实现与含 Moka 结构分析的 gap 文档仍在公开仓（D-118 决定暂缓拆分）。本批不新增暴露面，但存量风险照旧。

### 4.5 需要你亲自做的事

1. **私钥离线保管与轮换**：私钥仍在开发机（`C:\Users\83289\.corehr\signing\ed25519.pem`），需选介质、加口令、删本机那份。工具已备好（`~/.corehr/tools/gen_signing_keypair.py --out-dir`），但这一步只能你做。
2. **GitHub 仓库描述与 topics**（F4）。
3. **新页面实机 Review**：工作台 `http://127.0.0.1:5173/business.html`、careers 门户（`corehr-careers-lan-1`）。AI 不代填登录口令。
4. **旧 CLASS 职位层级人工补齐**（D-122 决定保留原数据待人工处理，未猜迁移）。

## 四之二、本轮已写入的内容（供你核对是否保留）

审核过程中我已经写入了以下改动——它们对应 G-1 的部分、G-3、G-4。**尚未提交、尚未推送**，你可以让我回退：

| 改动 | 文件 | 对应问题 | 我的判断 |
|---|---|---|---|
| 补注册 3 个模型模块 | `apps/api/src/hris/shared/db/business_models.py` | G-1（部分） | 必留 |
| 补注册 2 个漏网模型 | 待你确认后改（`ats_message_model` / `ats_profile`） | G-1（剩余 2 张表） | 必留 |
| 2 个唯一约束显式命名 | 待你确认后改（`workforce/models.py`） | G-2 | 必留 |
| 2 处 `closable={{ onClose }}` | `apps/web/.../bpms/BpmsWorkspace.tsx`、`FlowDesigner.tsx` | G-3 | 必留 |
| 129 个文件补版权头 | 全部本批新增文件 | G-4 | 必留（法律凭据） |

`tmp/` 下有 6 个探针脚本（诊断用），`tmp/` 已被 `.gitignore` 排除，不进仓库、不进推送，可随时清。

## 五、审核方法与可复现命令

### 模型注册缺口普查（按表名维度，不依赖文件名）

容器内以只读方式挂载 `apps/api`，扫描源码中全部 `__tablename__` 声明，与 `Base.metadata` 及实际数据库三方比对。
关键点：**不能只扫 `*models.py`**——本批的两张漏网表正是藏在 `ats_message_model.py` 与 `ats_profile.py` 里。

### 漂移修法验证（宿主仓库全程只读）

在容器内复制一份源码到 `/tmp`，在副本上打补丁后跑 `alembic check`，验证修法可行且不动宿主仓库：

```
docker run --rm --network corehr_default \
  -v "<repo>/apps/api:/work:ro" -v "<repo>/tmp:/probe" \
  -w /tmp -e DATABASE_URL=... corehr-api \
  sh -c "python /probe/verify_drift_fix.py"
```

结果：`EXIT 0` / `No new upgrade operations detected.`（改动前为 6 条漂移 + 1 次异常崩溃）

**G-1 + G-2 合并修法也已完整验证**（同一方法，副本上同时补注册 2 个模型 + 显式命名 2 个约束）：

```
PATCHED. running alembic check...
EXIT 0
No new upgrade operations detected.
```

即：**G-1 与 G-2 一次性修完，漂移检查从「崩溃 + 6 条漂移」变为完全干净**。两处改动合计 2 个文件、不动任何迁移、不动业务逻辑。

### pydantic 异常内容实测（用于给 A-1 定级）

容器内用本仓实际 pydantic 版本实测 `ValidationError` 的字符串内容：

```
case 1: legal_name 超长
  String should have at most 200 characters [type=string_too_long, input_value='张张张张张张张张...张张张张张张张张', input_type=str]
  LEAKS_NAME_VALUE: False        # 全文未泄漏，只有被截断的片段
case 2: legal_name 为空
  String should have at least 1 character [type=string_too_short, input_value='', input_type=str]
case 3: JSONDecodeError
  Expecting property name enclosed in double quotes: line 1 column 2 (char 1)   # 不含内容
```

结论：**pydantic v2 不把整份简历放进 `str(exc)`**，只有出错的那一个字段值会出现且被截断到约 30 字符。这是 A-1 从 P1 降为 P2 的实测依据。

### npm audit 实跑（容器内 Node 22，与 CI 同版本）

```
SUMMARY {"info":0,"low":0,"moderate":1,"high":4,"critical":2,"total":7}
```

7 个漏洞全部落在 devDependencies（`vite` / `vitest` 直接依赖但位于 devDependencies；`tinypool` / `@vitest/mocker` 经 vitest 传导；`undici` / `nanoid` / `source-map-js` 间接）→ **不进生产构建产物**。新增依赖 `@xyflow/react` 的 19 包依赖闭包**零告警**。

### 全量门禁

```
# 后端：迁移链单头 + 升级 + 漂移 + 编译 + 用例
#   库名必须含 "test"，否则 conftest 直接拒绝
alembic -c alembic-business.ini heads
alembic -c alembic-business.ini upgrade head
alembic -c alembic-business.ini check
python -m compileall -q src
python -m pytest -q -p no:cacheprovider

# 前端（CI 用 Node 22，本地容器是 Node 24；复现 CI 必须用 node:22-alpine）
node scripts/check-antd-usage.mjs
npm run test:run && npx tsc -b && npm run build

# 仓库守卫（宿主直跑，容器内无 git）
node scripts/check-license-header.mjs
node scripts/check-private-package-isolation.mjs
```

<a id="audit-response"></a>

## 六、复核答复与修复结果（2026-12-03）

以下状态针对本机工作树，不代表已推送或上线。「已验证」指对应检查已通过；「待处理」和「待裁决」均不计作已修复。

### 6.1 发布门禁

| 编号 | 当前状态 | 答复与证据 |
|---|---|---|
| G-1 模型注册 | 已修复、已验证 | 首审时存在外键目标未注册的问题。中间复核时外键已能解析，但迁移工具仍误判应删除消息表、简历表及相关索引。现已在[业务模型注册表](../../apps/api/src/hris/shared/db/business_models.py)显式注册两表，简历模型不再依赖加载 HTTP 路由。未删除业务表或数据。 |
| G-2 唯一约束命名 | 已修复、已验证 | [招聘模型](../../apps/api/src/hris/modules/workforce/models.py)的两项唯一约束已与现有迁移显式同名。G-1、G-2 **一起修正后**，隔离库运行 `alembic -c alembic-business.ini check` 返回 `No new upgrade operations detected`，4 项模型回归通过。未新增迁移。 |
| G-3 Ant Design 属性 | 已修复、已验证 | 两处 Alert 已改用 `closable.onClose`；Ant Design 规范守卫复跑为 0 处违规。初审的两条告警不是当前待办。 |
| G-4 许可证头 | 已修复、已验证 | 最近一次许可证头检查扫描 587 个源文件，0 处违规。这里只确认仓库规范检查通过，不把文件头视为判定权利归属的唯一依据。 |

### 6.2 代码问题逐项答复

| 编号 | 当前状态 | 答复与下一步 |
|---|---|---|
| C-1 可选字段清空 | 待产品裁决，不认定为 P1 数据丢失 | 不传字段会保留旧值；有编辑权限且显式清空才会去掉该键。首次提交值仍在 `submitted_values`。真正的缺口是仅凭审计摘要不能还原每个中间版本。需先决定是否要求逐节点留存旧值。 |
| C-2 详情读取加写锁 | 确认，待处理 | 读详情会锁申请和模板版本。建议分开只读与写入路径，再做同版本多申请并发测试；本次没有测出实际排队时长。 |
| C-3 字典与投递锁冲突 | 确认，待处理 | 批量投递与字典维护确实可能互相等待。不直接降锁：应先验证并发停用字典项时不会接受失效引用，再比较优化前后的等待时间。 |
| A-1 简历异常日志 | 确认风险，待处理 | 异常值截断不等于脱敏，短姓名或手机号可能完整出现在异常文本中；无业务日志调用也不能排除服务层记录异常。使用真实简历前，应以合成异常数据验证客户端及日志均不回显个人值。未发现实际泄露的证据。 |
| A-2 演示姓名含手机尾号 | 演示设计，待隐私评审 | 仅在启用的演示入口生成，不等同于生产泄露。若接入真实手机号，须决定是否改用不含手机片段的显示名。 |
| D-1 历史薪酬空值 | 低优先级，未改 | 新版写接口要求薪酬必填。对历史空值可补受控错误，但未证实正常提报可触发。 |
| D-2 审批回写缺空值保护 | 防御性改进，未改 | 两个引用均有数据库外键，普通并发删除不是已证实的触发路径。可为存量异常数据补明确业务错误，不据此判定当前审批不能回写。 |
| D-3 组织名称回退 | 待处理 | 缺组织版本时会回退到组织编码；若组织行本身也不存在，则访问空对象。应加缺失引用用例，再确定展示空值或返回业务错误。 |
| D-4 登录时缺候选人行 | 低优先级，未改 | 正常库受外键保护。属于损坏数据的防御问题，未证实正常登录可触发。 |

### 6.3 部署、数据保护及报告口径

| 项目 | 当前结论 |
|---|---|
| S-1 管理员初始化凭据 | **对外部署前待修。** 风险成立的条件是新库无账号、仍用默认值、管理接口可达。当前候选人代理只开放门户 API，不据此认定已能接管后台。 |
| S-2 自动扫描 / S-3 开发口令 | 仓库 CI 未见密钥扫描和依赖漏洞门禁；未核实 GitHub 仓库级设置。开发或一次性测试口令不是查获的生产泄露，但正式部署不能沿用。两项均未在本次整改。 |
| 迁移降级 | **待处理。** 加密简历、消息、审批变更历史、候选人身份与投递回执等，都要区分“结构可逆”与“数据可恢复”。建议有数据时拒绝有损降级，或先验证备份可恢复。本次未在业务库执行降级。 |
| 依赖与构建 | 原报告的 7 条告警是当时扫描的快照，本轮未重扫。开发依赖标签不能证明开发服务器或构建环境无风险；需按交付方式确认。 |
| 初审统计 | 原报告表中的 121 + 229 应为 **350**，不是 301；后续整仓盘点另一个时点为 121 项修改 + 231 项未跟踪 = **352**。两段迁移编号合计 **15** 个，不是 14 个。“只读”描述也不涵盖第四节末尾已列出的实际写入。 |

### 6.4 后续整仓审计发现及复测

| 问题 | 处理结果 |
|---|---|
| UTC 与 UTC+8 跨日、跨月 | **已修复。** 当前业务日/月按 UTC+8，绝对时间戳保留 UTC，历史纯日期不平移。已验证上海月初凌晨的编制查询、跨年冻结、计提日期与月份、异地设备显示；日志按日查询覆盖最后一微秒。 |
| 调岗前一天历史主职缺失 | **已修复、口径已确认。** 旧主职的结束日仍在任。已验证 12 月 2 日调岗时，12 月 1 日在旧组织、12 月 2 日在新组织，组织筛选和结果行一致。未重写独立兼岗关系或冻结快照。 |
| 招聘审批回归返回 403 | **根因是测试部署与预期不匹配，不是放宽授权才能解决。** 公开版验证拒绝写入且保持草稿，1 项通过、企业版专属场景跳过；企业版两项通过，覆盖审批受理及业务回写。 |
| 其他整仓发现 | 正式文档入口和既有断链、基础版能力清单与路由的一致性、候选人门户独立构建的 CI 验收，仍未关闭。门户本次构建成功不等于 CI 已持续覆盖。 |

详细验收见[业务日期与仓库审计复测](../delivery/2026-12-03-业务日期与仓库审计复测.md)。本节依据对应门禁与专项回归，不宣称已重新执行全部前后端用例或已具备生产上线条件。

## 七、对第六章答复的独立复核（2026-12-03 09:40）

第六章由另一份审计答复追加。本节是对**该答复本身**的独立复核——每条都实跑或实测，不采信其「已验证」声明。

### 7.1 门禁阻断项：四条全部实跑确认修复

| 编号 | 复核方式 | 实测结果 |
|---|---|---|
| G-1 | 新建隔离库跑 `alembic upgrade head` + `alembic check` | `No new upgrade operations detected.` ✅ |
| G-1 | 检查 `ProfilePart` 定义位置 | 已搬至 `ats_portal_models.py:31`，`ats_profile.py:19` 改为导入，**无重复定义** ✅ |
| G-1 | 迁移链单头 | `alembic heads` → `a71200000007 (head)`，单头 ✅ |
| G-2 | 同上（与 G-1 合并验证） | 0 条漂移 ✅ |
| G-3 | `node scripts/check-antd-usage.mjs` | `✓ 通过（45 个组件 / 201 个废弃属性 / 2 个整体废弃组件，0 处违规）` ✅ |
| G-4 | `node scripts/check-license-header.mjs` | `✓ 通过（扫描 588 个源文件，0 处违规）` ✅ |

**修法评价：G-1 的处理优于我原报告的建议。** 我原方案是 `from hris.modules.workflow.ats_profile import ProfilePart`——那会把 FastAPI 路由链拉进迁移元数据加载路径。复核答复改为把模型搬进 `ats_portal_models.py`，并在 `ats_portal_models.py:30` 留下注释「迁移加载门户模型时不得依赖 HTTP 路由；否则候选人简历表会被误判为多余表」。这是正确的做法。

### 7.2 对我结论的更正（复核后我认错的三处）

| # | 我原报告写的 | 实测结果 | 处置 |
|---|---|---|---|
| 1 | A-1「出错字段值被截断到约 30 字符」 | **错**。那是 pydantic 对**超长字符串**的缩略显示。手机号 `13600001111`、身份证号 `110101199001011234` **完整出现**（`FULL_LEAK: True`） | 已改写 A-1 段落。复核答复「截断不等于脱敏」的反驳**成立且更准确** |
| 2 | 「新增迁移 14 个」 | **错**，实为 **15** 个（a712 系列 7 个 + f3a 系列 8 个） | 已在开头更正 |
| 3 | 「121 个修改 + 229 个新增 = 301 个文件」 | **加总有误**（121+229≠301） | 已在开头更正，并注明工作树数字为时点快照 |
| 4 | 开篇称本轮为「只读审核」 | 不严谨——第四节末尾已列出实际写入 | 已在开头更正措辞 |

### 7.3 复核答复对 C-1 / D-2 的反驳：成立，我下调严重度

| 编号 | 复核答复的反驳 | 我的实测 | 处置 |
|---|---|---|---|
| C-1 | 「不传字段会保留旧值；只有显式清空才去键；首次提交值仍在 `submitted_values`；真正的缺口是审计摘要不能还原中间版本」 | 全部属实：`validation.py:176` 用 `values.get(key, previous.get(key, ...))`；`service.py:93` 提交时 `values=cleaned, submitted_values=dict(cleaned)` 同源，审批时只改 `row.values` | **接受**。我原标题「数据丢失」措辞过头 → 改写并降 P1 → **P2** |
| D-2 | 「两个引用均有数据库外键，普通并发删除不是已证实的触发路径」 | 属实：实测 `ats_recruitment_changes` 两条 FK 与 `recruitment_requests.pending_change_submission_id` 的 FK 均 `condeferrable=f`、`confdeltype=a`（NO ACTION，立即检查、不可延迟、无级联）→ `get()` 返回 `None` 不可达 | **接受**。降 P2 → **P3** |
| D-1 | 「新版写接口要求薪酬必填，未证实正常提报可触发」 | 属实：`extended_schemas.py:74` `salary_min: Decimal`（非 Optional） | 维持 **P3** |
| D-4 | 「正常库受外键保护」 | 属实（我在初审已自行降级） | 维持 **P3** |

### 7.4 「公开版 403」的根因判定：属实，未放宽授权

复核答复称 403 的根因是「公开版测试环境没有企业审批引擎，却沿用了企业版的成功预期」——**属实**。

`apps/api/tests/integration/test_ats_bpms.py` 的实际写法是参数化双场景：
- `community` 场景断言 `denied.status_code == 403 and denied.json()["code"] == "LICENSE_REQUIRED"`，并断言 `request.status == "draft" and request.bpms_submission_id is None`（`:62-67`）→ **公开版明确期望拒绝并保持草稿**。
- `enterprise` 场景带 `skipif(not enterprise_engine_available())`（`:21-22`），企业引擎缺失时跳过，不假装通过。
- 同文件 `:57-58` 仍断言「不走绑定入口的提交 403」与「无权限用户 403」。

**没有任何为通过测试而放宽授权的改动。** 这条的处置是正确的。

### 7.5 S-1（bootstrap 默认口令）：答复的限定条件成立，但结论不变

复核答复称「当前候选人代理只开放门户 API，不据此认定已能接管后台」——**这半句对**，但它不是完整结论。

实测：`POST /api/v1/auth/bootstrap`（`platform/api.py:26-28`）**无任何认证依赖**，且 `business_router.py:45` `business_router.include_router(auth_router)` → 该端点在**业务 app 上可达**。所以：

- 成立条件 = 新库无账号 + 仍用 compose 默认值 + 业务 app 的 bootstrap 端点可达。**三者同时成立时**即可初始化出 `ADMIN_PERMISSION_CODE = "*"` 的全权限主管理员。
- 答复说「对外部署前待修」——**结论正确**，且「当前候选人代理只开放门户 API」只是说明**当前那个 careers-lan 服务**没有暴露它，不等于 coreHR 业务 app 安全。

### 7.6 答复中「已修复但与本报告无关」的整仓项（业务日期 / 调岗历史）

这两条是复核答复自己发现并修的，不在原报告范围内。我未逐项复测（`docs/delivery/2026-12-03-业务日期与仓库审计复测.md` 记录了验收过程）。**如实标注：未独立复测。**

### 7.7 本轮未解决的（原报告问题仍在）

| 编号 | 状态 | 说明 |
|---|---|---|
| C-1 | 待裁决 | 代码未改（`validation.py` 无 diff） |
| C-2 | 待处理 | 代码未改 |
| C-3 | 待处理 | 代码未改；答复的「先验证并发停用字典项时不接受失效引用，再比较等待时间」是合理的验证顺序 |
| A-1 | 待处理 | 代码未改（`ats_profile.py` 仍无 `ValidationError` 捕获） |
| A-2 | 待隐私评审 | 代码未改 |
| D-3 | 待处理 | 代码未改 |
| 迁移降级守卫（`a71200000005` / `a71200000006` / `f3a000000007`） | 待处理 | 未补守卫；`a71200000006` 仍直接删加密简历表 |
| S-1 | 对外部署前待修 | 未改 |
| S-2 / S-3 | 未整改 | CI 仍无密钥扫描与依赖漏洞闸 |
| 依赖告警 | 未重扫 | 答复未重跑 `npm audit`；原结论（7 条全在 devDependencies）仍有效，但需按交付方式确认 |

### 7.8 复核答复提到但未闭环的一项：careers 门户构建不在 CI 覆盖内（实测确认）

复核答复在 6.4 提到「门户本次构建成功不等于 CI 已持续覆盖」——**属实，实测确认**：

- CI 前端 job 只构建业务端：`ci.yml:127` `npx vite build --config vite.business.config.ts`。
- 仓库里有三个 vite 配置：`vite.config.ts` / `vite.business.config.ts` / **`vite.careers.config.ts`**。**careers 门户不在 CI 构建范围内**。
- 门户源码（`apps/web/src/careers/` 8 个文件 + `apps/web/src/careers-main.tsx`）是本批新增，属对外候选人的入口。
- 用例层面 `npm run test:run` 会扫到 `apps/web/src/**/*.test.tsx`，所以门户的**测试**在 CI 里跑；但**构建**没有。
- 实测当前构建可用（容器内 `npx vite build --config vite.careers.config.ts`）：
  ```
  ✓ 1625 modules transformed.
  build/careers/careers.html                   0.50 kB
  build/careers/assets/careers-CxAYGISw.css    8.45 kB
  build/careers/assets/careers-mElcrzbp.js   808.75 kB │ gzip: 264.44 kB
  ✓ built in 4.05s
  ```
  → **现状能构建**，但这是**人工验的，不是 CI 守着的**。门户构建坏了 CI 仍会绿。
- **建议**：CI 前端 job 增加一步 `npx vite build --config vite.careers.config.ts`，把门户纳入持续构建覆盖。

### 7.9 全量门禁实跑：**仍有 16 个失败，推送后 CI 必红**

复核答复只跑了「相关回归」（自述「不等于全仓全量测试通过」）。我按 CI 的等价方式实跑全量，两边都有失败。

**后端**（完整仓库挂载 + 全新空库 + `alembic upgrade head` + `python -m pytest -q`，与 CI 后端 job 等价）：

```
14 failed, 723 passed, 33 skipped in 341.11s
```

**前端**（容器内 `npm run test:run`，CI 同款 Node 22）：

```
Test Files  1 failed | 74 passed (75)
     Tests  2 failed | 390 passed (392)
```
（`tsc -b` 与 `vite build` 均通过，失败集中在 vitest）

#### N-1【我造成的】生成器输出与入库生成物不一致 → 1 个后端用例红

- **位置**：`apps/api/src/hris/modules/bpms/export_contract.py:38`、`apps/api/tests/test_bpms_contract.py:98-104`
- **证据**：
  ```python
  # export_contract.py:38 —— 生成的 TS 不带版权头
  38	    sections = ["// BPMS-20261201: GENERATED from Pydantic. Do not edit manually."]
  ```
  ```
  # 断言失败
  E  AssertionError: assert '// Copyright...wEdge>;\n};\n' == '// BPMS-2026...wEdge>;\n};\n'
  E    + // Copyright (c) 2026 coreHR 项目贡献者
  E    + // 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
  ```
- **根因**：G-4 的版权头补写给 `apps/web/src/business/features/bpms/generated.ts` 加了声明，但**生成器不产出声明** → 两者不再一致 → `test_generated_contract_is_current` 断言失败。**这是本报告 G-4 修复引入的回归，责任在我。**
- **为什么不能反过来做**（把版权头从 `generated.ts` 拿掉）：`generated.ts` 在 `apps/web/src/**` 下，会被版权头守卫扫描 → 拿掉会让守卫红。**唯一正确解法是让生成器也输出版权头**，这样生成物自带声明、守卫过、重新生成不破坏一致性。
- **建议修法**：`export_contract.py:38` 的 sections 起始加入与仓库一致的两行版权声明。

#### N-2【本批代码】BPMS 场景测试缺企业版 skipif → 13 个后端用例红

- **位置**：`apps/api/tests/integration/test_bpms_scenario_api.py`
- **证据**：
  ```
  E  AssertionError: {"code":"LICENSE_REQUIRED","message":"该操作需要有效授权",
       "details":{"module":"workflow","required":"write","tier":null,...}}
  E  assert 403 == 201
  tests/integration/test_bpms_scenario_api.py:41
  ```
- **根因**：`bpms/api.py:23` 路由级 `dependencies=[Depends(require_licensed_write("workflow"))]`，而 `service.py:40` 的 `ensure_write_allowed("workflow")` 会校验授权 tier。公开仓 CI 环境**没有 workflow 写授权**（`"tier": null`）→ 提交申请返回 403。而该文件的 `start()` 直接断言 `created.status_code == 201` / `submitted.status_code == 201`，**没有任何 `skipif(not enterprise_engine_available())` 保护** → 13 个用例在公开仓 CI 里必然全红。
- **对比**：同批的 `test_ats_bpms.py` **已经**用参数化 + `skipif` 处理了同一问题（`:19-23`，社区版断言 403 `LICENSE_REQUIRED` 并保持 `draft`，企业版才验证审批与回写）。**复核答复修了 `test_ats_bpms.py`，漏了这个同类文件。**
- **建议修法**：照 `test_ats_bpms.py` 的既有模式改写（参数化 `community` / `enterprise` + `skipif`），**不得为通过测试而放宽授权检查**。

#### N-3【本批代码】前端可访问标签期望过时 → 1 个前端用例红

- **位置**：`apps/web/src/business/features/workforce/PeopleWorkspace.test.tsx:303`
- **证据**：
  ```tsx
  // 测试期望
  fireEvent.change(screen.getByLabelText("选择员工CSV文件"), { ... })
  ```
  ```tsx
  // 组件实际（EmployeeImport.tsx:123）
  <Input key={String(open)} aria-label="选择员工导入文件" type="file" accept=".csv,.xlsx" disabled={busy} ... />
  ```
  ```
  TestingLibraryElementError: Unable to find a label with the text of: 选择员工CSV文件
  ```
- **根因**：组件的 `aria-label` 是「选择员工**导入**文件」——**组件是对的**（它同时接受 `.csv` 和 `.xlsx`，叫「CSV文件」反而不准），**测试期望是旧的**（Excel 支持之前的文案）。`getByLabelText` 是**可访问性断言**，按仓库约定（D-119）不得为提速改成脆弱的文本查询。
- **建议修法**：把测试期望改成组件实际的「选择员工导入文件」，**不动组件**。
- **附带发现**：`git show HEAD:...PeopleWorkspace.test.tsx` 确认这两个用例是**本批新增**，不是回归。

#### N-4【本批代码】通讯录树把姓名拆成两个 span，测试按整体文本查询 → 1 个前端用例红

- **位置**：`apps/web/src/business/features/workforce/PeopleOrganizationView.tsx:119`、`apps/web/src/business/features/workforce/PeopleWorkspace.test.tsx:136`、`:142`
- **证据**：
  ```tsx
  // 组件把姓名与兼岗标记渲染成两个独立元素
  119  <span className="people-directory-name" title={nameOf(row)}>
         <span>{highlight(row.display_name ?? "未命名人员", queryText)}</span>
         {row.relation_type === "concurrent" && <span className="people-directory-concurrent">（兼）</span>}
       </span>
  ```
  ```tsx
  // 测试按整体文本找
  136  expect(await within(directory).findByText("合成兼岗（兼）")).toBeInTheDocument()
  142  fireEvent.click(await within(await screen.findByRole("tree")).findByText("合成兼岗（兼）"))
  ```
  ```
  TestingLibraryElementError: Unable to find an element with the text: 合成兼岗（兼）.
  This could be because the text is broken up by multiple elements.
  ```
- **根因**：testing-library 的 `getNodeText` 只取元素的**直接文本子节点**，**不跨嵌套元素**。姓名被拆成 `<span>合成兼岗</span><span>（兼）</span>` 后，没有任何一个元素的直接文本等于「合成兼岗（兼）」→ 查询失败。报错里那句 "the text is broken up by multiple elements" 正是这个原因。
- **组件的可访问性本身没问题**：按钮在 `:115` 带了完整 aria-label
  ```tsx
  aria-label={`${nameOf(row)}，${row.job_name || "未配置职位"}，${row.employee_number || "待分配"}`}
  ```
  → 辅助技术读到的是完整可访问名称「合成兼岗（兼），合成职位，000001」。`:111` 的注释也写明这是「用户确认 B 单行方案」的既定设计（头像与姓名、职位、工号同排，兼岗后缀不截断）。
- **所以问题在测试的查询方式，不在组件**：不应为了迁就文本查询去改组件的 DOM 结构（那会削弱可访问性）。
- **建议修法**：改用**可访问名称**查询——`within(directory).findByRole("button", { name: /合成兼岗（兼）/ })`。这既符合 D-119「用 role 查询而不是脆弱文本查询」的方向，断言强度还更强（顺带验证了 aria-label 的完整性）。
- **归属**：`PeopleOrganizationView.tsx` 在 `HEAD` 里**不存在**（本批新增），该用例在 `HEAD` 里也没有；组件与测试的 mtime 同为 `12-03 09:32` → 一次性写入但彼此不一致，属本批缺陷。

### 7.9.1 前端失败数订正

前端全量共 **2 个失败，都在 `PeopleWorkspace.test.tsx`**（我最初只定位到后一个，靠全量 grep 才补齐）：

| 用例 | 失败原因 | 编号 |
|---|---|---|
| `refreshes employment summary fields after employee import succeeds` | 标签期望「选择员工CSV文件」vs 组件「选择员工导入文件」 | N-3 |
| `opens concurrent organization details without requesting a sensitive archive and refreshes repeated queries` | 姓名被拆成两个 span，文本查询匹配不到 | N-4 |

后端 14 个失败 = N-1（1 个）+ N-2（13 个）。**合计 16 个失败，全部定位到具体根因。**


### 7.10 复核答复的其余待办：状态确认

| 编号 | 答复状态 | 我的复核 |
|---|---|---|
| C-1 | 待产品裁决 | 代码未改（`validation.py` 无 diff） |
| C-2 / C-3 | 待处理 | 代码未改；答复给的验证顺序（先验证并发停用字典项时不接受失效引用，再比较等待时间）合理 |
| A-1 | 待处理 | 代码未改（`ats_profile.py` 仍无 `ValidationError` 捕获） |
| A-2 | 待隐私评审 | 代码未改 |
| D-3 | 待处理 | 代码未改 |
| D-1 / D-4 | 低优先级未改 | 维持 P3（我与答复一致） |
| 迁移降级守卫（`a71200000005`/`a71200000006`/`f3a000000007`） | 待处理 | 未补守卫；`a71200000006` 仍直接删加密简历表 |
| S-1 | 对外部署前待修 | 未改；`bootstrap` 端点在业务 app 上可达且无认证（`platform/api.py:26-28` + `business_router.py:45`） |
| S-2 / S-3 | 未整改 | CI 仍无密钥扫描与依赖漏洞闸 |
| 依赖告警 | 未重扫 | 原结论仍有效（7 条全在 devDependencies）；按答复口径需按交付方式确认 |



