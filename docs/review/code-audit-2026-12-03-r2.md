# coreHR 第二轮完整代码审计（2026-12-03 R2）

> **本轮性质：只读审计。** 未修改仓库内任何既有文件、未执行任何 git 写操作（无 add / commit / push / checkout / stash）。
> 唯一新增文件是本报告本身。门禁实跑全部在一次性容器 + 一次性库中进行，宿主仓库全程 `:ro` 挂载。

---

## 0. 一句话结论

**今天的更新把系统功能面推得更完整（后端 +38 个通过用例、前端 +47 个、迁移 49→59），但引入了 5 类新的 CI 阻断项；第一轮报告的 4 条门禁阻断已全部修复并复核为绿，但其中 2 条发生了回归。**

推送后 CI 必红，且红的原因比第一轮更多。当前未推送提交为 0，仓库仍是 `main` 且与 `origin/main` 一致。

---

## 1. 本轮范围与基线

| 项 | 实测值 |
|---|---|
| HEAD | `a17af5b` == `origin/main`，分支 `main`，未推送提交 0 |
| 工作树改动 | **542 个文件**（191 已跟踪修改 + 351 未跟踪） |
| `git diff --shortstat HEAD` | 191 files changed, 5841 insertions(+), 3560 deletions(-) |
| 第一轮报告定稿（今天 09:56）**之后**又改 | **266 个文件**（代码改到 20:01）；今天全天共 406 个文件被改 |
| 迁移总数 | **59**（基线 34 + 本批 25），单头 `a71200000017`。**已亲核**：`git ls-tree -r HEAD` 数得基线 **34** 个，工作树 **59** 个，差集 **25** 个（均为 `a71200000001~017` 与 `f3a000000007~014`） |
| 09:56 后新增迁移 | **10 个**（`a71200000008` ~ `a71200000017`）；故 09:56 时点为 34+15=**49** |
| docs 改动 | 115 个文件；13:46–14:09 有一次批量文档对账 |
| 新增依赖 | `lucide-react@0.468.0`（**第一轮漏记的生产依赖**）、`@xyflow/react@13.0.3`、后端 `pillow==13.0.0` |

完整改动清单：`C:\Users\83289\Documents\HRMS\_local_analysis\audit-r2\changed-files.txt`（格式 `状态|修改时间|大小|路径`）。

---

## 2. 门禁实跑结果（硬证据）

环境：一次性网络 `corehr_audit_r2` + 一次性库 `corehr-audit-db`（postgres:16.14-alpine）；宿主仓库 `:ro`；镜像内 pydantic **2.10.3**（与 `requirements.lock` 一致，CI 等价）。**未启停你自己的 compose 栈。**

### 后端（`corehr-api`）

| 步骤 | 结果 | 退出码 |
|---|---|---|
| `alembic heads` | `a71200000017 (head)`，单头 | 0 |
| `alembic upgrade head` | 成功 | 0 |
| `alembic check` | `No new upgrade operations detected.` | 0 |
| `python -m compileall -q src` | 通过 | 0 |
| `pytest -q` | **17 failed / 761 passed / 33 skipped，352.10s** | **1** |

### 前端（`node:22-slim`，容器内 `npm ci`）

| 步骤 | 结果 | 退出码 |
|---|---|---|
| `npm ci` | 252 packages | 0 |
| `node scripts/check-antd-usage.mjs` | **违规 1 处** | **1** |
| `npx tsc -b` | 通过 | 0 |
| `vitest` 全量（首轮，有并行负载） | **4 failed / 437 passed（441）**，1 文件红 / 84 绿，398.87s | **1** |
| `vitest` 全量（**无并行负载重跑**） | **4 failed / 437 passed（441）**，1 文件红 / 84 绿，314.07s | **1** |
| `vite build --config vite.business.config.ts` | `✓ built in 7.53s` | 0 |
| `vite build --config vite.careers.config.ts`（**CI 未覆盖**） | `✓ built in 3.63s` | 0 |
| `npm audit --json` | **7 vulnerabilities（1 moderate / 4 high / 2 critical）** | **1** |

> **本轮亲核「7 条全部不进生产产物」**（第一轮该结论标了「需按交付方式确认」，且此后新增了生产依赖 `lucide-react@0.468.0`）：
>
> - **主依据**：`package-lock.json` 中这 7 个包（`nanoid` / `source-map-js` / `undici` / `@vitest/mocker` / `tinypool` / `vite` / `vitest`）**全部带 `dev: true`**。该标记由 npm 按**整张依赖图的可达性**计算，`dev: true` 即「仅从 devDependencies 可达」，本身已覆盖 `@xyflow/react` 等生产根的整棵闭包。
> - **辅助佐证（直连检查）**：从 `package.json` 读出 5 个生产根逐个查直接依赖，**含作用域包**：`@xyflow/react@13.0.3`（8 个依赖）、`antd@6.5.2`（49 个）、`lucide-react@0.468.0`（1 个）、`react@19.2.0`（0 个）、`react-dom@19.2.0`（2 个）——**无一直连这 7 个漏洞包**。
> - **结论：0 条落进生产闭包。** 注意结论依赖的是 `dev` 标记（全图可达性），直连检查只是佐证，不单独构成证明。
> - 脚本：`check-audit-scope.py`（只读，产物在仓库外）。首版筛选条件用「名字不含 `/`」会漏掉作用域包，已改为直接从 `package.json` 读生产根后重跑。

