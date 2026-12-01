---
name: project-doc-harness
description: Organize, update, and audit repository-local project documentation so agents can find authoritative information and resume work across sessions. Use for requests such as “整理一下项目文档” or “更新项目文档”, including documentation setup, structure and navigation, state handoff, outdated content cleanup, and consistency or link checks.
metadata:
  version: "1.5.0"
---

# Project Doc Harness

把仓库变成无记忆智能体可查询、可恢复、可验证、可持续维护的记录系统。提供当前状态和权威地图。

## 核心原则

- 将 `AGENTS.md` 保持为短小稳定的入口和任务路由。
- 将跨会话必需的上下文以持久入口和必要摘要记录在仓库中；外部权威来源注明位置、适用版本或日期及访问条件。
- 从入口到当前状态、索引、专题文档逐层展开，按任务加载上下文。
- 区分稳定事实、活跃状态和易变运行事实，并让更新频率与验证证据匹配其半衰期。
- `PROJECT_STATE.md` 和活跃计划的 `Resume snapshot` 是当前快照。替换更新并下沉历史，禁止按轮次追加日志。
- 将计划、决策、进度、否决理由和技术债务视为一等工件；完成计划前提升其中的持久知识。
- 优先把可机械判断的规则做成检查。
- 保留用户修改和仍有价值的内容；先盘点、再迁移，在已有授权范围内执行。

## 同一事实怎么写

1. 每个事实有一个可核实的主要来源（文档、代码、配置或运行记录）。完整规则和易变当前值只在一处维护，其他文档放链接、不抄细则。
2. 入口文档（如 `AGENTS.md`）可保留一句话的高风险红线提醒并链接主来源，防止新会话踩雷。
3. 其他专题文档只写该事实对本领域的影响并链接主来源，不重复完整定义。
4. 历史记录带日期和适用范围保留当时事实，不冒充当前规则。

检验时，如果同一个易变细节每次变动都要手工改三四篇当前文档（链接数不计入），就把它收回到主来源。

## 选择工作模式

根据用户目标选择工作模式，必要时组合使用。

