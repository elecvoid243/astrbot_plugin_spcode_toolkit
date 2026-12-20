# Changelog

spcode 工具箱的版本变更记录。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.0.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。本文件由 AstrBot Dashboard 插件页的
「更新日志」按钮直接读取并渲染。

## [v2.38.0] - 2026-12-19

### 变更

- 需要与 AstrBot 同步升级。`astrbot_file_remove` 与 `todo_manage` 两个 LLM 工具迁入 AstrBot 内核作为内置工具，插件不再注册也不再包含其实现。
- 移除插件侧 `astrbot_file_remove` 的旧核心回退实现与让位 shim；文件删除统一由核心内置 `astrbot_file_remove` 提供。
- `todo_manage` 的 6 个 action、`.md` 存储格式、subagent 隔离与 TTL 配置随工具迁入核心；旧 todo 文件由核心首次使用时复制到 `data/agent_todos`。

### 移除

- 移除插件 `FileRemoveTool` / `TodoManageTool` / `todo_list` 存储及相关配置、system_prompt 指引与测试。
- 移除 `enabled_tools` 的 `todo_list`、`file_remove` 组别名及 `todo_manage`、`astrbot_file_remove` 工具项。
- `file_remove_blacklist` 配置字段保留给 codegraph 目录校验兼容；文件删除黑名单请改用核心 `provider_settings.file_remove_blacklist`。

## [v2.37.0] - 2026-12-18

### 变更

- 需要与 AstrBot 同步升级。项目管理、目录选择、工作树和开发规范迁至 AstrBot，移除插件的项目指令、整组 /agentsmd 及相关设置。
- Git、文件操作和行内评论跟随会话工作目录。Web API 校验会话归属与工作树选择，拒绝过期的目录。详见 README 的工作区与升级说明。
- ChatUI 工作台后端迁至 AstrBot 核心：文件浏览与写入、文档管理、文件引用与二进制预览、评审注释、终端页、顺便问问与全部 Git 接口改由核心提供，Dashboard 改调核心 API。

### 移除

- 移除插件侧已迁入内核的 20 余个 Web API 实现（文件工作区、Git、终端、btw、评审注释），不再与核心保留重复实现。
- 移除插件的 `git_path` 配置读取，Git 可执行文件改由内核统一解析（随包 Git 优先、系统 PATH 兜底、支持全局路径覆盖）。
- 插件保留 code_check / code_format / codegraph / vivado / operation-progress 与 LLM 开发工具；未启用插件时 ChatUI 隐藏代码检查与格式化按钮。

## [v2.36.0] - 2026-11-22

### 新增

- 已加载 SPCode 项目的助手可以在代码审查回复中留下行内评论。插件使用本轮请求的工作树校验文件和行号，并为评论记录文件版本。搭配支持此功能的 AstrBot Dashboard，点击回复下方的评论即可在文件侧栏定位源码。

## [v2.35.1] - 2026-11-18

### 修复

- `/codegraph init` 与 `POST /spcode/codegraph-init` 不再对已建索引的目录空转：目录内存在 `.codegraph/codegraph.db` 时改跑 `codegraph sync`（增量更新），只有无索引时才执行 `codegraph init`。此前 `init` 在已初始化目录上只打印 `Already initialized` 并以退出码 0 返回，插件据此回报“初始化完成”，索引实际一个字节没变。
- 移除 `init` 报“已初始化”时的 `--force` 重试：`codegraph init --force` 只解除 home / 文件系统根目录保护，不会重建索引；改为 `sync` 兜底。
- `POST /spcode/codegraph-init` 响应新增 `data.mode`（`"init"` / `"sync"` / `null`），供前端区分“新建索引”与“增量更新”；`initialized` 语义不变（索引已就绪）。
- `tests/test_codegraph_cmd.py` 迁移到 `CodegraphManager`（PR-6 后遗留的 `_codegraph_init_or_uninit` / `_codegraph_set_project` 引用已失效，该文件此前 21 个用例报 AttributeError），并补齐 `sync` 分支与 `sync` 兜底用例。

## [v2.35.0] - 2026-11-11

### 变更