> **两次全量 vitest 结果逐项一致** → 前端 4 例失败是确定性的，**不是 CPU 争抢误杀**。

### 仓库守卫（宿主直跑）

| 守卫 | 结果 | 退出码 |
|---|---|---|
| `check-license-header.mjs` | **666 个源文件中 18 个缺版权声明 + 18 个缺许可证指向** | **1** |
| `check-private-package-isolation.mjs` | 通过（红绿自检通过、闸 1/2 通过、已跟踪 602 文件私有实现 0 个） | 0 |

### 与第一轮对比

| 指标 | 第一轮（09:56） | 本轮 | 变化 |
|---|---|---|---|
| 后端失败 / 通过 | 14 / 723 | **17 / 761** | 失败 +3，通过 +38 |
| 前端失败 / 通过 | 2 / 390 | **4 / 437** | 失败 +2，通过 +47 |
| 前端测试文件 | 75 | 85 | +10 |
| 迁移数 | 49 | 59 | +10（**已亲核**，见 §1） |
| 版权头违规 | 0（588 文件） | **18（666 文件）** | **回归** |
| AntD 守卫违规 | 0 | **1** | **新增** |
| 依赖漏洞 | 7 | 7 | 不变 |

---

## 3. CI 阻断项（5 类，不修则推送后必红）

> **CI 实跑后补记（2026-12-04 推送 `11be7a5` 后的运行 47247066586）**：GitHub 三个 job 全部失败，CI 侧实际暴露的是**其中 3 类**，与本机门禁实跑逐项吻合：
>
> | job | CI 侧实际失败点 | 与本机实跑是否一致 |
> |---|---|---|
> | 后端（迁移漂移 + 用例） | `17 failed, 761 passed, 33 skipped in 356.29s`；13 × `test_bpms_scenario_api.py` 报 `LICENSE_REQUIRED`、3 × `test_roster_demo.py` 报 `SensitiveDataError: 人员敏感字段密钥未完整配置`、1 × `test_generated_contract_is_current` | ✅ 数字完全一致（17/761/33） |
> | 仓库守卫 | `✗ 许可证声明守卫未通过` → `发现 666 个源文件中 18 个缺版权声明、18 个缺许可证指向` | ✅ 一致 |
> | 前端（类型 + 用例 + 构建） | `✗ Ant Design 规范守卫未通过` → `FixedContactFields.tsx:89 <Alert message> 已废弃，请改用 title` | ✅ 一致 |
>
> **关键修正（影响修复顺序）**：前端 job 在 **AntD 守卫这一步就短路了**，后续的类型检查、用例、构建**一步都没跑**。所以 **R2-4 的 `PersonAvatar` 4 例这次并没有进入 CI**——修好 AntD 守卫后它们才会暴露。不存在「CI 上 PersonAvatar 红了」这回事。
>
> CI 还**独立印证了 N-1 的根因**：`test_generated_contract_is_current` 的 pytest diff 里，差异行正是 `// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。` —— 与本机结论（生成器不输出版权头、入库生成物有）完全吻合。
>
> 另：上一次 CI 绿灯（运行 45967528647）的 `head_sha` 经核对为 `a17af5b`，正是本次提交的父节点；因此「红的确切是这批新代码」成立。

### R2-1【P0 · 本轮新增】演示花名册用例缺人员敏感字段密钥 → 3 个后端用例红

- **失败**：`tests/integration/test_roster_demo.py` 3 例（`test_employee_uses_phone_not_internal_name_and_cannot_admin` / `test_demo_account_provision_skips_unsafe_and_is_idempotent` / `test_terminated_or_rebound_employee_loses_existing_demo_session`）
- **报错**：`hris.core.personnel_security.SensitiveDataError: 人员敏感字段密钥未完整配置`
- **链路**：`test_roster_demo.py:22` → `roster_demo.py:29 phone_digest` → `personnel_security.py:168 protector_from_settings`
- **我已排除「审计环境假象」这一可能**，三条独立证据：
  1. `.github/workflows/ci.yml:52-56` 的 backend `env` **只有** `DATABASE_URL` / `TEST_DATABASE_URL` / `PYTHONPATH`，**没有**任何 `COREHR_PERSONNEL_*`；
  2. `apps/api/tests/integration/conftest.py` 全文只读 `TEST_DATABASE_URL`（`:29-32`），**不注入**人员密钥；仓库里也没有第二个 conftest；
  3. `apps/api/.env` 在工作树中**不存在**，而 `config.py:12` 的 `env_file=".env"` 相对 CI 的 `working-directory: apps/api` 解析不到任何文件。
  - `config.py:30-41` 三个字段默认值分别是 `{}` / `None` / `None` → CI 里必然触发同一个异常。
  - 另：仓库无 `pytest-env` 之类配置（已 grep `pyproject.toml` / `*.ini` / `*.cfg`，零命中）。
