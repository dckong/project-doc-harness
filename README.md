# Project Doc Harness

本项目参考 OpenAI 的 [Harness Engineering](https://openai.com/zh-Hans-CN/index/harness-engineering/) 和 DeepSeek 的 [deepseek-harness](https://github.com/deepseek-ai/deepseek-harness)，实现了一套用于整理和维护仓库文档的 Agent Skill，附带单文件、零依赖的 Python 初始化与检查脚本（`scripts/doc_harness.py`）。

## 功能

- 建立简短的 `AGENTS.md` 入口和任务路由，按需链接架构、产品规格和设计决策。
- 使用 `docs/PROJECT_STATE.md` 和执行计划顶部的 `Resume snapshot` 记录当前阶段、下一动作、阻塞与最近验证，用于跨会话恢复上下文。
- 区分提案、现行规则、运行观测与历史记录，易变事实在单一来源维护。
- 通过 `doc_harness.py` 检查工件结构、本地链接与锚点、元数据、新鲜度、快照篇幅及计划关闭记录。

## 安装

依赖 Git 与 Python 3.9+（脚本仅使用标准库，无需安装第三方包）。

将本仓库克隆到对应工具的 skill 目录（`SKILL.md` 直接位于 `project-doc-harness/` 下）：

| 工具 | 用户级目录 | 仓库级目录 |
| --- | --- | --- |
| Codex | `~/.agents/skills/project-doc-harness`（或 `~/.codex/skills/project-doc-harness`） | `.agents/skills/project-doc-harness` |
| Antigravity | `~/.gemini/config/skills/project-doc-harness` | `.agents/skills/project-doc-harness` |
| Gemini CLI | `~/.gemini/skills/project-doc-harness` | `.agents/skills/project-doc-harness` |

仓库级安装示例（Codex、Antigravity、Gemini CLI 通用）：

```bash
mkdir -p .agents/skills
git clone https://github.com/dckong/project-doc-harness.git \
  .agents/skills/project-doc-harness
```

用户级安装将目标路径替换为上表对应目录。安装后未生效时，Codex 需重启，Gemini CLI 可运行 `/skills list` 确认。发现规则见 [Codex](https://learn.chatgpt.com/docs/build-skills)、[Antigravity](https://antigravity.google/docs/skills/) 和 [Gemini CLI](https://geminicli.com/docs/cli/skills/) 文档。

仅使用命令行检查器时，克隆到任意目录运行脚本即可。

## 使用

在目标项目中直接向 agent 提出文档整理或更新请求：

```text
整理一下项目文档
```

```text
更新项目文档，并检查入口和链接
```

也支持在对应工具中显式指定 skill：

- **Codex**：`使用 $project-doc-harness 整理这个仓库的文档`
- **Antigravity**：`/project-doc-harness 整理这个仓库的文档`

工作模式由 agent 根据仓库现状选择（流程见 [SKILL.md](SKILL.md)）：

- **Scaffold**：为新项目创建最小文档骨架。
- **Migrate**：盘点并整理已有散乱或重复的文档。
- **Audit**：只读检查结构、链接、元数据、生命周期与可恢复性。
- **Garden**：日常改动后做受影响范围的增量核查；定期整理时提炼计划结论、归档历史并登记技术债。

已有 `CLAUDE.md` 或 `GEMINI.md` 的仓库可保留工具专用说明，并在文件开头指示先读根 `AGENTS.md`。如果内容完全共享且工具和环境支持，可改用指向根 `AGENTS.md` 的相对符号链接。

<details>
<summary>命令行脚本与自定义路径</summary>

### 直接使用脚本

以下命令在 skill 仓库根目录执行，将 `/path/to/your-project` 替换为目标仓库路径。团队或 CI 接入时，可将 `scripts/doc_harness.py` 复制到目标仓库的 `scripts/` 目录固定版本使用。

```bash
# 最小初始化：空项目默认只创建 AGENTS.md
python3 scripts/doc_harness.py init --root /path/to/your-project

# 按需启用架构、设计文档和项目状态
python3 scripts/doc_harness.py init --root /path/to/your-project \
  --with architecture --with design-docs --with-project-state

# 审计；--strict 将警告计为失败
python3 scripts/doc_harness.py check --root /path/to/your-project
python3 scripts/doc_harness.py check --root /path/to/your-project \
  --strict --stale-days 90
```

- `init` 仅创建缺失的 Markdown，保留已有文件。显式指定的 `--with` 角色会写入目标仓库的 `doc-harness.json`。已有 `AGENTS.md` 缺少项目状态链接时，可复制 `ACTION_REQUIRED` 输出的链接手动补上。
- 根 `AGENTS.md` 或当前受管文档有未填的 `TODO` / `TBD` 时，`check` 会告警，`check --strict` 会失败。默认初始化的根入口需填写使命、边界与 Build、Test、Lint 命令。
- `check` 退出码：`0` 通过，`1` 存在错误或严格模式警告，`2` 根目录或配置无效。
- 从 1.5.0 升级到 1.6.0 时，以下收紧可能使既有仓库的 `--strict` 报错：根 `AGENTS.md` 含未填 `TODO` / `TBD` 或硬编码个人 skill 路径、索引仅用纯文本提及而无真实 Markdown 链接、受控 frontmatter 字段存在未闭合或不支持的引号语法。

### 映射已有文档路径

在目标仓库根目录创建 `doc-harness.json`，将工件映射到已有路径：

```json
{
  "artifacts": {
    "architecture": "handbook/system.md",
    "design-docs": "handbook/decisions",
    "project-state": "docs/PROJECT_STATE.md",
    "plans": "docs/exec-plans"
  }
}
```

`init` 与 `check` 共用该配置，声明但缺失的工件会报错；无配置时仅识别已存在的默认路径。

详细契约：

- 工件角色、元数据、新鲜度与[检查器边界](references/doc-contracts.md#机械检查与内容审阅)：[doc-contracts.md](references/doc-contracts.md)
- 项目状态胶囊、恢复快照与计划关闭事务：[resumability.md](references/resumability.md)
- 仓库已有其他 project skills 时的文档归属：[project-skills.md](references/project-skills.md)

</details>

## 目录结构

```text
project-doc-harness/
├── SKILL.md                   # agent 工作流与维护边界
├── README.md                  # 安装与使用说明
├── LICENSE                    # MIT 许可证
├── agents/openai.yaml         # Codex 展示信息与默认提示
├── references/
│   ├── doc-contracts.md       # 工件、元数据、新鲜度与检查边界契约
│   ├── resumability.md        # 跨会话状态、恢复快照与计划关闭契约
│   ├── project-skills.md      # 已有项目 skills 的文档整理规范
│   └── checker.md             # 内置检查器的解析规则与排错
├── scripts/doc_harness.py     # 单文件初始化与检查脚本
└── tests/                     # 标准库 unittest 测试
    ├── support.py
    ├── test_cli.py
    ├── test_layout.py
    ├── test_markdown.py
    ├── test_metadata.py
    └── test_recovery.py
```

## 许可证

[MIT](LICENSE) · Copyright (c) 2026 dckong