| 模式 | 何时使用与做什么 |
| --- | --- |
| Scaffold | 新仓库缺少入口或必要工件时，创建最小文档骨架。 |
| Migrate | 文档散乱时，先盘点和映射，再在已有授权范围内移动或整合。 |
| Audit | 检查结构、入口、链接、元数据、生命周期、新鲜度和可恢复性。默认只读，不编辑文件。 |
| Garden | 日常任务收尾用[增量核查](#日常任务收尾增量核查)。定期深度整理走完整工作流，结合现状修正文档、提炼计划结论、归档历史和登记技术债务。 |

在获准修改文档的任务中，默认可修复失效链接或锚点、更新索引和元数据、同步受影响文档、将被取代的快照原位降为历史记录，以及执行已获授权的迁移移动。超出已有授权的批量移动或重命名、删除去留不明的历史内容、变更未获授权的产品范围、编辑代码注释或 CI，须先确认。Audit 默认只读，不适用上述修复权限。

### 日常任务收尾增量核查

1. 只检查本次变更影响的文档和引用，按需同步。
2. 仅当项目级判断或入口发生变化时，才更新 `PROJECT_STATE.md`。
3. 运行仓库范围的 `check --strict` 或项目原生的等价检查。交付时报告结果。若无需更新文档，在交付回复中写明“已检查受影响文档，无需更新”。

到此结束，不回到第 8 步做完整冷启动验收。检查发现的问题按本次授权范围处理，其余在交付时说明。

## 语言约定

正文和普通标题（包括 `AGENTS.md` 中的标题）可以用中文。使用内置 `doc_harness.py` 时，frontmatter 键名和枚举值、`None` / `Unknown` / `Not applicable`，以及脚本检查的 `PROJECT_STATE.md`、计划与 `Alternatives considered` 的结构标题和字段标签，须保留模板中的英文写法。需要本地化结构标题或标签时，使用项目原生检查器。

## 工作流

### 1. 读取仓库约束

先读取仓库根目录及相关子目录的 `AGENTS.md`、贡献指南、构建配置和已有文档索引。确认工作区是否有用户未提交的修改。以项目已有规则为准，按需采用通用模板。

### 2. 盘点事实来源与状态

使用 `rg --files` 找出 Markdown、配置、模式、生成物、计划和运行状态文件。为每类信息记录：

- 当前路径和读者；
- 属于稳定事实、活跃状态还是易变事实；
- 是否仍与代码和实际环境一致；
- 主要权威来源与取代关系；确认事实需更新后，用旧表述、名称、路径及引用跨文档搜索关联位置，阅读命中上下文，区分当前说明与历史证据；
- 验证方式、验证环境与最近证据，以及影响后续动作的跨团队或外部责任边界；
- 应保留、整合、提升、归档还是生成。

对旧仓库，先列出旧路径与新路径的对应关系，再执行已获授权的批量移动。产品意图缺少确认依据时，标记为待确认。

发现项目已有 skill 或失效引用时，按 [项目 skills 的文档管理](references/project-skills.md) 核对入口、引用、流程归属和产物位置。查找隐藏目录可用 `rg --files --hidden`。

### 3. 设计最小信息架构

按项目需要从下列示例中选用工件，优先沿用已有路径。

```text
AGENTS.md
ARCHITECTURE.md
docs/
├── PROJECT_STATE.md
├── design-docs/
│   ├── index.md
│   └── core-beliefs.md
├── product-specs/
│   └── index.md
├── exec-plans/
│   ├── active/
│   ├── completed/
│   └── tech-debt-tracker.md
├── generated/
├── operations/
├── references/
├── QUALITY_SCORE.md
├── RELIABILITY.md
└── SECURITY.md
```

按[文档契约](references/doc-contracts.md)声明适用工件及其路径。初始化与检查共用这份清单，检查时报告清单中缺失的工件。需要补建的文档可先登记在索引。跨会话、有活跃计划、多环境或持续运维的项目还须读取[恢复契约](references/resumability.md)。

按用途选择记录层级。无需留档的工作只在交付回复或提交说明中交代；只需留证时用轻量证据；需要跨会话交接、分阶段跟踪或持续处理阻塞时用活跃执行计划。单次评审形成的持久决策可直接写入权威设计文档。详见[记录分层](references/doc-contracts.md#记录分层)。

### 4. 写入口地图

根 `AGENTS.md` 以约 100 行为目标。121–150 行告警（`--strict` 失败），151 行及以上报错。子目录的局部 `AGENTS.md` 不受这项行数检查限制。根入口只保留：

- 项目一句话目标与关键边界；
- 常用构建、测试、格式化和验证命令；
- 不可违反的少量仓库级规则；
- 当前状态、权威文档地图以及按任务选择阅读材料的指引；
- 变更后必须运行的检查。

把架构、产品、可靠性和安全细节放入各自权威文档。为子系统添加局部 `AGENTS.md`，仅当它确实拥有不同命令或约束。

### 5. 建立可恢复的当前状态

跨会话、有活跃计划、多环境或持续运维的项目使用 `docs/PROJECT_STATE.md`（或映射后的等价路径）保存短小的状态胶囊。它维护项目阶段、工作优先级、跨任务阻塞和活跃计划入口；对环境差异、验证结论、既有决策及其重审条件，只保留影响项目判断的摘要和来源链接。

每个活跃计划在正文顶部维护 `Resume snapshot`，作为该任务下一动作、阻塞和最近验证的主要落点。任务变化先更新相关计划；只有影响项目阶段、优先级、跨任务阻塞或入口时才更新项目状态，并以摘要和链接引用计划。没有活跃计划时，可在项目状态中直接维护项目级下一动作和验证。

- 更新 `PROJECT_STATE.md` 前确认旧验证计数、发布日志和排障步骤已存入所属计划、运维文档或验证记录，再原位替换旧段落。只留影响当前项目判断的摘要和来源链接，多环境差异宜用简表。项目状态不超过 100 行，正文可读字符不超过 1800。
- 更新 `Resume snapshot` 前将上一轮进展、发现和验证按日期分别移入计划内的 `## Progress`、`## Discoveries`、`## Validation`，再原位更新。只留模板中的当前状态字段和最近一次验证，正文可读字符不超过 1500。计数口径见[恢复契约](references/resumability.md)。

项目状态区分 `active`、`waiting` 和 `idle`。等待时记录等待对象、解除条件和恢复后的动作，空闲时记录再次启动的条件。已核实没有差异填 `None`，尚待核验填 `Unknown`，不适用填 `Not applicable`。

### 6. 管理文档与计划生命周期

为手写当前状态、架构、设计、产品、计划和运行文档添加 `doc_type`、`status`、`last_reviewed`，按文档契约区分草案、已批准、已实现及退役状态。产品目标、实现和部署分别核验；被取代内容链接替代来源，退役内容记录原因。

`owner` 可省略。填写前先问自己“知道是谁，会改变下一步动作吗？” 仅在跨团队或外部责任边界影响下一步动作时填写真实人员或实际团队。个人或小团队项目不必凭空造角色名，也不用填占位值。

当前说明失效时在原位置修正。退役材料按内容而非目录名处理：项目自有历史先提升有效规则、转接剩余工作，再归档并保留索引，不排除扫描；外部冻结副本和临时运行产物只排除对应子路径。去留不清楚时先保留原文，核实依据后再处理。详见[归档与排除](references/doc-contracts.md#归档与排除)。

按信息半衰期检查新鲜度。

- 稳定文档（`active` 的架构、产品规格、安全、可靠性、运行和技术债务文档，以及 `implemented` 的决策）和 `work_status: idle` 的项目状态不因日期久远告警，但仍校验 ISO 日期格式和日期不得在未来。`review_trigger` 是否触发复审由变更或内容审阅判断，脚本不自动判定。
- 停滞检查用 `--stale-days`，只覆盖 `active` 或 `blocked` 的计划、处于 `status: active` 且 `work_status` 为 `active`、`waiting` 或省略该字段的项目状态、`proposed` 或 `accepted` 的决策，以及所有 `draft` 文档。
- 非历史文档出现 `observed_at` 或 `observation_max_age_days` 时，独立检查实际运行观测的年龄。上限为 `observation_max_age_days`，未设置时用 `--stale-days`，即使文档稳定或项目空闲也照常检查。

`updated_at` 记录最近一次实质工作状态变化，更新阻塞或下一动作也算。`last_reviewed` 记录最近一次确认内容仍符合实际的日期，即使正文未改也可在核验后更新。计划和项目状态优先用 `updated_at` 判断是否停滞，仅在省略该字段时回退到 `last_reviewed`。有 `updated_at` 时仍校验 `last_reviewed` 的格式并检查是否在未来。两者不必同步，均不能刷新 `observed_at`。

历史文档保留原日期，不因日期久远告警。若当前规则仍引用它们，在适用条件变化时复审。详见[新鲜度契约](references/doc-contracts.md#新鲜度契约)。

关闭计划前必须：

1. 将持久决策提升到设计文档或已实施决策；
2. 同步产品、架构和运行状态；
3. 将未完成事项转入新计划或技术债；
4. 保存仍能防止未来误判的重要否决理由；
5. 记录最终 commit、环境、命令和结果；
6. 更新项目状态后再移动到 `completed/`。

### 7. 编码反馈回路

不要在 `AGENTS.md` 或仓库脚本中写死个人主目录下的安装路径，例如 `/Users/<user>/.codex/skills/...` 或 `~/.gemini/...`。按项目的协作方式选择调用入口。

- **轻量、本地项目**：由当前工具定位自己安装的 `project-doc-harness` skill，或设置 `DOC_HARNESS_SKILL_DIR` 指向该安装目录。通过变量调用时，未设置或为空应明确报错。
- **团队、CI 或自定义格式项目**：`AGENTS.md` 只记录从仓库根目录执行的相对命令，例如 `python3 scripts/doc_harness.py check --root . --strict`。在 `scripts/` 中随仓库提交固定版本的检查脚本，或使用能读取项目原格式的原生检查器，不依赖任一工具的个人安装目录。

从仓库根目录运行本地审计的示例：

```bash
python3 "${DOC_HARNESS_SKILL_DIR:?Set DOC_HARNESS_SKILL_DIR to the installed skill directory}/scripts/doc_harness.py" check --root . --strict
```

下面的 `<skill-dir>` 由当前工具定位，`<repo>` 替换为目标仓库路径：

```bash
python3 <skill-dir>/scripts/doc_harness.py init --root <repo>
python3 <skill-dir>/scripts/doc_harness.py init --root <repo> --with architecture --with design-docs
python3 <skill-dir>/scripts/doc_harness.py init --root <repo> --with-project-state
python3 <skill-dir>/scripts/doc_harness.py check --root <repo>
python3 <skill-dir>/scripts/doc_harness.py check --root <repo> --strict --stale-days 90
```

`init` 在空仓库中默认只创建 `AGENTS.md`。用 `--with <role>` 启用默认路径的工件，或在根目录 `doc-harness.json` 中声明角色与自定义路径。没有配置时，`check` 按已有默认路径识别工件。`--with-project-state` 等价于 `--with project-state`。

初始化只创建缺失的 Markdown，保留所有已有 Markdown；显式选项会保存工件配置并保留已有 `exclude`。新建 `AGENTS.md` 时生成所选工件的导航；已有入口缺少项目状态链接时报告待补项，由文档维护步骤补齐后再验收。`check` 对选用工件执行结构和契约检查；活跃计划必须从项目状态的 `Active work` 直接或经活跃计划索引到达。检查器支持范围与未覆盖内容见 [文档契约中的检查边界](references/doc-contracts.md#机械检查与内容审阅)。`--strict` 将警告视为失败。

### 8. 验证并交付

完整工作流中的文档变更按下列步骤验收。日常任务收尾按[增量核查](#日常任务收尾增量核查)结束，不进入本步骤。

1. 按上一步约定的入口运行 `check --strict` 或项目原生的等价检查，再运行仓库自带的文档 lint、链接或生成校验；
2. 对照权威来源核实修改的事实。用旧表述、名称和路径搜索整个仓库，核对相关摘要和引用。更新当前说明，给历史记录标明适用范围，列出仍待核实的差异。
3. 从 `AGENTS.md` 核对恢复路径中的使命、阶段、优先工作或等待/空闲、恢复条件、阻塞、权威、环境、验证及决策重审条件；链接所指内容须支持相应判断；
4. 在交付报告或已有验证记录中写明运行的检查、结果和内容审阅结论。项目正文保留后续使用所需的事实、来源，以及影响下一步的待验事项。

## 决策准则

- 发现冲突时，产品目标查已批准的规格或决定，实现情况查代码和测试，部署情况查目标环境记录。依据证据判断应修正文档、修复实现还是继续迁移。原因待定时记录差异，交由相应负责人确认。
- 文档经常失真且规则可自动判断时，增加 lint、结构测试或生成器。
- 修改生成物时更新其生成输入，再执行生成命令。
- 敏感信息、密钥、聊天记录和受限外部资料保留在获准的存储位置。文档按访问权限引用必要来源。