- **同文件第 4 例 `test_disabled_without_explicit_dev_env` 通过**（0.014s，不碰密钥）→ 证明不是整个文件环境坏掉。
- **修法方向（需你定口径）**：给 CI 注入**合成**密钥，或在 conftest 里加合成密钥夹具。**不得**为了让测试变绿而放宽 `protector_from_settings` 的完整性校验——那是安全控制。

### R2-2【P0 · 第一轮遗留】N-2：BPMS 场景测试缺企业版 skipif → 13 个后端用例红

- **失败**：`tests/integration/test_bpms_scenario_api.py` 13 例，全部 `403 LICENSE_REQUIRED`
- **状态**：第一轮已定性，本轮**未修**。同批的 `test_ats_bpms.py` 已有参数化 + `skipif` 的既有范式（`:19-23`），照抄即可。
- **纪律**：不得为通过测试而放宽授权检查。

### R2-3【P0 · 第一轮遗留，且根因已升级】N-1：生成器与入库生成物不一致 → 1 个后端用例红

- **失败**：`tests/test_bpms_contract.py::test_generated_contract_is_current`
- **本轮新查明的根因（比第一轮更精确）**：
  - 生成器 `apps/api/src/hris/modules/bpms/export_contract.py:38` 的首行只有 `// BPMS-20261201: GENERATED from Pydantic. Do not edit manually.`，**不输出版权头**；
  - 入库的 `apps/web/src/business/features/bpms/generated.ts:1-3` **有** 2 行版权/许可证头 + 1 个空行；
  - 差异**仅此而已**——我用 CI 等价环境（pydantic 2.10.3）跑了只读比对：`generated.ts_equal: False`、**`schema_equal: True`**。
- **由此暴露一个结构性互斥（本轮新发现）**：`scripts/check-license-header.mjs` 扫 `apps/**` 的 `.ts`（`:46-56`），且**只有目录级排除、没有单文件排除**（`:58-67`）。于是：
  - 重新运行生成器 → `generated.ts` 丢头 → **版权守卫变红**；
  - 补回版权头 → **契约用例变红**。
  - 两个守卫对同一个文件互斥，必须二选一：让生成器输出头部，或让守卫排除生成物。
- **已证伪**：第一轮复核提出的「schema 也会漂移」是宿主机 pydantic 2.13.4 造成的假象，**不是仓库缺陷**，不写入结论。

### R2-4【P1 · 本轮新增】`PersonAvatar` 4/7 用例失败

- **失败**：`apps/web/src/business/features/workforce/PersonAvatar.test.tsx`，断言点 `:25` / `:39` / `:56` / `:80`，均为 `Unable to find an element with the alt text: 甲头像 / 乙头像`
- **性质**：**今天新增的未跟踪文件对**（`git status` 显示 `?? PersonAvatar.tsx` 与 `?? PersonAvatar.test.tsx`；第一轮报告时不存在，第一轮前端失败是另外 2 例且已修）
- **确定性**：两次独立全量跑结果完全一致；单文件重跑同样 4 failed / 3 passed（复测仍成立，见下方「根因已钉死」）
- **实测到的组件状态**（失败时的 DOM）：`title="头像加载失败，显示默认头像"`，`<span class="ant-avatar-string">甲</span>`，**没有任何 `<img>`**
  - 对照 `PersonAvatar.tsx:40` 的三元表达式 → 组件的 `error` 为 **true** 且 `src` 为 **undefined**，即 `PersonAvatar.tsx:37` 的 `.catch(() => { if (current) setError(true) })` 被触发，图片链路整条抛错。
- **已核实的相关性**：4 个失败用例的共同点是 fetch mock 返回 `png()`（`PersonAvatar.test.tsx:8`，用 `new Blob(...)` 构造 `Response`）；3 个通过用例分别是「返回 204/空 body」与「只渲染 `PersonAvatarUpload`、不渲染 `PersonAvatar`」。
- **根因已钉死（2026-12-04 修复轮补记）：组件没有问题，是测试 mock 的问题。**
  - 在 `node:22` 容器（与 CI 同版本）跑探针实测：`new Response(new Blob(["synthetic"], {type:"image/png"}), {...})` **直接抛 `TypeError: object.stream is not a function`**。
  - 原因：jsdom 环境里的 `Blob` 是 jsdom 自己的实现，没有 undici 需要的 `.stream()`，undici 的 `Response` 构造器拒绝它 → mock 的 fetch 变成 reject → 组件走 `.catch()` 分支 → 头像永远出不来。
  - **为什么「本地过、CI 挂」**：宿主 node v26 的 `globalThis.Blob` 是 Node 原生实现，vitest 的 jsdom 环境没有覆盖它，`new Response(blob)` 正常；CI 与本审计的门禁都是 node v22.23.5，用的是 jsdom 的 Blob → 必红。**这是环境漂移导致的确定性红，不是偶发红。**
  - **修法**：`png()` 改用字节数组构造响应体（`new Response(new Uint8Array([137,80,78,71]), {headers:{"Content-Type":"image/png"}})`），两个 node 版本行为一致。
  - **验证**：node:22 容器内 `PersonAvatar.test.tsx` → `7 passed`（修前 4 failed / 3 passed，40.6s → 0.69s）；宿主 node 26 同文件 → `7 passed`。
