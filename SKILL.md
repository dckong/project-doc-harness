---
name: project-doc-harness
description: Organize, update, and audit repository-local documentation so agents can find authoritative sources and resume work. Use for “organize project docs”, “audit repository docs”, “update project state”, “整理一下项目文档”, or “更新项目文档”. Covers navigation, handoffs, cleanup, generated-doc freshness, and consistency. Not for standalone code comments, marketing copy, or writing standalone API usage prose.
metadata:
  version: "1.6.0"
---

# Project Doc Harness

让接手者从仓库找到当前状态、下一动作和权威依据，不依赖聊天记录或个人记忆。保持根 `AGENTS.md` 简短，按任务逐层展开到状态、索引和专题文档。

## 选择工作模式

| 模式 | 何时使用 |
| --- | --- |
| [Scaffold](#scaffold) | 项目缺少入口或必要工件，需要最小文档骨架。 |
| [Migrate](#migrate) | 文档散乱、重复或分布在旧路径，需要盘点并整理。 |
| [Audit](#audit) | 只读核查结构、链接、元数据、生命周期、新鲜度和可恢复性。 |
| [Garden](#garden) | 日常维护受影响文档，或定期提炼计划结论和清理历史。 |

## 工作流

先读根目录和相关子目录的 `AGENTS.md`、贡献指南、构建配置及现有索引，确认未提交改动。用 `rg --files` 盘点适用的文档、配置、生成输入、任务计划和运行记录。产品目标查已批准的规格或决定，实现查代码和测试，部署查目标环境记录。没有依据的意图标记为待确认。

### Scaffold

1. 按[最小结构](references/doc-contracts.md#最小结构)选用必要工件，优先沿用现有位置。需要固定选用范围时，将工件写入 `doc-harness.json`。
2. 只创建缺失文档。在根 `AGENTS.md` 填写真实的使命、边界、命令和任务路由。建立索引并用实际链接指向权威文档。
3. 跨会话、有活跃计划、多环境或持续运维时建立项目状态，必要时在计划顶部写恢复快照。已有 `AGENTS.md` 缺少状态链接时，按 `ACTION_REQUIRED` 手动补上。
4. 补齐当前文档的占位，运行严格检查，沿入口验证新接手者能找到所需文档或恢复工作。

### Migrate

1. 记录各文档的读者、证据、权威来源和取代关系。区分当前文档、提案、历史和外部资料，先列出旧路径到新路径的映射。
2. 在授权范围内建立新入口和交叉链接，再移动或整合正文。为重复事实保留一个主来源。历史保留日期和原适用范围，失效文档标记替代关系。
3. 核对现有 frontmatter 和表格，移除已确认虚构的负责人及冗余的 `owner` 列。只有真实责任归属会改变下一步时才记录负责人。
4. 用旧路径、名称和措辞查找遗漏的引用。运行严格检查及相关项目原生校验，并从根入口做[冷启动验收](references/resumability.md#冷启动验收)。

### Audit

1. 只读盘点已采纳的工件、路径映射和排除项。运行 `check --strict` 或项目原生等价检查。不运行 `init`，不改文件。
2. 按[机械检查与内容审阅](references/doc-contracts.md#机械检查与内容审阅)复核入口、权威来源、生命周期和新鲜度。适用时从根入口演练冷启动，确认状态和计划能指向可执行的下一步。
3. 按影响说明机械问题和内容缺口，附文件位置、证据和建议。不在审计中修复。

### Garden

#### 日常任务收尾增量核查

1. 只核对本次变更影响的文档和引用。按需同步主来源、恢复快照与生成输入，通过项目命令重新生成产物。
2. 任务内变化更新计划。仅当项目级判断或入口改变时更新 `PROJECT_STATE.md`。
3. 运行仓库范围的 `check --strict` 或项目原生等价检查。无需更新时写明“已检查受影响文档，无需更新”。

增量核查不需要完整冷启动验收。检查发现的问题在本次授权范围内处理，其余在交付时说明。

#### 定期深度清理

1. 复核当前文档、元数据和证据的新鲜度。在原位修正已失效的现行说明。检查现有 frontmatter 和表格，移除已确认虚构的负责人和冗余的 `owner` 列。
2. 按[计划关闭事务](references/resumability.md#计划关闭事务)把持久结论写回主来源，把未完工作转入新计划或技术债台账。原位替换快照，下沉旧证据，区分应保留的项目历史与应排除的外部副本。
3. 核对入口是否仍能到达当前文档和计划，运行严格检查，适用时做冷启动验收。交付时报告检查结果及尚待核实的事项。

## 参考文档入口

| 要判断什么 | 直接阅读 |
| --- | --- |
| 需要哪些工件，如何接入已有路径 | [最小结构](references/doc-contracts.md#最小结构)、[工件选择与路径映射](references/doc-contracts.md#工件选择与路径映射)、[文件契约](references/doc-contracts.md#文件契约) |
| 什么是权威来源，是否需要留证或建计划 | [资料放在哪里](references/doc-contracts.md#资料放在哪里)、[记录分层](references/doc-contracts.md#记录分层) |
| 如何管理责任、日期和历史 | [元数据约定](references/doc-contracts.md#元数据约定)、[新鲜度契约](references/doc-contracts.md#新鲜度契约)、[迁移规则](references/doc-contracts.md#迁移规则)、[归档与排除](references/doc-contracts.md#归档与排除) |
| 怎么区分机械问题与内容缺口 | [机械检查与内容审阅](references/doc-contracts.md#机械检查与内容审阅) |
| 如何恢复工作、关闭计划和验收 | [项目状态胶囊](references/resumability.md#项目状态胶囊)、[执行计划恢复快照](references/resumability.md#执行计划恢复快照)、[计划关闭事务](references/resumability.md#计划关闭事务)、[冷启动验收](references/resumability.md#冷启动验收) |
| 仓库已有项目 skills，文档如何归属和导航 | [盘点与可发现性](references/project-skills.md#盘点与可发现性)、[权威来源与信息归属](references/project-skills.md#权威来源与信息归属) |
| 内置检查为何失败，脚本如何解析 | [检查器实现与排错](references/checker.md#排查检查失败)，仅在排查检查失败或维护脚本时阅读 |

长参考文档按需按章节读取（可先用 `rg -n '^## '` 定位标题行号再分段阅读），避免一次性读取被截断。

## 检查入口

先在本次加载的 `SKILL.md` 所在目录下定位 `scripts/doc_harness.py`，并以目标仓库为检查根目录。若 skill 安装在目标仓库的 `.agents/skills/` 下，从目标仓库根目录直接运行：

```bash
python3 .agents/skills/project-doc-harness/scripts/doc_harness.py check --root . --strict
```

无法从已加载的 skill 定位脚本时，可显式将 `DOC_HARNESS_SKILL_DIR` 配置为安装目录，从目标仓库根目录运行：

```bash
python3 "${DOC_HARNESS_SKILL_DIR:?Set DOC_HARNESS_SKILL_DIR to the installed skill directory}/scripts/doc_harness.py" check --root . --strict
```

团队和 CI 可将固定版本脚本随目标仓库提交（例如 `scripts/doc_harness.py`），或使用能读取项目格式的原生检查器。在 `AGENTS.md` 记录从仓库根目录运行的相对命令，不写死个人安装路径。运行示例见 [README](README.md#直接使用脚本)。

## 维护边界

- 保留用户改动和仍有价值的内容，先盘点再修改。在已授权的维护中可修复链接、索引和受影响文档。超出授权的批量移动或重命名、不确定历史内容的删除、产品范围调整、代码注释或 CI 变更先确认。
- 证据冲突时先核实权威来源。原因未明时记录差异和待确认事项，不把实现缺陷当成产品目标。
- 经常失真的可判定规则交给检查器。生成物从输入更新并重新生成。
- 敏感信息、密钥、聊天记录和受限资料留在获准的存储位置。仓库只引用按权限可访问的必要来源。
