# 检查器实现与排错

只有排查 `doc_harness.py` 检查失败或维护脚本时才需要读本页。工件和内容契约见[机械检查与内容审阅](doc-contracts.md#机械检查与内容审阅)。

## 排查检查失败

1. 查输出中的文件、字段和行号。`ERROR` 会使检查失败，`WARN` 仅在 `--strict` 下使检查失败，`INFO` 不影响退出码。
2. 元数据标量报错时先修复对应行的引号或注释，再重新检查。检查器不会把同一个损坏的值继续报成未知类型或无效日期。
3. 索引或入口缺少链接时，添加指向实际文件的 Markdown 内联链接。若报告锚点缺失，检查目标标题生成的 ID，或改用显式 HTML 锚点。
4. 报告占位或个人路径时，分别核对实际未填内容和报出行的命令。确认检查对象是仓库根目录下的入口。
5. 项目需要内置检查器未支持的 YAML 或 Markdown 语法时，用项目自己的解析器验证等价契约。

## Frontmatter 标量

检查器读取文件开头由 `---` 包围的简单平面 frontmatter，按每行第一个冒号切分 `key: value`。支持 LF、CRLF、UTF-8 BOM 和末尾分隔线后没有换行。值可不加引号，也可整体用成对的单引号或双引号包围。行首注释和引号外由空白分隔的 `#` 注释不计入字段值。引号内的 `#`、没有前置空白的 `#` 和值内的冒号均保留。

```yaml
status: 'active' # 生命周期
label: "a # b"
source: https://example.org/path#fragment
```

对检查器实际读取的受控字段（`doc_type`、`status`、`last_reviewed`、`owner`、`updated_at`、`observed_at`、`observation_max_age_days`、`verified_commit`、`work_status`、`superseded_by`、`deprecation_reason`），若标量引号未闭合、使用转义引号，或收尾引号后还有注释以外的语法，检查器会以文件、行号和字段定位错误。本子集不支持 YAML 转义、双写引号、块标量或嵌套结构；其他自定义字段遇到上述写法时静默跳过。

## 围栏、结构字段与占位

- 链接、锚点、结构标题、恢复字段和占位扫描会跳过反引号或波浪号围栏代码，包括列表和引用中的围栏。结构检查识别正文的 ATX 标题。围栏内容仍属相应章节正文，因此只有命令或输出代码块的 `Final validation` 不算空。
- 在 `Resume snapshot` 中，验证子字段必须放在 `Last verified` 条目内。检查恢复字段时，只解开覆盖整个值的单个合法行内代码跨度，因此不能用反引号让 `TODO`、`TBD` 或 `None` 冒充有效的下一步或验证值。仅嵌入命令的普通句子不变，frontmatter 也不做此解包。`Unknown` 的证据缺口应在取得证据后更新。
- 通用占位计数查找正文中独立的 `TODO` / `TBD`，跳过有效行内代码以及 Markdown 链接和图片的目标地址。反斜杠转义的反引号不会开启代码跨度。正文中需要提及字面词时（例如规范说明），用行内代码写 `` `TODO` `` / `` `TBD` `` 即可避免误报。frontmatter 只查解析后的标量值，不查原始注释。
- 当前受管文档（`active`、`blocked`、`accepted`、`implemented`）和根 `AGENTS.md` 中的占位各按文件告警。为兼容旧模板，根入口的 Build、Test、Lint 命令项若整个值是行内代码形式的 `TODO` 或 `TBD`，也计为占位。全仓扫描的占位汇总是信息提示。

## 本地链接与标题锚点

检查器识别 Markdown 内联链接，不把行内代码或围栏代码里的链接示例当成真实链接。显示文字含行内代码的真实链接仍会检查。相对路径以链接所在文件的目录为基准，单个 `/` 开头的路径从仓库根目录解析。为兼容不同渲染器，优先使用仓库相对链接。路径、查询参数和片段先分开，再对路径和片段各做一次百分号解码，所以 `a%23b.md` 指向文件 `a#b.md`。

根 `AGENTS.md` 的项目状态入口和各索引条目按解析后的文件路径匹配，可指向自定义映射路径，也可带片段。索引检查跳过导航文件（`index.md`、`README.md`、`AGENTS.md`）。仅提及文件名、只在显示文字里写文件名、链接到另一个名字相似的文件，或把链接放在代码示例里，都不算。片段是否存在由锚点检查单独判断。

缺失的目标报错。对已存在的 `.md` 文件，检查器校验非空片段，包括同页 `#片段`，找不到则告警。它按 ATX 与 Setext 标题的可见文字生成 GitHub 风格 ID，保留中文等 Unicode 文字并处理重复 ID，同时接受显式 `<a id="…">` 与 `<a name="…">`。非 Markdown 文件的片段（如 `foo.py#L10-L20`）不做标题检查。引用式链接、外链和 `{#custom}` 等自定义锚点方言由项目工具核对。

## 扫描范围与个人路径

- 全仓 Markdown 扫描跳过 `.git`、`node_modules`、`vendor`、`.venv`、`venv`、`__pycache__` 和配置的 `exclude`。不会全局忽略 `build` 或 `dist`。已排除文件仍可作为其他文档链接的目标。
- 计划发现只读取 `active/` 或 `completed/` 下直接存放的 Markdown 文件，不包括 `index.md`、`README.md` 或 `AGENTS.md`。子目录的普通文档仍参与全仓 Markdown 扫描。若其中的 frontmatter 显式声明 `doc_type: plan`，会提示移到对应目录的顶层。
- 根 `AGENTS.md` 的个人路径检查逐行读取原文，含行内命令与围栏代码。它会对含写死的用户主目录 skill 路径的行告警，例如 `~/.agents/skills/…`、`$HOME/.codex/skills/…`、`${HOME}/.agents/skills/…`、`/root/.codex/skills/…`、`/Users/alex/.codex/skills/…`、`/home/alex/.gemini/config/skills/…` 或 `C:\Users\Alex\.gemini\skills\…`。个人 `.codex/` 或 `.gemini/` 下非标准安装位置的 `doc_harness.py` 也会告警。仓库相对路径和 `DOC_HARNESS_SKILL_DIR` 用法不在此列。可移植的调用方式见 [SKILL.md](../SKILL.md#检查入口)。