- `/plan` / `/build` 迁移到 AstrBot 核心：改用核心 `/mode readonly|workspace|full` 三态命令，模式状态与 ChatUI 文件访问模式 chip 共享同一份 per-umo 持久化状态。只读模式下的工具黑名单改由核心 `provider_settings.file_access_readonly_blocked_tools` 控制（不含 `astrbot_execute_shell` / `astrbot_execute_python`）。
- 6 个 todo 工具（`todo_create` / `todo_query` / `todo_add` / `todo_update` / `todo_delete` / `todo_clear`）合并为单一 `todo_manage`，通过 `action` 参数分发（query / create / add / update / delete / clear）。
- `action` 与参数的对应关系逐行写入工具 description；`call()` 内做参数矩阵校验，缺参数时返回可执行的 proposal。
- `enabled_tools` 的 `todo_list` 组别名保留，展开为 `todo_manage`。
- `TodoStore` 的 6 个方法签名不变（行为等价锚在 store 层），`TodoStore.modify()` 保留为 store 层 legacy 入口。
- 本地 LLM 工具数由 17 个减为 7 个（独立工具 6 + todo 1）。

### 移除

- 移除 `inta_shell` 交互式 Shell 工具集（5 个工具：`astrbot_inta_shell_start` / `_send` / `_read` / `_stop` / `_list`）及其运行时组件、配置项与测试。AstrBot 核心已内置等价的 `astrbot_execute_shell` / `astrbot_shell_session`，本插件不再重复提供。
- `enabled_tools` 的 `inta_shell` 组别名一并移除；老配置中残留的该条目会被 `filter_enabled_tools()` 报告为 `unknown` 并忽略。
- `plan_mode` 配置分组随 `/plan` `/build` 迁移一并删除（其默认黑名单曾移除 3 个 inta_shell 写工具名）。
- 删除 6 个 todo 工具文件与 `tools/function_tools/todo_modify.py`（v2.6 的 3-in-1 legacy 工具）。
- 删除 `tools/security/plan_mode.py`、`tools/webapi/plan_mode.py`、`/spcode/plan-mode` GET+POST 两条路由，以及 3 个专属测试文件（43 用例）。

## [v2.34.1] - 2026-11-08

### 修复

- plan 模式不再禁用 `astrbot_execute_shell` / `astrbot_shell_session`：只读模式保留 shell 执行，旧配置中仍列出的这两项会被忽略；Windows 下由只读文件沙盒限制写入，其他平台由 shell 工具自身拒绝写入。

## [v2.34.0] - 2026-11-07

### 变更

- 项目加载改为“选路径即加载”：只登记工作目录；目录内已有 `AGENTS.md` 时注入 system prompt，不存在时不再自动调用 LLM 生成。
- 项目加载不再自动执行 codegraph init；索引改由 `/codegraph init` 或 WebUI 的 Codegraph 管理页手动初始化。
- `/project load` 与 `POST /spcode/project-load` 共用同一条流水线；`force` / `replace` 改为原子替换，新路径校验与 AGENTS.md 注入成功后才替换旧项目，失败时保留旧项目。
- `GET /spcode/project-status` 新增 `agents_md` 字段；`no_codegraph` 仅保留兼容、不再产生行为。

## [v2.33.1] - 2026-11-04

### 修复

- 运行包构建时为 Vivado MCP 的 TCL 会话、GUI 启动器、进程清理与 Verilog 编译检查补充 Windows `CREATE_NO_WINDOW`，避免 `pythonw.exe` 宿主下闪现控制台。
- 同时修补 ruff、clang-format、cppcheck Python 包装器和辅助脚本的子进程调用，共 24 处；源码补丁可重复应用，清单与校验值随运行包分发。
- 新增真实 pythonw 回归验证，并将插件源码检查与运行包依赖检查分开。使用旧运行包时需重新构建或部署新版运行包。

## [v2.33.0] - 2026-11-04

### 变更

- 新增 Windows x64 独立工具运行包：包含 CPython 解释器、标准库、MSVC DLL 与锁定的工具依赖，可移动目录、离线部署。
- Vivado MCP、ruff、clang-format、cppcheck、CRAP 分析、文件搜索和插件回收站操作统一使用运行包；不再向 AstrBot 宿主环境安装这些依赖，也不回退到宿主工具。
- 随包提供 cpplint；保留现有 C/C++ 检查流程。`install_vivado_mcp.py` 改为统一运行包构建器的兼容入口。

## [v2.32.1] - 2026-10-31

### 修复

- 统一 `metadata.yaml`、`main.py` 插件注册、README、AGENTS.md 与本更新日志的版本标识，修复插件版本与文档版本不一致的问题。
- 补齐 v2.32.0 的渐进式 Git Diff 发布说明。

本版本不改变运行行为。

## [v2.32.0] - 2026-10-25

### 变更

