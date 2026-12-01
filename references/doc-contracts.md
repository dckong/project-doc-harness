# 文档契约与模板

## 目录

- [最小结构](#最小结构)
- [工件选择与路径映射](#工件选择与路径映射)
- [信息状态](#信息状态)
- [资料放在哪里](#资料放在哪里)
- [记录分层](#记录分层)
- [元数据约定](#元数据约定)
- [语言约定](#语言约定)
- [新鲜度契约](#新鲜度契约)
- [生命周期](#生命周期)
- [文件契约](#文件契约)
- [迁移规则](#迁移规则)
  - [归档与排除](#归档与排除)
- [机械检查与内容审阅](#机械检查与内容审阅)
- [质量评分](#质量评分)

## 最小结构

按项目复杂度选用所需工件。以下路径是默认约定，允许映射到项目已有的等价位置。

| 工件 | 何时需要 | 权威内容 |
| --- | --- | --- |
| `AGENTS.md` | 所有 AI 参与开发的仓库 | 导航、命令、少量不可违背规则、任务路由 |
| `ARCHITECTURE.md` | 两个以上组件或存在明确依赖边界 | 系统地图、模块职责、依赖方向 |
| `docs/PROJECT_STATE.md` | 跨会话、有活跃计划、多环境或持续运维 | 项目阶段、工作优先级、跨任务阻塞和计划入口；必要的环境与验证摘要 |
| `docs/design-docs/` | 存在跨模块设计决策 | 设计动机、约束、决策、替代方案和生命周期 |
| `docs/product-specs/` | 行为由产品意图决定 | 用户行为、验收标准、非目标 |
| `docs/exec-plans/` | 复杂或跨会话任务 | 可恢复的进度、决策、验证、关闭记录和债务 |
| `docs/operations/` | 有部署、外部依赖或运行状态 | 目标环境与实际观测、验证和恢复方式 |
| `docs/generated/` | 模式、API 或依赖信息可自动生成 | 标注来源与生成命令的只读快照 |
| `docs/references/` | 智能体必须离线查阅外部规范 | 经许可落库的稳定参考资料 |
| `docs/QUALITY_SCORE.md` | 大型仓库需要持续补齐知识 | 各领域已发现的文档缺口和下一步 |
| `docs/RELIABILITY.md` | 有运行时或运维责任 | SLO、失败模式、可观测性、恢复 |
| `docs/SECURITY.md` | 处理鉴权、数据或发布 | 威胁边界、敏感数据和验证要求 |

`PROJECT_STATE.md` 是状态胶囊，不是新的产品、架构或部署事实源。详细恢复规则见 [resumability.md](resumability.md)。

## 工件选择与路径映射

`AGENTS.md` 是唯一无条件要求的入口。其余工件按上表的适用条件选择，初始化和检查共用仓库根目录的 `doc-harness.json`：

```json
{
  "artifacts": {
    "architecture": "handbook/system.md",
    "design-docs": "handbook/decisions",
    "plans": "docs/exec-plans",
    "project-state": "docs/PROJECT_STATE.md"
  },
  "exclude": ["archive/imported", "external-copies"]
}
```

- 顶层必须包含对象 `artifacts`，可选字符串数组 `exclude`；不接受其他顶层键。`artifacts` 中列出的角色表示已采用；路径必须位于仓库内。文件角色指向文件，目录角色指向目录。
- 初始化和检查采用清单中声明的角色。清单内的文件或目录缺失时报错，缺口保留到补齐时。
- 支持的文件角色：`architecture`、`project-state`、`tech-debt`、`quality`、`reliability`、`security`。
- 支持的目录角色：`design-docs`、`product-specs`、`plans`、`operations`、`generated`、`references`。设计与产品目录需要 `index.md`；计划目录下需要 `active/index.md` 与 `completed/index.md`。
- `plans` 和 `tech-debt` 分别选择。项目有活跃计划时，必须同时维护 `project-state`。
- `doc-harness.json` 中的工件映射只指定路径，不会适配工件内部的自定义格式。项目采用不同的元数据、状态或章节格式时，在仓库侧使用原生解析器读取原格式并验证等价契约。
- `exclude` 可列出需跳过扫描的仓库相对文件或目录。不能使用空字符串、`.`、`..`、以 `/` 或 `\` 开头的路径、Windows 盘符路径，或通过符号链接指向仓库外。排除项不能与 `AGENTS.md`、`doc-harness.json` 或任何已声明的工件路径重合、包含对方或被对方包含。
- 排除项按路径段匹配，例如 `archive/a` 排除 `archive/a/notes.md`，不排除 `archive/ab/notes.md`。被排除的 Markdown 不作为出链或 TODO/TBD 计数的来源；其他文档仍可以链接到它们，检查器照常验证链接目标和适用的锚点。

首次采用默认路径时，可以运行 `init --root <repo> --with architecture --with design-docs`；`--with` 可重复使用，选择会写入配置，后续 `check` 无需重复参数。自定义路径时先写配置，再运行 `init`；生成的导航链接会按目标位置调整。已有正文和其中的链接仍需按迁移映射核对。

没有配置时，脚本按已存在的默认路径识别可选工件；空仓库默认只初始化 `AGENTS.md`。一旦存在 `doc-harness.json`，清单即为准，`"artifacts": {}` 表示未选用可选工件，不继承无配置时对默认路径的自动识别。无配置的兼容模式无法发现整个可选工件被删除，或自动识别非默认路径，因此正式接入 CI、采用自定义路径或需要检查缺失工件时应提交配置。

选择设计文档目录时先生成索引，有原则或决策需要记录时再创建 `core-beliefs.md`。初始化只创建缺失的 Markdown，保留已有 Markdown。显式 `--with` 在更新配置前先合并并校验工件，保留已有排除列表，列表为空时省略 `exclude`。已有 `AGENTS.md` 缺少项目状态链接时，按 `ACTION_REQUIRED` 补上链接。用项目事实填写模板中的 TODO/TBD。

## 信息状态

文档类型说明事实属于哪里；信息状态说明它多久可能失效：

| 类型 | 示例 | 维护方式 |
| --- | --- | --- |
| 稳定事实 | 使命、边界、架构职责、已实施决策、技术债务台账 | 设计或相关事实变化时复审，并链接机械约束 |
| 活跃状态 | 当前阶段、计划、阻塞、待决方案 | 任务状态变化时更新，并提供明确下一动作 |
| 易变事实 | 部署版本、节点、外部服务、运行配置 | 记录观测日期、环境、验证命令和局限 |

产品目标引用已批准的规格或决定，实现状态引用代码和测试，部署状态引用目标环境的运行记录。

## 资料放在哪里

1. 每个事实有一个可核实的主要来源（文档、代码、配置或运行记录）；完整规则和易变当前值只在一处维护，其他文档放链接、不抄细则。
2. 入口文档（如 `AGENTS.md`）可保留一句话的高风险红线提醒并链接主来源，防止新会话踩雷。
3. 其他专题文档只写该事实对本领域的影响并链接主来源，不重复完整定义。
4. 历史记录带日期和适用范围保留当时事实，不冒充当前规则。

检验标准：如果同一个易变细节每次变动都要手工改三四篇当前文档（链接数不计入），就把它收回到主来源。

以 `.env` 和凭据为例：

- `SECURITY.md`：不得提交 `.env` 或凭据，完整说明如何注入、轮换和处置泄露。
- `AGENTS.md`：不要提交 `.env` 或凭据，细则链接到 `SECURITY.md`。
- `operations/`：部署验证只检查变量是否注入，不打印值，并链接 `SECURITY.md`。
- 发布记录：2025-01-12，v1.4 预发布环境验证凭据注入通过，未记录凭据值。

## 记录分层

按后续用途选择最轻的记录方式。

1. **无需持久记录**：一次性小改动或本地自检，只在交付回复或提交说明中交代，不新建文档。
2. **需留证，不需跟踪跨会话状态**：单次验证、缺陷回归、现场回放或评审，记入项目选定的轻量证据目录，如 `docs/verification/` 或 `docs/reviews/`，由 `index.md` 提供入口。文件名带日期，正文记录日期、commit 或版本、环境、命令、结果和未覆盖的范围。不要求 YAML frontmatter，也不需要执行计划的 `Resume snapshot` 或 `Completion notes`。`PROJECT_STATE.md` 中被新结论替换的验证摘要，可下沉到这里供追溯。
3. **需跟踪执行状态**：涉及跨会话交接、多阶段跟踪或持续阻塞时，在 `docs/exec-plans/active/`（或映射后的等价位置）建[执行计划](#执行计划)。

单次评审直接形成的持久决策写入相应的权威设计文档，不必为记录决策另建执行计划。

## 元数据约定

对当前状态、架构、设计、产品、计划、技术债务、运行、安全和可靠性文档使用 YAML frontmatter：

```yaml
---
doc_type: project-state | architecture | decision | product-spec | plan | tech-debt | operations | reliability | security
status: status-for-this-doc-type
last_reviewed: YYYY-MM-DD
---
```

可选或按类型要求的字段：

- `owner`: 可省略。只问「知道是谁，会改变下一步动作吗？」仅在跨团队或对外责任边界明确且答案是「会」时，才写实际负责的人或团队。个人或小团队项目不要虚构职位。对 `active`、`blocked`、`accepted` 和 `implemented` 文档，省略 `owner` 不告警，显式留空或填写 `TBD`、`TODO`、`Unknown`、`None`、`Not applicable` 会告警（不区分大小写）。
- `verified_commit`: 文档最近与之核验的 commit 或明确的工作树标识；`project-state` 必填，未核验时明确写 `Unknown` 并在 `Last verified` 说明局限。
- `observed_at`: 易变运行事实的实际观测日期或时间。
- `environment`: `local`、`test`、`staging`、`production` 或项目定义的环境。
- `supersedes`: 当前文档取代的仓库相对路径。
- `superseded_by`: 取代当前文档的仓库相对文件路径；`superseded` 必填，`deprecated` 有替代来源时填写。
- `deprecation_reason`: 退役原因，所有 `deprecated` 文档必填。
- `generated_from`: 生成输入或命令；出现此字段时不要手工编辑正文。
- `review_trigger`: 触发复审的代码目录、事件或版本，由变更或内容审阅判断是否触发。脚本不自动判定。
- `updated_at`: 计划或项目状态最近一次实质工作状态变化的日期，包括更新阻塞或下一动作。
- `observation_max_age_days`: 正整数，设置 `observed_at` 的有效期；未设置时使用 `--stale-days`。
- `work_status`: 项目状态的工作状态，`active`、`waiting` 或 `idle`；独立于文档生命周期 `status: active`。旧文档省略时按工作活跃处理。

日期和验证证据按实际情况填写。`verified_commit` 指向最近实际核验的代码或工作树，不要求它包含随后提交的纯文档修改。

## 语言约定

正文和普通标题（含 `AGENTS.md` 的标题）可以使用中文。使用内置 `doc_harness.py` 时，frontmatter 键和枚举、`None` / `Unknown` / `Not applicable`，以及 `PROJECT_STATE.md` 和执行计划中脚本检查的结构标题与字段标签、设计决策的 `Alternatives considered` 标题，都保留模板中的英文名称。需要本地化这些结构标题或字段标签时，使用项目原生检查器验证等价契约。

## 新鲜度契约

新鲜度按信息半衰期分为三层。

1. **稳定文档和空闲项目**不因 `last_reviewed` 或 `updated_at` 久远告警。适用范围包括 `active` 的 `architecture`、`product-spec`、`security`、`reliability`、`operations`、`tech-debt`，`implemented` 的 `decision`，以及 `work_status: idle` 的 `project-state`。检查器仍校验适用日期的 ISO 格式，并要求日期不在未来。设计、依赖或风险发生变化时，按 `review_trigger` 在变更或内容审阅中判断是否复审，脚本不自动判定。
2. **活跃或待处理工作**会因工作状态或复审日期超过 `--stale-days` 而告警。仅覆盖 `active` 或 `blocked` 的 `plan`、`status: active` 且 `work_status` 为 `active`、`waiting` 或省略该字段的 `project-state`、`proposed` 或 `accepted` 的 `decision`，以及所有 `draft` 文档。
3. **易变运行观测**的有效期独立检查。非历史文档出现 `observed_at` 或 `observation_max_age_days` 时，`observed_at` 的年龄超过 `observation_max_age_days` 就会告警，未指定上限时用 `--stale-days`。稳定文档和空闲项目也检查。只有取得新的实际运行观测才更新 `observed_at`。可用 ISO 日历日期或 ISO 8601 时间，脚本按日检查，小时级有效期由项目工具检查。

`updated_at` 记录最近一次实质工作状态变化，更新阻塞或下一动作也算。`last_reviewed` 记录上次确认内容仍符合实际的日期，即使正文未改也可在核验后更新。计划和项目状态需要做停滞检查时，优先用 `updated_at`，仅在省略该字段时回退到 `last_reviewed`。有 `updated_at` 时仍校验 `last_reviewed` 的 ISO 格式并检查是否在未来。两者不必同步，均不能刷新 `observed_at`。

`completed`、`cancelled`、`rejected`、`superseded`、`deprecated` 保留历史日期。检查器仍校验适用日期（包括运行观测）的格式和是否在未来，并校验现有的 `observation_max_age_days` 是否为正整数，但不发出日期年龄告警。若当前规则仍引用这项历史判断，在引用处注明适用条件，条件变化时复审。

对尚未核实的事实填 `Unknown`，检查器会提示证据缺口。已确认没有填 `None`，不适用填 `Not applicable`。必填的替代文档或日期按各自字段契约填写。

## 生命周期

各类文档的状态与含义如下。

| `doc_type` | 允许状态 | 语义 |
| --- | --- | --- |
| `project-state` | `active` | 当前恢复入口 |
| `architecture`、`product-spec`、`operations`、`reliability`、`security` | `draft`、`active`、`deprecated` | 未确认、当前权威、已失效 |
| `decision` | `proposed`、`accepted`、`implemented`、`rejected`、`superseded` | 待决、已批准待实施、已落地、已否决、被取代 |
| `plan` | `active`、`blocked`、`completed`、`cancelled` | 执行中、受阻、完成、取消 |
| `tech-debt` | `active`、`deprecated` | 当前 tracker 或已退役（可有替代系统） |

权威性规则：

- 生效的产品规格定义目标行为。`accepted` 表示决策已获批准，`implemented` 需要实施证据，部署情况查目标环境的运行记录。
- `draft` 和 `proposed` 分别标记草案和待审提案。
- 计划的 `active`、`blocked` 描述执行进度，项目状态的 `active` 标记当前恢复入口。
- `completed` 和 `cancelled` 保存执行历史。仍然有效的产品与架构决定归入相应权威文档。
- `rejected` 保存仍能阻止未来误判的负面知识。
- `superseded` 不再是当前事实，必须通过 `superseded_by` 指向替代文件。`deprecated` 记录 `deprecation_reason`；功能下线或规范撤销可以没有后继文档，有后继时再提供链接。

计划目录必须与状态一致：`active/` 只容纳 `active` 或 `blocked`，`completed/` 只容纳 `completed` 或 `cancelled`。

## 文件契约

### `AGENTS.md`

根入口以约 100 行为目标并保持稳定。121–150 行告警（`--strict` 失败），151 行及以上报错；子目录的本地 `AGENTS.md` 不适用根入口行数检查。

导航模板如下：

```markdown
# Repository Guide

## Mission and boundaries
## Commands
## Non-negotiable rules
## Documentation map
## Task routing
## Before finishing
```

任务路由应写成条件导航，例如：修改 API 前读取架构和 API 设计文档；修改结算行为前读取对应产品规格。存在项目状态工件时必须从根入口链接其实际路径。避免塞入所有专题规则。

### `ARCHITECTURE.md`

使用 `doc_type: architecture`，写系统地图而非逐文件说明：

```markdown
# Architecture
## Context and scope
## Components and responsibilities
## Dependency direction
## Data and control flow
## Cross-cutting concerns
## Enforced invariants
## Where to learn more
```

链接可执行约束（lint、测试、模式）。如果架构规则没有任何验证手段，明确标注该风险。`draft` 表示尚不能作为最终架构依据；已确认但仍有局部缺口的当前架构使用 `active`，并显式记录缺口。

### `docs/PROJECT_STATE.md`

使用 `doc_type: project-state`、`status: active`、`work_status` 和 `verified_commit`。正文包含：

```markdown
# Project State
## Current phase
## Now
## Next action
## Blocked or awaiting
## Active work
## Environment divergence
## Last verified
## Decisions and review conditions
```

`Decisions and review conditions` 链接既有决策，摘要其适用前提和重审触发条件；旧标题 `Do not reopen` 仍可被检查器识别，维护时逐步采用新标题。

项目状态是当前快照，原位替换，禁止按轮次追加日志。确认已将旧验证计数、发布日志和排障步骤存入所属计划、运维文档或[轻量证据记录](#记录分层)后，再用影响当前项目判断的摘要和来源链接替换旧段落。多个环境的 `Environment divergence` 宜用简表。篇幅须同时满足 ≤ 100 行且正文可读字符 ≤ 1800；可读字符不含 frontmatter、Markdown 标题、链接 URL 与空白，链接显示文字计入。

有活跃计划时，`Next action` 指向当前优先计划的快照，`Last verified` 链接影响项目判断的验证记录，不逐项复制任务字段。无计划时可在此直接维护下一动作和验证。等待或空闲时增加 `Resume when` 章节。详细模板、触发条件和冷启动验收见 [resumability.md](resumability.md)。

`## Active work` 必须用实际 Markdown 链接覆盖映射后 `active/` 直属的 `active` 和 `blocked` 计划。可以直接链接计划（可带 `#resume-snapshot` 等锚点），也可以用不带片段的链接指向映射后的 `active/index.md`，再由索引用实际链接指向各计划。每段相对链接以所在文档的目录为基准，文件名或链接显示文字本身不算入口。多计划项目宜将完整清单放在索引，让项目状态维持在 100 行和 1800 可读字符以内。

### 设计决策

使用 `doc_type: decision`：

```markdown
# Decision title
## Context
## Goals and non-goals
## Constraints
## Decision or proposal
## Alternatives considered
## Consequences
## Verification
## Related sources
```

`proposed` 说明待决方案、验收和风险；`accepted` 记录批准依据，明确标为待实施，有实施计划时提供链接；`implemented` 用现在时说明已生效机制并链接验证证据；`rejected` 说明仍可能被重新提出的方案为什么不成立；`superseded` 链接替代文档。`design-docs/index.md` 默认只列文档链接，状态能帮助读者选择时才加状态列。复审日期留在各文档的 frontmatter，索引不重复维护，也不设 `owner` 列。

### 产品规格

使用 `doc_type: product-spec`：

```markdown
# Capability name
## User problem
## Desired behavior
## Non-goals
## Acceptance criteria
## Edge cases
## Analytics or observability
## Related implementation
```

验收标准应可测试。不要让产品规格变成当前实现的重复叙述；目标行为与当前实现存在差异时显式链接项目状态或执行计划。`product-specs/index.md` 同样默认只列文档链接，仅在有助于选择时加状态列，不重复 `owner` 或复审日期。

### 执行计划

使用 `doc_type: plan`。活跃计划在长正文之前提供恢复快照：

```markdown
# Outcome
## Resume snapshot
- Current state:
- Next action:
- Blocked by:
- Awaiting:
- Resume when: blocked 计划必填；active 计划可省略
- Last verified:
  - commit:
  - environment:
  - commands:
  - date:
## Context
## Scope and non-goals
## Milestones
## Progress
## Discoveries
## Decision log
## Validation
## Completion notes
```

`Resume snapshot` 是原位替换的当前快照，禁止按轮次追加日志，正文可读字符 ≤ 1500。先将上一轮的进展、发现和验证按日期分别移入计划内的 `## Progress`、`## Discoveries`、`## Validation`，再替换快照，只留模板中的当前状态字段和最近一次验证，不增加多轮验证字段或叠加带日期的修复条目。

项目状态的 `Active work` 直接或通过 `active/index.md` 链接计划，优先计划的快照可从 `Next action` 直达。`blocked` 计划在 `Resume when` 写明解除阻塞的条件，在 `Next action` 写恢复后的动作。尚未核实的事实填 `Unknown` 并注明核验位置。

完成或取消计划时，`Completion notes` 必须包含：

```markdown
### Outcome
### Durable decisions promoted
### Product or architecture updates
### Remaining work transferred
### Rejected alternatives recorded
### Final validation
```

每节提供链接、证据或明确的 `None`。持久结论、未完成工作和否决理由拥有新位置后，才更新项目状态并把计划移动到 `completed/`。详细关闭顺序见 [resumability.md](resumability.md)。

### 技术债务 tracker

使用 `doc_type: tech-debt`。每项包含 `ID`、影响范围、风险、证据、推荐方向和状态。台账的复审日期记录在 frontmatter。只登记有证据支持的债务；跨团队或对外责任归属会影响下一步时，可在相关条目中注明实际负责人或团队。计划关闭时未排期工作必须进入新计划或 tracker。

### 运行状态

使用 `doc_type: operations`，区分目标配置和实际观测。易变事实优先包含：

```markdown
## Target state
## Observed state
## Environment divergence
## Verification procedure
## Recovery or rollback
```

frontmatter 使用 `observed_at`、`environment` 和适当的 `verified_commit`。已有快照尚待复核时，注明原观测时间和待核实的内容。

### 生成文档

文件开头明确：

```markdown
<!-- Generated. Do not edit manually.
Source: path-or-command
Regenerate: exact command
-->
```

CI 应验证生成物未过期；若暂时不能验证，在 `QUALITY_SCORE.md` 登记风险。

## 迁移规则

在已授权的文档维护范围内，默认可修复失效的链接和锚点、更新索引与元数据、同步受影响文档并原位降级被取代的快照。已有迁移授权覆盖的移动与整合可直接执行。超出既有授权的批量移动或重命名、删除去留不明的历史内容、改变未经授权的产品范围，以及修改代码注释或 CI，均需先确认授权。

1. 先建立旧路径到新路径的映射表，并区分当前权威、提案、执行历史和外部参考。
2. 先创建当前状态、索引和交叉链接，再移动正文。
3. 为多处出现的事实找到主来源。其他位置用链接指向它，只留下必要的红线提醒、本领域影响或带日期和适用范围的历史记录。
4. 把长计划中的持久决策、当前行为和未完成事项分别提升到对应主来源、执行计划或技术债记录。仅在责任归属改变下一步时注明实际负责的人或团队。
5. 对重要否决方案保留 `rejected` 记录；没有未来防错价值的过程噪声不必迁移。
6. 处理退役或被取代内容时，按下文区分项目自有历史和应排除的外部或临时内容。
7. 更新 issue 模板和文档中的旧链接。仅在获得授权后，才更新代码注释和 CI 中的旧引用。
8. 完成后运行严格检查，并从入口进行[冷启动验收](resumability.md#冷启动验收)。

### 归档与排除

按内容区分归档材料，不按目录名判断是否排除。

- **项目自有的退役或历史文档**：先把仍有效的规则提升到当前权威文档，将剩余工作转入活跃计划或技术债务 tracker。文档可原位保留并标记 `deprecated` 或 `superseded`，也可移入项目选定的归档目录，如 `docs/archive/`、`docs/complete/` 或 `docs/references/history/`。不要在现行目录和归档目录各留一份相同正文。保留历史日期，不将此类归档列入 `exclude`。维护归档索引（`index.md` 或 `README.md`），为每项注明原始日期和适用范围，有替代时用实际的 Markdown 链接指向当前替代入口，无替代时写明退役原因。不要只在 YAML frontmatter 中留下替代指针。
- **外部或上游的冻结源码树、临时运行产物**：在 `doc-harness.json` 的 `exclude` 中列出具体子路径，如 `archive/upstream-repo` 或 `backend/.runtime`。检查器跳过这些内容的出链和 TODO/TBD 扫描，其他文档仍可链接到其中的只读资料。若 `archive/` 中还存有项目自有的历史文档或 `README.md`，不要排除整个目录。

## 机械检查与内容审阅

下表列出 `check` 检查的项目，以及内容审阅时需要回答的问题。

| 机械检查实际覆盖 | 仍需内容审阅或项目工具验证 |
| --- | --- |
| 已选工件的路径、入口长度、必要章节或字段存在 | 目录是否适用、入口是否足以恢复工作、内容是否有意义 |
| `PROJECT_STATE.md` ≤ 100 行且正文可读字符 ≤ 1800，活跃计划 `Resume snapshot` 正文可读字符 ≤ 1500，超限告警 | 快照是否原位替换，只留下当前摘要，历史是否已下沉到适当位置 |
| 支持的 Markdown 内联本地文件链接的目标是否存在，`.md` 的片段是否匹配 GitHub 风格标题 ID 或显式 HTML 锚点 | 引用式链接、外链、自定义锚点方言、链接所指内容是否权威 |
| 活跃与受阻计划能否从 `Active work` 直接或经 `active/index.md` 的实际链接到达 | 是否突出项目优先级，任务入口是否足以恢复工作 |
| 常规索引是否提及或链接同目录 Markdown 文件 | 其他索引位置的有效导航，选填的索引状态是否和正文一致 |
| 简单平面 frontmatter 的字段、状态、路径、ISO 日期格式和非未来日期 | 完整 YAML 语法、真实责任归属、复审是否发生、观测是否可信 |
| 快照与关闭记录的必要字段/章节、空值及部分占位值 | 下一动作是否可执行，关闭证据是否充分，持久结论是否完成提升 |
| 活跃或待处理工作的停滞年龄用 `--stale-days` 检查，稳定文档、空闲项目和历史日期不因久远告警 | `review_trigger` 是否被变更触发、复审是否核对了当前事实 |
| `observation_max_age_days` 校验正整数。非历史文档的 `observed_at` 按该值独立检查年龄，默认 `--stale-days` | 运行事实是否仍成立、小时级有效期、目标/实现/部署是否一致 |
| 显式等待和空闲条件字段是否存在并符合契约 | 解除等待或重启工作的条件是否具体、可判断 |

内置 frontmatter 解析器读取每行 `key: value` 形式的简单未加引号标量。使用更丰富 YAML 或不同 Markdown 语法时，采用相应解析器。`--strict` 将警告计为失败。`Unknown` 标记的事实留待取得证据后更新。

内联链接检查跳过反引号或波浪号围栏代码块（包括列表或引用中的围栏），也跳过行内代码里的链接示例。显示文字含行内代码的真实链接仍会检查。相对路径以链接所在文件的目录为基准，单个 `/` 开头的本地路径从仓库根目录解析，不从机器的文件系统根目录解析。为兼容不同渲染器，仓库文档优先使用相对链接。路径、查询参数和片段先分开，再对路径和片段各做一次百分号解码，因此 `a%23b.md` 指向名为 `a#b.md` 的文件。

检查器对 `.md` 目标的非空片段（含同页 `#片段`）识别 ATX 和 Setext 标题，按可见文字生成 GitHub 风格的标题 ID，保留中文等 Unicode 文字并处理重复 ID。也接受显式 `<a id="…">` 和 `<a name="…">`，不将围栏代码中的示例当作锚点。目标缺失报错，目标存在但锚点缺失告警。非 Markdown 目标的片段（如 `foo.py#L10-L20`）不按标题校验，自定义锚点方言（如 `{#custom}`）不在内置支持范围内，应交由项目工具核对。

扫描会跳过内置忽略目录（包括 `__pycache__`）及配置的 `exclude`，不会全局忽略 `build` 或 `dist`。

退役文档移出受管工件目录后，只要未被排除，仍纳入全仓库的本地链接和 Markdown 锚点检查，但不再校验其 frontmatter（含 `superseded_by` 和 `deprecation_reason`）或归档索引的完整性，因此应在归档索引中用实际的 Markdown 链接指向替代入口，让替代链接仍可被机械检查。

不要在 `AGENTS.md` 或仓库脚本中写死 `/Users/<user>/.codex/skills/...`、`~/.gemini/...` 等个人目录路径。轻量、本地项目由当前工具定位自己安装的 skill，也可使用 `DOC_HARNESS_SKILL_DIR`，以 `${DOC_HARNESS_SKILL_DIR:?Set DOC_HARNESS_SKILL_DIR}` 在变量未设置或为空时明确失败。团队、CI 或自定义格式项目在 `scripts/` 中随仓库提交固定版本的检查脚本或项目原生检查器，`AGENTS.md` 只记录从仓库根目录执行的相对命令，例如 `python3 scripts/doc_harness.py check --root . --strict`。

审阅发现冲突时，列出目标、实现和部署的依据。文档过时则更新说明，实现有误或迁移未完成则按任务授权处理。原因待定时记录差异和确认人。

## 质量评分

按领域而不是按文件数量评分：

| 维度 | 检查问题 |
| --- | --- |
| 可发现性 | 能否从 `AGENTS.md` 沿现有链接顺畅找到主要来源和任务入口？ |
| 可恢复性 | 接手者能否沿现有链接顺畅找到使命、当前阶段、下一步、阻塞、环境差异、最近验证和既有决策重审条件？ |
| 正确性 | 文档是否与代码、测试和实际运行行为一致？ |
| 当前依据 | 提案、当前事实、执行历史和被取代材料是否明确分离？ |
| 决策连续性 | 是否保留既有结论、适用前提和重审条件，避免重复争论并允许新证据触发重审？ |
| 完整性 | 目标、边界、失败模式和验证是否齐备？ |
| 新鲜度 | 是否按信息变化速度记录需要的复审日期、环境和验证证据？ |
| 可执行性 | 命令是否可复制运行，验收标准是否可测试？ |
| 重复维护 | 同一个易变细节是否需要手工同步多篇当前文档？ |

`QUALITY_SCORE.md` 只登记实际发现的缺口，状态使用 `partial / missing / stale`。记录缺口依据和下一动作，不预填示例或无缺口的行。

```markdown
| Area | Status | Observed gap | Evidence | Next action |
| --- | --- | --- | --- | --- |
```
