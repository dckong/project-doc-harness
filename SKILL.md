---
name: project-doc-harness
description: Organize, update, and audit repository-local project documentation so agents can find authoritative information and resume work across sessions. Use for requests such as “整理一下项目文档” or “更新项目文档”, including documentation setup, structure and navigation, state handoff, outdated content cleanup, and consistency or link checks.
metadata:
  version: "1.5.0"
---

# Project Doc Harness

让接手者从仓库找到当前状态、下一动作和权威依据，不依赖聊天记录或个人记忆。保持根 `AGENTS.md` 简短，按任务逐层展开到状态、索引和专题文档。

## 选择工作模式

| 模式 | 何时使用 |
| --- | --- |
| Scaffold | 新项目缺少入口或必要工件，需要最小文档骨架。 |
| Migrate | 文档散乱或重复，需要盘点、映射并整理。 |
| Audit | 核查结构、链接、元数据、生命周期、新鲜度和可恢复性。默认只读。 |
| Garden | 日常收尾做[增量核查](#日常任务收尾增量核查)。定期整理时走完整工作流，提炼计划结论、归档历史和登记技术债。 |

## 工作流

1. **读取约束并盘点。** 先读根目录及相关子目录的 `AGENTS.md`、贡献指南、构建配置和现有索引，确认未提交修改。用 `rg --files` 盘点文档、配置、生成输入、任务计划与运行记录，记录各项的读者、权威来源、当前证据和取代关系。产品意图无依据时标记为待确认。发现已有项目 skills 时，按[项目 skills 的文档管理](references/project-skills.md)核对流程归属、入口和产物。
2. **选用最小结构。** 优先沿用已有路径，按[工件选择与路径映射](references/doc-contracts.md#工件选择与路径映射)声明工件，按[记录分层](references/doc-contracts.md#记录分层)决定是否留证或建立计划。整理旧仓库时先列出新旧路径映射，再执行已授权的迁移。
3. **写入口和权威地图。** 在根 `AGENTS.md` 保留使命、关键命令、少量红线和任务路由，其他细则通过链接加载。按[资料放在哪里](references/doc-contracts.md#资料放在哪里)维护单一权威来源。产品目标查已批准的规格或决定，实现查代码和测试，部署查目标环境记录。外部来源注明位置、适用版本或日期及访问条件。
4. **维护可恢复状态。** 跨会话、有活跃计划、多环境或持续运维时读[恢复契约](references/resumability.md)，建立 `PROJECT_STATE.md` 和适用的计划 `Resume snapshot`。原位替换快照并下沉旧证据。任务内变化更新计划，影响项目级判断或入口时才更新项目状态。关闭计划前执行[计划关闭事务](references/resumability.md#计划关闭事务)，把持久结论和未完事项移到后续查找的位置。
5. **管理生命周期。** 按[元数据约定](references/doc-contracts.md#元数据约定)填写类型、状态、日期及适用的责任字段，按[新鲜度契约](references/doc-contracts.md#新鲜度契约)核验。正文明示目标、实现与部署之间的差异。当前说明失效就在原位置修正，退役材料按[归档与排除](references/doc-contracts.md#归档与排除)处理。
6. **验证并交付。** 运行下文的严格检查或项目原生检查，并核对仓库自己的文档 lint、链接和生成校验。用变更前的表述、名称和路径查找相关引用，区分当前说明和历史证据。适用时从根入口做[冷启动验收](references/resumability.md#冷启动验收)。交付时报告检查结果、内容审阅结论和仍影响下一步的待验事项。

### 日常任务收尾增量核查

1. 只核对本次变更影响的文档和引用，按需同步。
2. 仅当项目级判断或入口改变时更新 `PROJECT_STATE.md`。
3. 运行仓库范围的 `check --strict` 或项目原生等价检查并报告结果。无需更新时写明“已检查受影响文档，无需更新”。

增量核查不需要完整冷启动验收。检查发现的问题在本次授权范围内处理，其余在交付时说明。

## 检查入口

本地工作可由当前工具定位已安装的 skill，或设置 `DOC_HARNESS_SKILL_DIR`。在仓库根目录运行：

```bash
python3 "${DOC_HARNESS_SKILL_DIR:?Set DOC_HARNESS_SKILL_DIR to the installed skill directory}/scripts/doc_harness.py" check --root . --strict
```

团队和 CI 使用仓库内固定版本的脚本或项目原生检查器，并在 `AGENTS.md` 记录从仓库根目录运行的相对命令。不要写死个人安装路径。例子见 [README](README.md#直接使用脚本)。

运行 `init` 时只会创建缺失的 Markdown。已有 `AGENTS.md` 缺少项目状态链接时，按 `ACTION_REQUIRED` 提示在文档维护步骤中补齐。内置检查器的[识别范围](references/doc-contracts.md#机械检查与内容审阅)与[语言约定](references/doc-contracts.md#语言约定)都见文档契约。用项目自己的格式时，采用能读取该格式的原生检查器。

## 维护边界

- 保留用户改动和仍有价值的内容，先盘点再修改。在已授权的维护中可修复链接、索引和受影响文档。超出授权的批量移动或重命名、不确定历史内容的删除、产品范围调整、代码注释或 CI 变更先确认。
- 证据冲突时先核实权威来源。原因未明时记录差异和待确认事项，不把实现缺陷当成产品目标。
- 经常失真的可判定规则交给检查器。生成物从输入更新并重新生成。
- 敏感信息、密钥、聊天记录和受限资料留在获准的存储位置。仓库只引用按权限可访问的必要来源。