- **每例耗时约 10s**：`src/test/setup.ts:12` 把 `asyncUtilTimeout` 放宽到 10 秒，4 例各白等 10 秒，全量多耗约 40 秒。

### R2-5【P1 · 回归 + 新增】两条守卫同时红

- **AntD 守卫（新增 1 处）**：`apps/web/src/business/features/workforce/FixedContactFields.tsx:89` 使用已废弃的 `<Alert message=...>`，应改 `title`。第一轮 G-3 的 2 处 `closable.onClose` 已修好且未回归。
- **版权头守卫（回归）**：18 个文件同时缺版权声明与许可证指向。第一轮 G-4 修复后为 588 文件 0 违规，现为 666 文件 18 违规。**18 个文件清单**：
  - 迁移 4 个：`a71200000014_candidate_contact_keys.py`、`a71200000015_requisition_contacts.py`、`a71200000016_resume_screening.py`、`a71200000017_roster_demo_login.py`
  - 后端源码 5 个：`platform/roster_demo.py`、`workflow/ats_contact_service.py`、`workflow/ats_contact_v1.py`、`workflow/ats_request_contacts.py`、`workflow/ats_screening.py`
  - 后端用例 4 个：`test_ats_candidate_identity.py`、`test_ats_resume_screening.py`、`test_personal_contact_fields.py`、`test_roster_demo.py`
  - 前端 4 个：`lifecycle/CandidatePanel.test.tsx`、`messaging/inboxEvents.ts`、`business/tabSession.test.ts`、`careers/art/assets.d.ts`
  - 脚本 1 个：`scripts/check-careers-layout.py`

---

## 4. 第一轮结论逐条复核

| 编号 | 第一轮结论 | 本轮状态 | 依据 |
|---|---|---|---|
| G-1 | 2 张 ORM 模型未注册 → `alembic check` 崩溃 | ✅ **仍已修复** | `alembic check` → `No new upgrade operations detected.` |
| G-2 | 2 个唯一约束命名不一致 | ✅ **仍已修复** | 同上；且我查库实测约束名与 ORM 解析名一致 |
| G-3 | 2 处 AntD 废弃 `onClose` | ✅ 原 2 处未回归，**但新增 1 处** `Alert message` | 守卫实跑 |
| G-4 | 129 个新文件缺版权头 | ⚠️ **回归**：18 个新文件缺头 | 守卫实跑 |
| N-1 | 生成器与入库生成物不一致 | ❌ **仍在**，且查明了与版权守卫互斥 | 定向重跑 + 只读比对 |
| N-2 | BPMS 场景测试缺企业版 skipif | ❌ **仍在**（13 例） | 全量 pytest |
| N-3 | 前端可访问标签期望过时 | ✅ **已修** | 本轮唯一红的前端文件是 PersonAvatar |
| N-4 | 通讯录树姓名拆 span | ✅ **已修** | 同上 |
| C-1 / C-2 / C-3 / A-1 / A-2 / D-2 / D-3 | 功能正确性项 | ⬜ **均未改**（第一轮 §7.7 已记为待处理） | 子代理复核报告；我未逐条重验 |
| S-1 | `COREHR_BOOTSTRAP_TOKEN` 公开兜底值 | ⬜ **未改** | 子代理复核；我未重验 |
| S-2 / S-3 | CI 无密钥扫描闸 / 无依赖漏洞闸 | ⬜ **未整改**（`npm audit` 仍 7 条） | 本轮实跑 |
| §7.8 | careers 门户构建不在 CI | ⬜ **仍未闭环**；门户源码 8 → **33** 个文件 | 我亲自数过：`src/careers/` 递归 **33** 个文件 + `src/careers-main.tsx` 存在；且实测 careers 构建可用（`✓ built in 3.63s`）但 CI 不守 |

**复核结论：第一轮问题清单几乎全部成立，没有一条被推翻。** 我唯一证伪的是复核环节提出的三条（见 §5.3）。

> **交叉阅读提醒（第一轮报告自身的残留不一致）**：第一轮 §三之三 的标题写「本批新增 **14** 个迁移」，但同一份报告的「我的四处更正」第 2 条已写明「初审写新增迁移 14 个——**实为 15 个**（`a71200000001~7` 是 7 个不是 6 个；`f3a000000007~014` 是 8 个）。迁移总数实测 49」。即**标题未随更正更新**。本报告一律采用更正后的口径（15 / 49），并已用 `git ls-tree` 独立复核（§1）。

### 4.1 迁移 downgrade 守卫（本轮我重新实测，推翻「3→14」这个流传数字）