- Git Diff 改为渐进式加载：`GET /spcode/git-diff` 返回分页文件元数据，避免首次加载时生成所有文件的 patch。
- 新增 `GET /spcode/git-diff/file` 按需读取单文件 patch，及 `GET /spcode/git-diff/full` 为提交对话框提供全量 patch。

## [v2.31.3] - 2026-10-17

AGENTS.md 自动生成质量改造：提示词按 Codex `/init` 风格重写、生成时采集真实提交历史、
并给自动生成加了长度护栏。

### 新增

- **生成时采集 git 提交历史**：`/agentsmd init` 与 `/agentsmd update` 在生成前读取该目录
  所属仓库最近 20 条提交（`git log --no-merges --pretty=format:%h %s`），作为「提交与 PR 规范」
  章节的事实依据，避免 LLM 凭空编造 `type(scope):` 之类的约定。
  - 单条主题截断到 200 字、总量 4096 字封顶、子进程 3 秒超时；
  - 任何失败（目录不是仓库 / 未安装 git / 超时 / 非零退出）**静默跳过**，不影响生成；
  - 采集范围遵循 `git -C <dir>` 语义：目录是子目录时得到的是整仓历史，这是 Git 的固有行为。
- **配置项 `agentsmd_max_chars`**（`int`，默认 `10000`）：`/agentsmd init` 与 `/agentsmd update`
  自动生成内容的长度上限（字符数）。`0`（或负数）= 不限制。

### 变更

- **模型提示词按 Codex `/init` 风格重写**（两套模板都改）：
  - 代码目录模板给出可增删的章节清单：项目结构与模块组织 / 构建、测试与本地开发 /
    代码风格与命名约定 / 测试规范 / 提交与 PR 规范 / 其他；
  - 文档目录模板同样收敛为：目录用途 / 内容组织 / 维护约定 / 工具与脚本 /
    其他；
  - 新增「只写仓库中实际看到的事实，不要编造不存在的命令、脚本或目录」「避免『保持代码整洁』
    这类空泛表述」等约束，并给出篇幅区间（代码目录 1200–2500 字，文档目录 800–2000 字）。
- **prompt 装配收口**：上下文统一由 `build_project_context()` 组装（目录扫描 + 可选提交历史），
  输出约束统一由 `build_output_constraints()` 生成，消除 `init` / `update` 各写一份尾巴导致的
  措辞漂移。
- **兜底内容一级标题**：`DEFAULT_AGENTS_MD` 首行由 `# AGENTS.md` 改为 `# 项目指南`，与生成
  模板的一级标题一致。

### 修复

- **超限自动生成不再无限增长**：超过 `agentsmd_max_chars` 时先请 LLM 压缩重写一次；若压缩失败、
  返回空、返回更长或仍超限，则回退**原始草稿**并按小节边界截断（`##` → 段落 → 行 → 硬切），
  末尾追加标注 `> （已按 agentsmd_max_chars=N 截断，原文 M 字）`。成功消息按结果追加
  「（已压缩至 N 字）」或「（已截断至 N 字，原文 M 字）」。
- **`/agentsmd update` 不再误伤手工内容**：LLM 空产出（内容过滤、静默超时）时原样保留现有
  AGENTS.md，不再把它送进长度护栏——此前会把用户手工维护的文件静默截断，且写盘无备份。

### 边界与可逆性

- 长度护栏**只作用于自动生成**。手工编辑的 AGENTS.md 不受限制，`on_llm_request` 注入侧
  零改动（长文件仍按用户意图完整注入）。
- `agentsmd_max_chars = 0` 完全回到改造前行为：不检测、不压缩、不截断、不追加消息后缀。
- 自定义 `init_template` 仍然全局覆盖模板选择，但同样受 `agentsmd_max_chars` 约束
  （约束文本独立追加，不依赖模板内容）。

## [v2.31.2] - 2026-10-07

### 变更

- 注入到 system_prompt 的指引文本（项目路径 / 激活的 worktree / vivado）统一为英文。

### 修复

- codegraph 安装目录查找优先使用配置目录，避免误用 standalone 版本。
- `git-file-export` 的临时导出文件改放到 `plugin_data` 下，遵循插件数据目录约定。
- Web API 读取 git blob 时保留原始字节，并支持以 index 为基线（未提交的改动也能取到内容）。

## 更早版本

v2.31.0 及更早的版本说明见 `metadata.yaml` 的「版本历程」段（Dashboard 插件页的插件描述里
同样可见），或 `git log`。
