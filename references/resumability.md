# 无记忆智能体恢复契约

## 目录

- [适用条件](#适用条件)
- [信息半衰期](#信息半衰期)
- [替换更新并下沉历史](#替换更新并下沉历史)
- [项目状态胶囊](#项目状态胶囊)
- [执行计划恢复快照](#执行计划恢复快照)
- [计划关闭事务](#计划关闭事务)
- [冷启动验收](#冷启动验收)

## 适用条件

满足任意条件时，项目需要显式恢复协议：

- 工作跨越多个会话、窗口或智能体；
- `docs/exec-plans/active/` 中存在活跃计划；
- 本地、测试、预发布和生产状态可能不同；
- 项目已经进入持续部署、运营或外部集成阶段；
- 多条工作流并行，下一动作不能从 Git 历史直接推出。

本文件使用默认路径。项目通过 `doc-harness.json` 映射路径时，在实际位置维护恢复入口。有活跃计划的项目须提供项目状态入口。

恢复入口告诉接手者当前进展、待办事项，以及到哪里查产品和架构依据。

## 信息半衰期

按变化速度选择记录和验证方式：

| 类型 | 典型内容 | 维护规则 |
| --- | --- | --- |
| 稳定事实 | 使命、架构职责、已实施决策、技术债务台账 | `active` 的架构、产品规格、安全、可靠性、运行和技术债务文档、`implemented` 的决策，以及 `work_status: idle` 的项目状态不因日期久远告警。仍校验 ISO 日期格式和日期不得在未来。`review_trigger` 由变更或内容审阅判断，脚本不自动判定 |
| 活跃或待处理工作 | 当前阶段、计划、下一动作、阻塞、待实施决策 | `active` 或 `blocked` 的计划、处于 `status: active` 且 `work_status` 为 `active`、`waiting` 或省略该字段的项目状态、`proposed` 或 `accepted` 的决策，以及所有 `draft` 文档用 `--stale-days` 检查。任务有实质变化时更新计划，影响项目判断时才同步项目摘要 |
| 易变运行事实 | 部署版本、服务地址、外部依赖、运行配置 | 记录 `observed_at`、环境、验证方法和证据。非历史文档出现 `observed_at` 或 `observation_max_age_days` 时，独立检查观测年龄是否超过 `observation_max_age_days`，未设置上限时用 `--stale-days`。稳定文档和空闲项目也检查 |

`updated_at` 记录最近一次实质工作状态变化，更新阻塞或下一动作也算。`last_reviewed` 记录最近一次确认内容仍符合实际的日期，即使正文未改也可在核验后更新。计划和项目状态的停滞检查优先用 `updated_at`，仅在省略该字段时回退到 `last_reviewed`。有 `updated_at` 时仍校验 `last_reviewed` 的格式并检查是否在未来。两者不必同步，均不能刷新 `observed_at`。

历史记录保留原日期，不因日期久远告警。详见[新鲜度契约](doc-contracts.md#新鲜度契约)。

环境有差异时，在项目状态中链接相应运行记录。各类事实的依据见[信息状态](doc-contracts.md#信息状态)。

## 替换更新并下沉历史

`PROJECT_STATE.md` 和活跃计划的 `Resume snapshot` 都是原位替换的当前快照，禁止按轮次或按日期倒序追加日志。

- 反例是在 `Last verified` 下叠放“9 月 3 日修复后 20 项通过”“9 月 2 日 18 项通过”。
- 正例是把“9 月 2 日 18 项通过”移入计划的 `## Validation`，再将快照里的 `Last verified` 替换为 9 月 3 日的结果及证据链接。

## 项目状态胶囊

跨会话或复杂项目使用 `docs/PROJECT_STATE.md`：

```markdown
---
doc_type: project-state
status: active
work_status: active
last_reviewed: YYYY-MM-DD
verified_commit: git-commit-or-working-tree-marker
---

# Project State

## Current phase

一句话说明当前阶段。

## Now

只写当前成立的状态摘要并链接权威文档。

## Next action

有计划时链接当前优先计划的 Resume snapshot；无计划时直接写可执行、可验证的下一动作。

## Blocked or awaiting

只列跨任务或影响项目推进的阻塞和依赖对象。责任归属会改变下一步时，注明实际负责的人或团队。任务内部阻塞保留在计划中。已确认没有时写 `None`。

## Active work

按优先级直接链接活跃计划，或链接活跃计划索引；已确认没有时写 `None`。

## Environment divergence

只摘要影响项目判断的环境差异并链接运行状态；已比较且没有差异写 `None`，未核实写 `Unknown`，不适用写 `Not applicable`。

## Last verified

有计划或运行文档时链接相关验证记录，只摘要影响项目判断的结论；无计划时直接记录日期、commit 或工作树标识、环境、命令、结果和局限。未验证时写 `Unknown` 并说明原因。

## Decisions and review conditions

链接仍适用的 accepted/implemented/rejected 决策，简述适用前提及哪些新证据、约束或目标变化会触发重审；已确认没有则写 `None`，尚未梳理则写 `Unknown`。
```

项目状态须同时满足 ≤ 100 行且正文可读字符 ≤ 1800。可读字符不含 frontmatter、Markdown 标题、链接 URL 与空白，链接显示文字计入。项目状态负责项目阶段、工作优先级、跨任务阻塞和任务入口；计划快照负责本任务的下一动作、阻塞与最近验证。没有计划的简单项目可以直接在项目状态中维护这些任务字段。

`## Active work` 要能到达映射后 `active/` 直属的每个活跃或受阻计划。计划少时直接写 Markdown 链接，如 `[当前计划](exec-plans/active/task.md#resume-snapshot)`，计划链接也可不带锚点。计划多时用不带片段的 `[活跃计划](exec-plans/active/index.md)` 指向映射后的索引，并在索引中用实际链接（如 `[当前计划](task.md)`）列出各计划。这样项目状态可以只摘要优先级、保持在 100 行和 1800 可读字符以内，完整清单由索引维护。每段相对路径以所在文档的目录为基准，纯文本文件名或只在显示文字里出现的文件名不算链接。缺少可达入口时，检查器会告警并指出断点在 `Active work` 还是索引内。

替换前确认被取代的验证计数、发布日志和排障步骤已存入所属计划、运维文档或验证记录，缺失时先补录。再原位替换旧段落，仅保留影响当前项目判断的摘要和来源链接。多个环境的 `Environment divergence` 宜用简表列出环境、当前差异和来源。

记录决策的适用前提和重审条件。出现新证据或前提改变时复审，并记录结论变化的理由。检查器兼容旧标题 `Do not reopen`。

工作状态与文档生命周期分开：项目状态文档始终是 `status: active` 的当前入口，`work_status` 描述是否有工作可推进。旧文档省略 `work_status` 时按 `active` 处理；新建时明确填写。

| `work_status` | `Next action` | 其他要求 |
| --- | --- | --- |
| `active` | 优先计划快照的链接，或无计划时的具体动作 | 不接受裸 `None`、`Unknown` 或“继续开发” |
| `waiting` | 解除等待后要执行的动作或计划入口 | `Blocked or awaiting` 说明等待对象，另加 `Resume when` 章节说明解除条件 |
| `idle` | `None` | `Active work` 为 `None`，不存在 active/blocked 计划；另加 `Resume when` 章节说明启动条件，例如“收到有明确范围的新任务” |

例如，等待样本时，`Resume when` 写“收到已授权的会议录音”，`Next action` 写“用该录音对照人工稿核验转写”。若项目处于 `idle`，`Next action` 填 `None`，`Resume when` 写明重新启动工作的条件。

事实字段中，`None` 表示已确认没有，`Unknown` 表示待核验并需说明核验位置，`Not applicable` 表示不适用。`owner` 可省略，仅在跨团队或对外责任边界会改变下一步时填写实际负责的人或团队。需要填写恢复条件、后续动作时，写明触发事件和要执行的工作。

以下变化触发项目状态更新：

- 项目阶段、工作状态、优先级或跨任务阻塞改变；
- 活跃计划创建、关闭或转移，入口需要调整；
- 环境差异或验证结论改变项目层面的判断；
- 新决策或证据改变了既有结论、适用前提或重审条件。

任务内部的下一动作、阻塞细节和验证变化仅更新对应计划；项目摘要已包含的结论若受影响，则在同一次变更中更新摘要。各处验证日期按各自实际验证时间记录。

## 执行计划恢复快照

每个活跃计划在背景和长日志之前放置：

```markdown
## Resume snapshot

- Current state: 当前已经完成和成立的最小摘要。
- Next action: 下一个可执行、可验收动作；受阻时写解除阻塞后的动作。
- Blocked by: 阻塞和解除条件；没有则写 `None`。
- Awaiting: 等待的人或外部输入；已确认没有则写 `None`。
- Resume when: blocked 计划必填解除条件；active 计划可省略。
- Last verified:
  - commit: commit 或工作树标识
  - environment: local/test/staging/production
  - commands: 实际运行的命令
  - date: YYYY-MM-DD
```

快照正文可读字符 ≤ 1500，计数口径同项目状态。原位替换前，将上一轮进展、发现和验证按日期分别移入计划内的 `## Progress`、`## Discoveries`、`## Validation`，决策继续记入 `## Decision log`。快照只留模板中的当前状态字段和最近一次验证，不加 `Prior verified state`、`Initial verification`、`Follow-up verification`、`Previous verification` 等多轮字段，也不叠加带日期的修复条目。

只有任务变化影响项目整体判断时才更新项目摘要。`blocked` 计划必须明确阻塞或等待对象、解除条件和恢复后的动作。验证字段尚未核实时允许 `Unknown`，并在 `## Validation` 说明未覆盖范围；命令与结果按实际执行情况记录。

## 计划关闭事务

计划只有在持久信息拥有新位置后才算完成。`Completion notes` 至少包含：

```markdown
## Completion notes

### Outcome
最终达成或取消了什么。

### Durable decisions promoted
链接已提升的设计决策；没有则说明为什么没有持久决策。

### Product or architecture updates
链接同步后的产品、架构或运行文档；不适用则写 `None`。

### Remaining work transferred
链接新计划或技术债；没有则写 `None`。

### Rejected alternatives recorded
链接仍能防止未来误判的否决理由；没有则写 `None`。

### Final validation
记录 commit、环境、命令、结果和未覆盖范围。
```

关闭顺序：

1. 从 Decision log 和 Discoveries 识别持久知识；
2. 按各自职责更新产品目标、架构与运行事实；已批准未落地的决策记为 accepted，已有落地证据的记为 implemented；不得把实现缺陷提升成产品目标；
3. 将未完成工作转入新计划或技术债；
4. 保存仍有未来防错价值的 rejected alternative；
5. 记录最终验证；
6. 更新 `PROJECT_STATE.md` 和活跃计划索引；
7. 修改计划状态并移动到 `completed/`。

关闭后的计划保存在 `completed/`。将仍适用的设计决策和产品行为放到当前权威文档，保留指向计划的证据链接。

## 冷启动验收

从根 `AGENTS.md` 开始，沿仓库内记录的入口查阅本地材料或可访问的外部权威来源，不依赖未记录的聊天和个人记忆。外部来源需要注明访问条件；无法访问时保留必要摘要和证据局限。验收以接手者能沿现有链接顺畅找到使命、当前阶段、下一步、阻塞、环境差异、最近验证和既有决策重审条件为准。多计划项目可沿 `active/index.md` 进入相应计划。请验证接手者能否回答：

1. 项目使命和非目标是什么？
2. 当前阶段和已经成立的状态是什么？
3. 当前优先工作是什么；若在等待或空闲，什么条件会恢复工作？
4. 阻塞是什么，由谁或什么条件解除？
5. 当前产品、架构和运行事实的权威来源在哪里？
6. 目标、本地、测试和生产之间有哪些差异？
7. 相关任务或环境的验证记录在哪里，对应哪个 commit、环境、命令和日期；哪些尚未核验？
8. 哪些既有决策仍然适用，它们基于什么前提，哪些新证据或条件变化会触发重审？

任何答案需要从聊天、提交信息或长篇 completed plan 中推断，都说明恢复协议仍有缺口。