我写了 AST 扫描脚本逐文件判定（`scan-downgrade-guards.py`，只读），并**只把 `raise RuntimeError` 算作真守卫**——`EXISTS` 单独出现可能只是 `DROP ... IF EXISTS` 的幂等写法，不算守卫。

- 迁移文件总数 **59**（与 §1 一致）
- **第一轮的 3 个无守卫迁移（`a71200000005` / `a71200000006` / `f3a000000007`）本轮仍然无守卫**，`a71200000006` 依旧直接 `drop_table("ats_profile_parts")`（加密简历表，不可恢复）
- 09:56 后新增的 10 个迁移里：**只有 2 个有真守卫**（`a71200000010`、`a71200000013`）；`a71200000016` 是**混合**（角色删除带 `NOT EXISTS` 保护，但 `drop_table("ats_resume_screenings")` 无保护）；其余 **7 个完全无守卫**（`008` / `009` / `011` / `012` / `014` / `015` / `017`）
- **具体隐患（`a71200000017_roster_demo_login.py:17-22`）**：
  ```python
  op.execute("UPDATE user_accounts SET status='inactive' WHERE demo_phone_digest IS NOT NULL")
  op.drop_column("user_accounts", "must_change_password")
  ```
  注释写「不能把演示账号退化成可用初始密码访问业务的普通账号」，但紧接着**无条件删掉了 `must_change_password` 这道安全网**。日后任何把这些账号重新激活的操作，都会让它们停在公开可知的初始口令上且不再强制改密。

---

## 5. 本轮新发现

### 5.1 我已亲核的（可直接作为结论）

| 编号 | 严重度 | 内容 | 位置 |
|---|---|---|---|
| R2-6 | P1 | **演示口令 `123456` 硬编码**在批量建号逻辑里，且 `deploy/.env` 中 `COREHR_ROSTER_DEMO_ENABLED=true`、`COREHR_ATS_DEMO_ENABLED=true` | `platform/roster_demo.py:119-120` |
| R2-7 | P1 | **投递材料下载无范围校验**：用 `AdminUser`（= `LIFECYCLE_ADMIN`）即可读任意候选人的已投递简历，没有「只能读自己经手」的收窄 | `workflow/ats_submitted_resume.py:21,108-115`；`extended_api.py:80` |
| R2-8 | P1 | **`.gitignore` 未覆盖 `deploy/business.env`**（`git check-ignore` 退出码 1）。`deploy/.env` 已被忽略，但同目录的兄弟文件没有 | `.gitignore` |
| R2-9 | P2 | **账号解绑失效 + 列表截断**：`pagination={false}`、`:189` 有「未绑定」列、`:73 limit=200` 且只用 `items` 丢弃 `total` → 超过 200 个账号时既翻不了页也拿不到真实总数 | `platform/AccountWorkspace.tsx:65,73,113-125,185,189` |
| R2-10 | P2 | **`crypto.randomUUID()` 无降级：8 处调用点 / 6 个文件**（子代理报 6 处，实际是 8 个调用点）。仓库里另有 2 处**已经**写了降级（`atsRequestApi.ts:13`、`GovernanceWorkspace.tsx:98`）→ 说明有人知道这个问题但没有统一处理 | `ContractPanel.tsx:180`、`bpms/designer.ts:24,28`、`BpmsWorkspace.tsx:29,77`、`ApplicationPanel.tsx:189`、`organization/api.ts:24`、`LeaveBalancePanel.tsx:107` |
| R2-11 | P2 | **`bpms_adapter.py` 的 `None` 解引用**：`:259` 的 `session.scalar(...)` 可能返回 `None`，`:261` 直接取 `version.definition["fields"]` → 500。`:258` 的 `if change:` 挡不住 `version` 为空 | `workflow/bpms_adapter.py:259-261` |
| R2-12 | P2 | **`check-business.ps1` 假绿**：`:14-19` 不传 `TEST_DATABASE_URL`，而 conftest `:29-32` 缺失即 `pytest.skip` → 整套集成用例被静默跳过，脚本仍报绿 | `scripts/check-business.ps1` |
| R2-13 | P2 | **`rel="opener"` 违反规范**（应为 `noopener`），2 处 | `ApplicationLedger.tsx:49`、`MyScreenings.tsx:50` |
| R2-14 | P2 | **NOTICE 漏 5 个直接依赖条目**（我逐个对照 `package.json` 的 `dependencies` + `requirements.in` + `requirements.runtime.in` 实测）：前端 `@xyflow/react`；后端 `openpyxl` / `pillow` / `defusedxml` / `greenlet`。其中 `pillow==13.0.0` 是本轮新增依赖 | `NOTICE` |
| R2-15 | P3 | **20 条 `registry.npmmirror.com`** 留在 `package-lock.json` | `apps/web/package-lock.json` |
| R2-16 | P3 | **两个 vite 配置不在 `tsc -b` 覆盖内**：`tsconfig.json:20` 的 `include` 是 `["src", "vite.config.ts"]`，故 `vite.business.config.ts` 与 `vite.careers.config.ts` 本身不做类型检查。**注意：careers 源码（`src/careers/**`）已被 `src` 覆盖，是有类型检查的** —— 第一轮 §7.8 记的「careers 构建产物无 CI 校验」本轮仍未闭环 | `apps/web/tsconfig.json:20` |
| R2-17 | P3 | **孤儿脚本** `scripts/check-careers-layout.py`：全仓 grep `check-careers-layout` 只有它自身 docstring（`:3` 的 Usage）与本报告两处命中，**无任何调用方**（不在 package.json scripts、不在 CI、不被其他脚本引用）。它同时也是 18 个缺头文件之一 | `scripts/` |
| R2-18 | P3 | **垃圾文件 `未命名.canvas`**：实测存在、**2 字节**、`git check-ignore` 退出码 1（**未被忽略**）、`git status` 显示 `??` | 仓库根 |

