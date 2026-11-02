# Changelog

spcode 工具箱的版本变更记录。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.0.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。本文件由 AstrBot Dashboard 插件页的
「更新日志」按钮直接读取并渲染。

## [v2.32.1] - 2026-10-31

统一插件元数据、README、AGENTS.md 与本更新日志的版本标识（发布元数据一致性守卫，
见 `tests/test_plugin_release.py`），并补齐下列此前未发布说明的功能变更。

### 新增

- **vivado-mcp 隔离环境集成**：新增 `scripts/install_vivado_mcp.py`，一键在插件根目录创建
  `.venv-vivado` 隔离虚拟环境并安装 pinned `vivado-mcp==0.3.27`，不再污染 AstrBot 宿主依赖；
  `tools/_vivado_mcp.py` 的启动器检测优先使用 `.venv-vivado` 内的 python，回退当前解释器。
  `requirements.txt` 相应移除 `vivado-mcp` 直接依赖（改由安装脚本管理），并新增
  `pywin32`（Windows 回收站 COM 依赖）；`.gitignore` 忽略 `.venv-vivado/`；`/vivado`
  未安装提示改为引导运行安装脚本。
- **宿主机文件管理（新端点，认证边界，独立于 Agent/项目权限）**：
  - `POST /spcode/host-file-manage` — 宿主机单文件回收站删除（Windows 原生 COM 回收，
    明确拒绝永久删除；非 Windows 走 send2trash）；
  - `POST /spcode/host-file-write` — 宿主机文本文件保存，基于 SHA256 `base_revision`
    的乐观并发控制（对方已改动时拒绝并返回新 revision，防覆盖他人编辑）。
- **codegraph 安装目录检测重构**：`codegraph_install_dirs()` 提供三级候选
  （用户配置 → 同级插件 `astrbot_plugin_tc_memory` standalone → AstrBot `external_tools`），
  逐目录校验 `node` 与 `codegraph.js` 完整性，目录不存在 / 不完整 / 不安全时跳过并继续
  下一候选，全部失败返回空。
- **发布元数据一致性守卫**（`tests/test_plugin_release.py`）：断言 `metadata.yaml` 版本为
  semver、`CHANGELOG.md` 首条版本等于 metadata 版本、README 与 AGENTS.md 顶部「当前版本」
  与 metadata 一致——把发版时的手工核对变成可失败的测试。

### 变更

- **文件删除一律进系统回收站**：`DELETE /spcode/docs` 与 `POST /spcode/file-remove`
  从直接 `unlink`（永久删除）改为 `trash_file`（Windows 原生 COM 回收 + 非 Windows
  send2trash），回收失败返回 `trash_failed` 且**绝不回退永久删除**。
- **git-show 的 rename/copy patch 修复**：rename/copy 行的单文件 patch 现在同时把
  `new` 与 `old` 路径放进 pathspec（旧实现 `git show <ref> -- <new>` 会把纯 rename
  当作 add）；`max_files` 截断前先在 name-status 表内查找目标，保证 `max_files=1`
  时单文件 patch 仍可用；base blob 按 `old_path` 从父 commit 获取，父侧缺失时省略
  base 字段而非报错。
- **file-browser 目录响应重构**：目录浏览改由 `_build_directory_response` 统一构造，
  附带父目录元数据（供前端面包屑导航）。
- **webapi 生命周期开关**：`SPCodeToolkit` 新增 `_webapi_active` 标志，`terminate()`
  置为 `False` 后所有 `/spcode/*` 端点直接返回 disabled——已注册回调不得超出插件
  实例的活跃生命周期。

### 修复

- 统一 `metadata.yaml`、`main.py` 插件注册、README、AGENTS.md 与本更新日志的版本标识，
  修复插件版本与文档版本不一致的问题。
- 补齐 v2.32.0 的渐进式 Git Diff 发布说明。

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
- **发布元数据一致性守卫**（`tests/test_plugin_release.py`）：断言 `metadata.yaml` 版本为
  semver、`CHANGELOG.md` 首条版本等于 metadata 版本、README 与 AGENTS.md 顶部「当前版本」
  与 metadata 一致——版本号散落四处、历史上确实漂移过（README 曾长期停在 v2.23.2），
  把这层契约变成可失败的测试而非靠发版时手工核对。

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