### 5.2 子代理报告、我未逐条复核的（**不要与 §5.1 同档看待**）

以下来自六个并行审计切面，我**没有**逐条亲核，仅在与我已核实项不冲突时保留：

- **安全/PII 专项（SEC-01 ~ SEC-12）**：除 R2-6 / R2-7 / R2-8 已亲核外，还包括候选人联系方式明文入库、A-1 触发面扩大、bootstrap 兜底值等。**建议按 P1 逐条复验后再动手。**
- **文档一致性（DOC-01 ~ DOC-12）**：521 条相对链接 **0 断链**；归档批次干净；但目录漏登记本次归档与两份新 PLT 文档；导出提示与实现矛盾且被单测锁死；`open-core-licensing-plan.md` 内部自相矛盾。
- **后端走查（B-1 ~ B-7）**：B-1（18 文件缺头）与 B-2（演示口令）已由我亲核；B-3（C-3 表级锁扩大）、B-6（筛选 submit 整列覆盖）、B-7（筛选历史反序列化脆弱）**未复核**。
- **前端走查（F-1 ~ F-6）**：F-1（Alert message）、F-2（缺头）已亲核；F-4 / F-5 已亲核（即 R2-9）；F-6（`window.prompt` 采集原因）**未复核**。

### 5.3 我证伪的三条（不得写入结论）

- **「约束命名静默漂移」（B-4）——误报。** 我查库实测，alembic 已按命名约定建出 `ck_assignment_work_locations_one_relation`、`uq_assignment_work_locations_assignment_id`、`uq_assignment_work_locations_concurrent_id`、`ck_ats_home_content_kind/scope/status/window` 等，与 ORM（`ats_campus.py:23-24` 等）解析名一致；`alembic check` 也是 0 漂移。仅存在 `ck_` 前缀写两遍的**命名冗余**，属外观问题。
- **「schema 也会红」（V-3）——环境假象。** 宿主机 pydantic 2.13.4 与 lock 的 2.10.3 不一致所致；用镜像内 2.10.3 做只读比对，`schema_equal: True`。
- **「downgrade 无守卫 3→14」——统计方向反了。** 该数字来自对 `RuntimeError` 出现次数的 grep，而 `RuntimeError` 恰恰是**有守卫**的信号。我改用 AST 逐文件扫描后按实测重写（见 §4.1）。

---

## 6. 需要你亲自决定的口径（我不替你选）

1. **演示账号是否允许进公开仓**：演示口令 `123456` + 演示开关默认 true。若仓库保持 PUBLIC，这是可直接利用的入口。
2. **ATS 演示门户的暴露姿态**：`deploy/.env` 里 `COREHR_CAREERS_BIND=192.168.101.32`（局域网绑定）。是否只允许内网、是否要加访问控制。
3. **`APP_ENV` 的生产口径**：`deploy/compose.yaml:39` 写死 `APP_ENV: development`。
4. **投递材料读取范围**：R2-7 是否要收窄到「只能读本人经手的投递」。
5. **导出提示披露口径**：文档说「导出不含敏感字段」而实现与单测锁死的是另一套说法——哪个是准的。
6. **bootstrap 兜底值（S-1）**：第一轮就建议单独排期，至今未动。
7. **`deploy/business.env` 处置**：加进 `.gitignore` 还是改成示例文件。
8. ~~**生成器与版权守卫互斥（R2-3）**：让生成器输出头部，还是让守卫排除生成物。~~ **（2026-12-04 已定：选「让生成器输出头部」，`export_contract.render()` 现在会写 `LICENSE_HEADER`，两个守卫不再互斥。）**

---

## 7. 需要你手动执行的清理（我被安全策略拦住，未绕过）

| 项 | 说明 |
|---|---|
| `docker volume rm ehr_mysql_export_20261203` | 221 MB，**含 PII 副本**。`docker volume rm` 属不可逆销毁，策略拦截 |
| `%TEMP%\corehr_verify_*.py` | 第一轮复核子代理留下的临时探针 |
| `未命名.canvas` | 2 字节垃圾文件（R2-18） |

> **本轮自建的一次性资源已由我清理完毕**：`corehr-audit-db` 容器与 `corehr_audit_r2` 网络均已 `stop` + `rm`，复查 `docker ps -a` 与 `docker network ls` 均为空。**你的 compose 栈全程未被动过。**

---

## 8. 可复现命令

```powershell
# 一次性环境（不碰你自己的 compose 栈）
docker network create corehr_audit_r2
docker run -d --name corehr-audit-db --network corehr_audit_r2 --network-alias db `
  -e POSTGRES_USER=corehr -e POSTGRES_PASSWORD=corehr_dev_only `
  -e POSTGRES_DB=corehr_verify_test postgres:16.14-alpine

# 后端全量门禁（宿主仓库 :ro，工作副本 /tmp/api，产物 /out）
docker run --rm --network corehr_audit_r2 `
  -v 'C:\Users\83289\Documents\HRMS\coreHR:/repo:ro' `
  -v 'C:\Users\83289\Documents\HRMS\_local_analysis\audit-r2:/out' -w /tmp `
  -e PYTHONPATH=/tmp/api/src `
  -e 'DATABASE_URL=postgresql+psycopg://corehr:corehr_dev_only@db:5432/corehr_verify_test' `
  -e 'TEST_DATABASE_URL=postgresql+psycopg://corehr:corehr_dev_only@db:5432/corehr_verify_test' `
  corehr-api sh -c 'sh /out/gate-backend.sh 2>&1 | tee /out/backend-gate.log'

# 契约用例必须按真实仓库深度跑（否则 parents[3] 解析到 / 报假 FileNotFoundError）
docker run --rm --network corehr_audit_r2 -v 'C:\Users\83289\Documents\HRMS\coreHR:/repo:ro' `
  -w /repo/apps/api -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/repo/apps/api/src `
  -e 'DATABASE_URL=...' -e 'TEST_DATABASE_URL=...' corehr-api `
  python -m pytest -q -p no:cacheprovider --tb=short tests/test_bpms_contract.py

# 前端门禁（必须容器内 npm ci：宿主 node_modules 缺 lucide-react，已过期）
docker run --rm -v 'C:\Users\83289\Documents\HRMS\coreHR:/repo:ro' `
  -v 'C:\Users\83289\Documents\HRMS\_local_analysis\audit-r2:/out' -w /work node:22-slim `
  sh -c 'sh /out/gate-frontend.sh 2>&1 | tee /out/frontend-gate.log'

# 只读契约比对（必须用 corehr-api 镜像：宿主 pydantic 2.13.4 会造假漂移）
docker run --rm -v 'C:\Users\83289\Documents\HRMS\coreHR:/repo:ro' `
  -v 'C:\Users\83289\Documents\HRMS\_local_analysis\audit-r2:/out' `
  -e PYTHONDONTWRITEBYTECODE=1 corehr-api python /out/check-contract.py

# 逐文件判定 downgrade 守卫（只读 AST 扫描）
docker run --rm -v 'C:\Users\83289\Documents\HRMS\coreHR:/repo:ro' `
  -v 'C:\Users\83289\Documents\HRMS\_local_analysis\audit-r2:/out' `
  -e PYTHONDONTWRITEBYTECODE=1 corehr-api `
  python /out/scan-downgrade-guards.py /repo/apps/api/alembic/versions /out/downgrade-guards.json

# 查库核对约束名（用于证伪「命名漂移」）
docker exec corehr-audit-db psql -U corehr -d corehr_verify_test -c "select conrelid::regclass as tbl, conname, contype from pg_constraint where conrelid in ('assignment_work_locations'::regclass,'ats_campus_windows'::regclass,'ats_home_content'::regclass) order by 1,3,2;"

# 宿主只读守卫
node 'C:\Users\83289\Documents\HRMS\coreHR\scripts\check-license-header.mjs'
node 'C:\Users\83289\Documents\HRMS\coreHR\scripts\check-private-package-isolation.mjs'
```

### 已失败 / 不可重试的做法（避免重走）

- 在容器内把源码拷到 `/tmp/api` 再跑 `tests/test_bpms_contract.py` → `parents[3]` 解析到 `/`，报 `FileNotFoundError: /apps/web/...`（假象）。
- 宿主 Python 跑契约比对 → pydantic 2.13.4 与 lock 2.10.3 不一致，产生「schema 漂移」假象。
- 宿主 `apps/web/node_modules` 缺 `lucide-react`（今天 16:12 才加），直接宿主跑前端门禁会失败。
- PowerShell `Select-String -Path 'apps\api\src\hris\**\*.py'` 在 5.1 **不递归** → 曾误判 `ats_contact_*` 为死代码。
- 含 `\\` 的正则写进 `Get-ChildItem -Recurse | Where-Object` → 被安全策略判为网络共享路径而拦截。
- 命令里先 `Set-Location` 再写文件 → 策略拦（`write/delete targets cannot be verified safely after a command working directory change`）；改用绝对路径 + `git -C`。
- 用 `RuntimeError` 出现次数统计「无守卫迁移」→ 方向反了，那是**有守卫**的信号。
- `docker volume rm`（任何形式）→ 策略拦截，不得绕过。

---

## 9. 只读证明

- 审计开始时 `git status --porcelain -uall` = **542 行**。
- 审计全程结束后（含全部容器门禁、六个子代理、全部只读扫描）实测仍为 **542 行**。
- 写入本报告后实测为 **543 行** —— 多出的那一行就是本报告文件本身（`?? docs/review/code-audit-2026-12-03-r2.md`），除此之外仓库未被本轮改动。
- 未执行任何 `git add` / `commit` / `push` / `checkout` / `stash`。
- 门禁产物全部写在仓库外：`C:\Users\83289\Documents\HRMS\_local_analysis\audit-r2\`。

### 门禁产物清单（仓库外）

`backend-gate.log`、`backend-junit.xml`、`backend-targeted-rerun.log`、`frontend-gate.log`、`frontend-rerun.log`、`npm-audit.json`、`license-guard.txt`、`downgrade-guards.json`、`changed-files.txt`、`check-contract.py`、`scan-downgrade-guards.py`、`gate-backend.sh`、`gate-frontend.sh`、`gate-frontend-rerun.sh`

---

## 10. 修复轮补记（2026-12-04）

本节记录 §3 五个阻断项的**实际修复与验证结果**。审计结论本身未被改写，只在 R2-4 段落补记了钉死的根因（见该节）。

| 编号 | 修法 | 验证 |
|---|---|---|
| R2-1 | `apps/api/tests/integration/conftest.py` 新增共享夹具 `synthetic_personnel_keys`（合成密钥，仅测试用）；`test_roster_demo.py` 3 个用例接入 | 一次性 Postgres + `corehr-api` 容器实跑：3 例由红转绿 |
| R2-2 | `test_bpms_scenario_api.py` 4 个用例加 `@requires_enterprise`（沿用 `tests/enterprise_support.py` 的既有范式，**不改断言、不放宽授权**） | 同上：13 例由红转 skip |
| R2-3 | `export_contract.render()` 改为输出 `LICENSE_HEADER`（与入库 `generated.ts` 逐字节一致），**不重新生成产物** | 同上：契约用例由红转绿 |
| R2-4 | `PersonAvatar.test.tsx` 的 `png()` 改用 `Uint8Array` 构造响应体（根因见 R2-4 段落） | node:22 容器：`4 failed / 3 passed` → `7 passed`（40.6s → 0.69s）；宿主 node 26 同为 `7 passed` |
| R2-5a | `FixedContactFields.tsx:89` `<Alert message>` → `<Alert title>` | `node scripts/check-antd-usage.mjs` → 0 处违规 |
| R2-5b | `node scripts/apply-license-header.mjs` 补 18 个文件 | `node scripts/check-license-header.mjs` → 667 个源文件 0 处违规 |

另外补了两件事：

- **`scripts/check-ci.ps1`**（新增）：一条命令看 CI 结果。之前那套 `gh run view --jq '...含双引号...'` 在 PowerShell 5.1 里会被再解析拆成多个参数，gh 直接报 `accepts at most 1 arg(s)`；新脚本只用 `gh api` + `ConvertFrom-Json`，并支持 `-Sha`（短号自动补齐 40 位）、`-Run`、`-Wait`、`-TimeoutMinutes`。
- **全部 `.ps1` 补 UTF-8 BOM**：PowerShell 5.1 读无 BOM 的 UTF-8 脚本按系统 ANSI（GBK）解码，GBK 双字节会吞掉字符串结尾的引号，`scripts/check-business-portable.ps1` 实测报 3 个解析错误。补 BOM 后 8 个跟踪脚本 + 11 个本机 `tmp/` 脚本全部解析 0 错误。改动是**纯前置 3 字节**，其余内容逐字节未变。

### 10.1 一处需要纠正的过程结论

我在本轮中途说过「R2-3 是审计脚本的挂载假象」（依据是本地跑出的 `FileNotFoundError: '/apps/web/...'`）。**该结论错误**：CI 后端日志里同一用例的失败是 `assert '// Copyright...' == '// BPMS-2026...'`，即文件存在、内容不一致——**R2-3 是真阻断**。本地之所以报 `FileNotFoundError`，是因为审计门禁只把 `apps/api` 挂到容器里，`parents[3]` 解析到了容器根 `/`。报告 §3 的原始结论（生成器不输出版权头、与版权守卫互斥）是对的。

### 10.2 本机 node 版本与 CI 不一致

- CI 与本审计门禁：**node v22.23.5**（`apps/web` 用例跑在 `node:22-slim` 容器内）
- 本机：**node v26.13.1**

差异会造成两类「只在一边红」：

1. **R2-4 就是这么来的**：node 26 的 `globalThis.Blob` 是 Node 原生实现，node 22 下是 jsdom 的实现。
2. 本机全量跑另有 1 例红：`src/business/tabSession.test.ts` —— `localStorage` 在本机 jsdom 环境里是 `undefined`（`TypeError: Cannot read properties of undefined (reading 'clear')`）。**该用例在 CI 的 node 22 上是通过的**（耗时 5ms），所以它不是 CI 阻断项，而是本机环境差异。

> 结论：本轮所有「CI 红」的判定都以 **node 22** 为准；本机 node 26 的结果只能作参考，不能直接当红。
