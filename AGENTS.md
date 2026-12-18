# AGENTS.md - spcode 工具箱

> **当前版本: v2.37.0** · Author: elecvoid243 · 最后更新: 2026-12-18

本文件供在本仓库工作的编程代理（coding agent / LLM agent）使用，描述项目结构、构建/测试命令与代码规范。修改任何代码前请先通读本文件。

## 项目信息

- **项目名称**: spcode 工具箱 (`astrbot_plugin_spcode_toolkit`)
- **项目绝对路径**: `F:\github\astrbot_plugin_spcode_toolkit`
- **项目类型**: AstrBot 插件（Python）
- **Python 版本**: 3.10+（用到 `list[str]`、`X | None` 等内置泛型）
- **依赖管理**: 工具依赖锁定在 `scripts/runtime-requirements.lock`，部署到 `runtime/python`；`requirements.txt` 仅保留宿主依赖说明，不向 AstrBot 环境安装工具依赖
- **测试框架**: pytest
- **目标平台**: 以 Windows 为首选（`es.exe` / PowerShell 路径）；Linux/macOS 有 fallback
- **仓库**: https://github.com/elecvoid243/astrbot_plugin_spcode_toolkit

## 构建 / Lint / 测试命令

> 本项目为 Python AstrBot 插件，**不使用 msbuild**，无需独立构建步骤。打包/加载由 AstrBot 宿主在启动时读取 `main.py` 完成。

### Lint

```bash
# Python 代码 lint（项目根目录）
ruff check .

# Python 代码自动修复（可选，提交前请审阅 diff）
ruff check . --fix
```

> **注意**: 当需要 lint Python/C++ 文件时，优先使用内置 `code_check` 工具（Python 走 ruff；C/C++ 走 cppcheck 正确性 + clang-format 格式检查，与 code_format 同源），不要通过 `subprocess.run` 或 shell 调用。格式化同理使用内置 `code_format` 工具（C/C++/Java/JS/TS/C# 走 clang-format，项目内 `.clang-format` 优先）。

### 测试（pytest）

```bash
# 运行全部测试
pytest tests/

# 全部测试 + 详细输出
pytest tests/ -v

# 单个测试文件（按模块/子领域命名，与 tools/ 对应）
pytest tests/test_auth_guard_mcp.py
pytest tests/test_code_check_api.py
pytest tests/test_code_check_clang_format.py
pytest tests/test_code_check_config_overrides.py
pytest tests/test_code_crap.py
pytest tests/test_code_crap_api.py
pytest tests/test_code_format.py
pytest tests/test_code_format_api.py
pytest tests/test_code_tools_webapi_helpers.py
pytest tests/test_codegraph_cmd.py
pytest tests/test_codegraph_init_endpoint.py
pytest tests/test_codegraph_launcher.py
pytest tests/test_codegraph_mcp.py
pytest tests/test_codegraph_set_endpoint.py
pytest tests/test_codegraph_status.py
pytest tests/test_codegraph_subsystem.py
pytest tests/test_config_filter.py
pytest tests/test_cppcheck_enable_config.py
pytest tests/test_external_tools_defaults.py
pytest tests/test_file_remove.py
pytest tests/test_file_remove_core_shim.py
pytest tests/test_file_remove_injection.py
pytest tests/test_file_remove_restore.py
pytest tests/test_fs_guard_tools.py
pytest tests/test_git_endpoint_preflight.py
pytest tests/test_guidance_text.py
pytest tests/test_helpers.py
pytest tests/test_helpers_encoding.py
pytest tests/test_install_tool_runtime.py
pytest tests/test_llm_inject.py
pytest tests/test_native_workspace.py
pytest tests/test_no_window_kwargs.py
pytest tests/test_operation_progress.py
pytest tests/test_operation_progress_endpoint.py
pytest tests/test_path_safety.py
pytest tests/test_plugin_release.py
pytest tests/test_reason_code.py
pytest tests/test_reason_codes_spec_b.py
pytest tests/test_run_git_async.py
pytest tests/test_runtime_patches.py
pytest tests/test_security_admin.py
pytest tests/test_smoke_todo_refactor.py
pytest tests/test_stats.py
pytest tests/test_stdio_allowlist.py
pytest tests/test_todo_guidance_inject.py
pytest tests/test_todo_list.py
pytest tests/test_todo_manage.py
pytest tests/test_todo_scope.py
pytest tests/test_todo_ttl_cleanup.py
pytest tests/test_tool_runtime.py
pytest tests/test_tool_runtime_integration.py
pytest tests/test_validate_repo_relative_file.py
pytest tests/test_vivado_availability.py
pytest tests/test_vivado_bootstrap.py
pytest tests/test_vivado_cmd.py
pytest tests/test_vivado_e2e.py
pytest tests/test_vivado_inject.py
pytest tests/test_vivado_launcher.py
pytest tests/test_vivado_state.py
pytest tests/test_vivado_status_endpoint.py
pytest tests/test_vivado_subsystem.py
pytest tests/test_webapi_end_to_end.py
pytest tests/test_webapi_helpers_smoke.py
# 单个测试用例（按函数名）
pytest tests/test_file_remove.py::test_specific_function_name

# 单个测试用例（按类+方法）
pytest tests/test_todo_list.py::TestClassName::test_method_name

# 按关键字筛选
pytest tests/ -k "todo"
pytest tests/ -k "codegraph"
pytest tests/ -k "path_safety"
pytest tests/ -k "worktree"

# 首个失败即停止，便于定位
pytest tests/ -x

# 显示 print / logging 输出
pytest tests/ -s

# 覆盖率（可选）
pytest tests/ --cov=tools --cov-report=term-missing
```

### 加载到 AstrBot

将项目根目录放入 AstrBot 插件目录，启动 AstrBot 即可加载 `main.py`。本地开发可用符号链接而非复制。

### 独立工具运行环境（v2.33.1，Windows x64）

- 构建：在插件根目录运行 `python scripts/install_tool_runtime.py --archive dist/spcode-tool-runtime-win-amd64.zip`。构建器下载并校验官方 CPython 嵌入式发行包，不创建 venv；`install_vivado_mcp.py` 为同一构建器的兼容入口。
- 离线部署：把上述 ZIP 解压到插件根目录，确认存在 `runtime/python/python.exe` 和 `runtime/manifest.json`，再重启 AstrBot。解释器、标准库、工具依赖与 MSVC DLL 随包分发。
- 修改依赖时编辑 `scripts/runtime-requirements.txt`，通过 `--requirements scripts/runtime-requirements.txt` 构建并核验，再同步 `scripts/runtime-requirements.lock`。不要把工具依赖加回宿主的 `requirements.txt`。
- `scripts/_runtime_patches.py` 在构建时为锁定 wheel 的 24 个子进程调用补充 Windows `CREATE_NO_WINDOW`，不修改宿主包或全局 subprocess。升级依赖时须审查并同步 `EXPECTED_CALLS`；补丁与源码散列记录在运行包 manifest 的 `source_patches`，不要只手工修改已部署的 site-packages。
- 调用入口集中在 `tools/_tool_runtime.py`；`_runtime_worker.py` 仅接受固定操作。缺失运行包时返回结构化错误，不得回退到宿主 Python、用户 site-packages 或 PATH 中的工具。
- 修改运行环境或调用入口后，运行 `pytest tests/test_tool_runtime.py tests/test_tool_runtime_integration.py tests/test_install_tool_runtime.py tests/test_runtime_patches.py tests/test_no_window_kwargs.py`。集成用例必须真实调用运行包，包含目录迁移、清空宿主环境变量、MCP 初始化、pythonw 子进程标志与工具执行验证；业务单元测试的 worker 上下文 mock 由 `tests/conftest.py` 管理。

## 目录结构与架构

```text
astrbot_plugin_spcode_toolkit/
├── main.py                       # 插件入口：注册工具/命令/事件 + L1 鉴权 + 多个 @filter.on_llm_request 钩子
├── metadata.yaml                 # 插件元信息（AstrBot 加载识别）
├── _conf_schema.json             # 配置 schema（分组结构，_flatten_config 拍平）
├── requirements.txt              # 宿主依赖说明；工具依赖见 scripts/runtime-requirements.lock
├── runtime/                      # 自带 CPython 与工具依赖（构建产物，不纳入 Git）
├── README.md                     # 项目说明（面向用户/社区）
├── CHANGELOG.md                  # 更新日志（Dashboard 插件页「更新日志」读取）
├── AGENTS.md                     # 本文件（面向 coding agent）
│
├── data/                         # 数据/资源（随插件分发）
│   ├── t2i_templates/            # HTML 模板
│   ├── temp/                     # 临时文件
│   └── workspaces/               # 沙箱化工作区
│
├── docs/                         # 项目文档 / 评审记录
│   ├── api/                      # Web API 前端消费参考
│   │   ├── web-api.md
│   │   ├── webapi-file-discard-hunk-api.md
│   │   ├── webapi-git-init-branch-revert-api.md
│   │   ├── webapi-git-repo-check-api.md
│   │   ├── webapi-git-worktree-mgmt-api.md
│   │   ├── v2.17.0-endpoints-frontend.md
│   │   └── v2.17.1-git-init-force-frontend-notice.md
│   ├── webapi_endpoints_report.md
│   ├── webapi-git-show-api.md
│   ├── webapi-git-workflow-api.md
│   ├── code_format_response_spec.md
│   ├── file_remove_review_2026-06-07.md
│   └── superpowers/              # specs/（设计）+ plans/（实施计划）+ reviews/ + handoffs/
│
├── tests/                        # pytest 测试（75+ 文件，与 tools/ 对应）
│   ├── __init__.py
│   ├── conftest.py               # 共享 fixtures
│   ├── test_*.py                 # 见上方"测试"命令清单
│   └── fixtures/                 # 测试夹具（样本文件/目录）
│       ├── webchat_todo_fixture.md
│       └── cpp_sample/           # C++ 样本（main.cpp / widget.cpp / widget.h）
│
└── tools/                        # 工具实现层（子包化，PR-0~PR-7 拆分自 main.py）
    ├── __init__.py
    ├── _helpers.py               # [内部] run_cmd / unwrap / proposal_reply / run_sync /
    │                             #            _is_valid_ref_name
    ├── _config.py                # [内部] 配置读取辅助
    ├── _config_filter.py         # [内部] enabled_tools 过滤逻辑 + 快捷组名展开
    │                             #            (ALL_TOOL_NAMES / filter_enabled_tools / _TOOL_GROUPS)
    ├── _path_safety.py           # [内部] 统一路径安全校验（系统黑名单 + 用户黑名单）
    ├── _codegraph_mcp.py         # [内部] codegraph 启动器检测 + CLI 构造（legacy，新代码用 codegraph/ 子包）
    ├── _code_detect.py           # [内部] 代码语言/扩展名检测
    ├── _guidance_text.py         # [内部] system_prompt 注入指引文本常量
    ├── _stats.py                 # [内部] 统计辅助
    │
    ├── codegraph/                # codegraph MCP + 命令管理子系统（PR-6 拆分）
    │   ├── __init__.py           #   CodegraphManager / bootstrap_mcp / shutdown_mcp / state
    │   ├── bootstrap.py          #   MCP server 启动 + 配置构造 (build_mcp_cfg)
    │   ├── manager.py            #   /codegraph init/uninit/set handler
    │   └── state.py              #   模块级状态（task 引用 + per-dir lock）
    │
    ├── vivado/                   # vivado-mcp FPGA 集成分系统 (v2.21, PR-1~PR-4 2026-07-23/24)
    │   ├── __init__.py           #   VivadoSubsystem facade + 可用性门控 (is_vivado_enabled 等)
    │   ├── availability.py       #   is_vivado_enabled/installed/mcp_running + check_vivado_available
    │   ├── bootstrap.py          #   bootstrap_mcp / shutdown_mcp (std::python -m vivado_mcp)
    │   ├── inject.py             #   inject_vivado_guidance (on_llm_request 指引)
    │   ├── manager.py            #   /vivado status|start|stop|path handler
    │   └── state.py             #   VivadoState 模块级单例 + sessions 缓存 (5s TTL)
    │
    ├── security/                 # L1 管理员鉴权
    │   ├── __init__.py           #   check_is_admin 导出
    │   └── admin.py              #   L1 管理员鉴权
    │
    ├── function_tools/           # 7 个 LLM FunctionTool 类（一文件一工具，PR-2 拆分）
    │   ├── __init__.py           #   ALL_TOOL_CLASSES 集中注册表
    │   ├── _common.py            #   record_and_run 模板
    │   ├── code_check.py
    │   ├── code_format.py        #   v2.14（写入工具）
    │   ├── code_crap.py          #   v2.25 CRAP 风险检测（只读）
    │   ├── es_search.py
    │   ├── file_diff.py          #   astrbot_file_compare
    │   ├── file_remove.py        #   上移核心(v2.29.3);核心内置同名工具时 shim 让位不注册
    │   ├── todo_base.py          #   _TodoToolBase 共用基类 + scope 注入（v2.28.0）
    │   └── todo_manage.py        #   v2.35: 6 个 action 单工具（create/query/add/update/delete/clear）
    │
    ├── llm_inject/               # system_prompt 指引注入辅助
    │   └── __init__.py           #   inject_guidance（marker 防重复）
    │
    ├── code_check.py             # [legacy 入口] code_check 业务实现
    ├── code_format.py            # [legacy 入口] code_format 业务实现
    ├── code_crap.py              # [业务实现] code_crap 业务实现（2026-08-30）
    ├── es_search.py              # [legacy 入口] es_search 业务实现
    ├── file_compare.py           # [legacy 入口] 文件差异业务实现
    ├── file_remove.py            # [legacy 入口] 删除业务实现
    ├── todo_list.py              # [legacy 入口] v2.6+ stub，保留兼容
    │
    └── webapi/                   # Web API 层（7 条路由记录 / 7 个唯一路径，每端点一文件）
        ├── __init__.py           #   ROUTES 路由表 + HANDLERS 别名 + _wrap() 适配器 + register_webapi_routes()
        ├── _helpers.py           #   ReasonCode / _make_envelope / _git_endpoint_preflight /
        │                         #   _validate_repo_relative_file / _run_git_async / _JSONResponseCompat
        ├── _code_tools.py        #   code-check / code-format 共用的目标解析与执行封装
        ├── _chat_access.py       #   Chat 消费者字段白名单（operation-progress / code-check / code-format）
        ├── code_check.py         #   POST   /spcode/code-check
        ├── code_format.py        #   POST   /spcode/code-format
        ├── codegraph_status.py   #   GET    /spcode/codegraph-status    (v2.14.x)
        ├── codegraph_set.py      #   POST   /spcode/codegraph-set
        ├── codegraph_init.py     #   POST   /spcode/codegraph-init
        ├── operation_progress.py #   GET    /spcode/operation-progress
        └── vivado_status.py      #   GET    /spcode/vivado-status       (v2.21, PR-4 2026-07-23, vivado MCP 状态)
```

### 架构分层

1. **入口层** `main.py`
   - 在 AstrBot 启动时被加载
   - 注册 AstrBot **工具**（7 个本地 LLM 工具，经 `enabled_tools` 过滤；v2.29.3 起若核心已内置 `astrbot_file_remove` 则 shim 让位、跳过注册，见下节）
   - 注册 AstrBot **命令**（`/codegraph`(+别名`/cg`)、`/vivado`）
   - 注册多个 `@filter.on_llm_request()` 钩子：codegraph 指引、todo/file_remove/code_check/code_format 指引、L1 鉴权
   - 读取 `_conf_schema.json` 配置（`_flatten_config` 拍平嵌套分组）
   - **L1 鉴权**：整个 spcode 工具箱为管理员工具集，非管理员不可见任何工具（`_auth_guard` 钩子）

2. **工具层** `tools/`（PR-0~PR-7 拆分自 main.py，子包化）
   - `function_tools/` - 7 个 LLM FunctionTool 类，一文件一工具，`ALL_TOOL_CLASSES` 集中注册表；`main.py` 迭代此列表传给 `context.add_llm_tools(...)`
   - `codegraph/` / `vivado/` / `security/` / `llm_inject/` - 各业务子系统，对外暴露 facade 类
   - 下划线前缀模块（`_xxx.py`）：内部模块，不直接注册为 AstrBot 工具，供其他模块复用
   - 顶层 `xxx.py`（如 `code_check.py`、`file_remove.py`）：legacy 业务实现入口，被 `function_tools/` 引用
   - **关键设计**：`main.py` 仅保留插件入口职责，业务逻辑全部下沉到 `tools/*` 子包

3. **Web API 层** `tools/webapi/`（v3.6+ 自 main.py 拆出）
   - 每个端点一个文件，handler 命名固定为 `async def handle(plugin, ...) -> dict`
   - `__init__.py` 拥有 `ROUTES` 路由表 + `HANDLERS` 别名表 + `_wrap()` 适配器 + `register_webapi_routes()`
   - `main.py.initialize()` 调用一次 `register_webapi_routes(self)` 注册全部路由
   - `_wrap()` 通过 `inspect.signature(handler)` 自动注入 `umo` / `worktree` / `scope` / `path` / `if_none_match` / `body` 形参（handler 必须显式声明才注入；GET 从 query/header 取，POST/PATCH/DELETE 从 JSON body 取）
   - **共享基础设施**（`tools/webapi/_helpers.py`）：
     - `ReasonCode` - 集中所有 reason 码字面量（读/写端点统一引用）
     - `_make_envelope(**fields)` - 统一 envelope 工厂（success/reason/data/elapsed_ms）
     - `_git_endpoint_preflight(plugin, *, umo, worktree_param)` - 前置校验（核对本体工作目录、目录可用性和 Git 仓库）
     - `_validate_repo_relative_file(path, repo_root)` - 4 步路径防御
     - `_run_git_async(..., input_text=None, env=None)` - 异步子进程（支持 stdin / env 覆盖）
     - `_JSONResponseCompat` - 同时是 Response + dict-like，兼容 framework + 测试
   - **Chat 消费者白名单**（`tools/webapi/_chat_access.py`）：只有 `operation-progress` / `code-check` / `code-format` 三个未迁移端点可被 Chat 调用，允许字段由 `CHAT_FIELDS` 限定
   - **新增 webapi 端点流程**：`tools/webapi/<name>.py` 写 `handle()` -> 在 `ROUTES` 添加 `(route, methods, handler, desc)` -> 在 `HANDLERS` 添加别名 -> `tests/test_webapi_end_to_end.py` 更新 routes/handlers 计数断言 -> `tests/test_<name>.py` 单元测试

4. **测试层** `tests/`（75+ 文件）
   - 与 `tools/` 模块对应，命名 `test_<模块名>.py`
   - `conftest.py` 提供共享 fixtures（workspace、临时目录等）
   - `tests/fixtures/` 存放静态样本（含 `cpp_sample/` C++ 样本）
   - `tests/test_webapi_end_to_end.py` 跨端点烟囱测试（路由表 + `_wrap` 注入 + `register_webapi_routes` 注册流程 + handler smoke）

5. **数据层** `data/`
   - `t2i_templates/`：HTML 模板资源
   - `workspaces/`：沙箱化操作的目标根目录（可由配置重定向）
   - `temp/`：临时文件存放

6. **文档层** `docs/`
   - `api/`：Web API 前端消费参考（TypeScript / fetch 示例）
   - `superpowers/`：`specs/`（设计文档）+ `plans/`（实施计划）+ `reviews/` + `handoffs/`
   - 顶层 `webapi_endpoints_report.md` 等端点报告

## file_remove 上移核心 + shim (2026-10-05, v2.29.3)

AstrBot 主仓库（`all` 分支）已内置 `astrbot_file_remove` 工具（`local` runtime）、核心配置
`provider_settings.file_remove_blacklist`、dashboard 路由 `POST /chat/file-changes/restore-removed`。
插件侧相应让位（**shim**），但**不删除**任何代码/路由/测试：

- **shim 探测**（`main.py`）：模块级 `_CORE_PROVIDES_FILE_REMOVE`（默认 `False`，旧核心回退）。
  `__init__` 中 `from astrbot.core.tools.registry import get_builtin_tool_class` 后
  `get_builtin_tool_class("astrbot_file_remove") is not None` 判定核心是否已提供；旧核心无该
  registry（`ImportError`）一律视为“未提供”。为真则从 `tools_to_register` 过滤 `FileRemoveTool`，
  日志 `[file_remove] 核心已提供内置 astrbot_file_remove，插件让位`。
- **删除恢复入口已下线**：旧核心回退用的 `tools/file_remove_restore.py`、
  `tools/webapi/file_remove_restore.py` 与路由 `POST /spcode/file-remove/restore` 已随工作台后端
  迁入内核一并删除，删除恢复统一由内核 `POST /chat/file-changes/restore-removed` 承担。
- **配置兼容**：`_conf_schema.json` 的 `file_remove_blacklist` 仅加 deprecated 标注，**字段名不变**
  （须知第 9 条：不改字段名以免破坏既有用户配置）；新核心用户改用
  `provider_settings.file_remove_blacklist`。该字段仍被 `tools/codegraph/manager.py` 读取。
## 代码风格指南

### 导入 (Imports)

- **遵循 ruff 默认规则**（≈ PEP 8 + pyflakes + isort）
- 顺序：标准库 -> 第三方 -> 本地模块，组间空一行
- 默认绝对导入；仅在循环依赖等必要时使用相对导入
- 禁止 `from x import *`
- 内部模块用下划线前缀（如 `_helpers`），不在 `__init__.py` 中导出
- 跨子包导入使用 `from tools.xxx import yyy`（显式包名）

### 格式化 (Formatting)

- **缩进**：4 空格（PEP 8）
- **行宽**：遵循 ruff 配置（默认 88）
- **字符串**：统一使用双引号 `"`；docstring 同样
- **空行**：模块级函数/类之间 2 行；类内方法之间 1 行
- **文件末尾**：保留单个换行符
- **编码**：UTF-8

### 类型 (Typing)

- **强制使用类型注解**：函数参数、返回值均需标注
- 优先 Python 3.10+ 内置泛型：`list[str]`、`dict[str, int]`、`X | None`
- 复杂结构优先使用 `@dataclass`，避免裸 `dict` 传递
- 工具返回结构必须是 AstrBot 可序列化的（`dict` / `@dataclass` / 基本类型）

### 命名约定 (Naming)

| 类别 | 规范 | 示例 |
|------|------|------|
| 模块 | `snake_case`，内部模块下划线前缀 | `file_remove.py`、`_helpers.py` |
| 类 | `PascalCase` | `FileRemoveTool`、`TodoItem` |
| 函数/方法 | `snake_case` | `delete_file`、`parse_config` |
| 变量 | `snake_case` | `workspace_root`、`max_depth` |
| 常量 | `UPPER_SNAKE_CASE` | `MAX_FILE_SIZE`、`DEFAULT_TIMEOUT` |
| 私有成员 | 下划线前缀 | `_internal_state`、`_validate()` |
| AstrBot 工具名 | 业务前缀 + 功能 | `astrbot_file_remove`、`astrbot_file_compare` |
| MCP 工具名 | 无 `astrbot_` 前缀 | `codegraph_search`、`codegraph_explore` |

### 错误处理 (Error Handling)

- **禁止裸 `except:`**，必须指定异常类型
- 优先捕获具体异常；`except Exception` 仅用于顶层兜底
- 工具层错误：**返回结构化错误给 LLM**，而非抛出异常中断会话
- 路径操作**必须经过 `tools/_path_safety.py` 校验**，防止沙箱逃逸
- 高危操作（文件删除等）实现**双层黑名单 + 批量确认**机制（参考 `file_remove.py`）
- 外部进程调用（cppcheck / clang-format / es.exe / codegraph MCP / git）：**必须**处理退出码与 stderr
- 资源清理：`try/finally` 或 `contextlib` 确保子进程、文件句柄、网络连接关闭
- 自定义异常：为每个工具模块定义专属异常类（如 `FileRemoveError`）

### 日志

- 使用 `logger = logging.getLogger(__name__)` 模块级 logger
- **禁止**使用 `print()` 输出调试信息（测试代码例外）
- 关键操作（文件删除、Shell 执行、MCP 调用、git 写操作）必须记录 INFO 级别日志
- 错误捕获处必须记录 ERROR + 堆栈

### 注释与文档

- 模块/类/公开函数使用 docstring
- 关键逻辑前简短说明意图：`# WHY: ...` 而非 `# WHAT: ...`
- TODO/FIXME 标注：`# TODO(author): description`
- 跨 PR 拆分的模块在 docstring 标注来源 spec（如 `详见 docs/superpowers/specs/...`）

### 工具实现约定

- 工具函数返回值 = AstrBot 可序列化的结构
- 大文件/目录操作必须有**超时**与**进度反馈**
- 涉及外部进程：`subprocess.run(..., check=False, timeout=...)`，**禁止** `shell=True`（除非绝对必要）
- Windows 下子进程调用须抑制 cmd 黑窗：传 `creationflags=subprocess.CREATE_NO_WINDOW`（仅 win32）
- 用户可见的工具名以 `astrbot_` 开头，与 MCP 工具（无前缀）区分
- LLM 工具类继承 `FunctionTool`（dataclass），放在 `tools/function_tools/` 一文件一工具

## 编程代理工作须知

1. **修改前先阅读**对应 `tools/` 模块与 `tests/` 内现有测试，理解架构后再动手
2. **新增 LLM 工具**：在 `tools/function_tools/` 添加文件 -> 在 `__init__.py` 的 `ALL_TOOL_CLASSES` 注册 -> 在 `_config_filter.py` 的 `ALL_TOOL_NAMES` 加名 -> 在 `main.py`（按需）注入配置 -> 在 `tests/` 添加对应测试
3. **新增 webapi 端点**：`tools/webapi/<name>.py` 写 `handle()` -> 在 `ROUTES` 添加 `(route, methods, handler, desc)` -> 在 `HANDLERS` 添加别名 -> `tests/test_webapi_end_to_end.py` 更新路由计数断言 -> `tests/test_<name>.py` 单元测试
4. **修改工具行为**：**必须同步更新** `tests/` 内测试用例
5. **不要修改** `data/workspaces/`、`data/temp/` 下的实际数据 - 这是用户/运行时数据
6. **提交前**必须保证：`ruff check .` 无 error，`pytest tests/` 全部 PASS
7. **新功能原则**：任何供 LLM 调用的能力都应作为 `tools/function_tools/` 下的独立工具实现，并附带测试；避免把逻辑塞进 `main.py`
8. **变更前**可参考 `docs/superpowers/specs/` 下的设计文档与 `docs/superpowers/plans/` 下的实施计划
9. **不要**修改 `_conf_schema.json` 的字段名而不迁移既有用户配置
10. **路径安全**：任何涉及用户输入路径的代码，先调用 `_path_safety` 校验，**不要**自己实现路径判断
11. **Web API 参数安全**：工作目录由 AstrBot 验证，管理员显式选择的 worktree 须由本体校验并映射项目子目录。禁止变更会话激活状态或回退到其他会话。
12. **配置拍平**：`_conf_schema.json` 是分组结构，`main.py._flatten_config()` 会把嵌套分组拍平为顶层键（如 `codegraph.codegraph_enabled` -> `codegraph_enabled`）。新增配置项时保持此约定
13. **版本号统一**：当前版本统一为 **v2.37.0**。发布时同步更新 `metadata.yaml` 的 `version` 字段、`main.py` 的 `@register` 版本、README 与本文档的当前版本，并在 `CHANGELOG.md` 补一条对应版本的记录（Dashboard 插件页的「更新日志」直接读该文件）

## codegraph init 语义 (2026-11-18, v2.35.1)

`/codegraph init` 与 `POST /spcode/codegraph-init` 共用 `CodegraphManager._init_or_uninit`，
**不是**“总是重建索引”：

- 目录内存在 `.codegraph/codegraph.db` → 执行 `codegraph sync`（增量，仅同步变更文件）。
- 不存在 → 执行 `codegraph init`（建库 + 首次全量索引）。
- 判据 `has_codegraph_index()`（`tools/codegraph/manager.py`）与 codegraph CLI 内部 `isInitialized()` 一致：光有 `.codegraph/` 目录不算。
- **为什么不能靠 `init` 更新**：codegraph 1.6 的 `init` 在已初始化目录上打印 `Already initialized` 并**以退出码 0 返回**，既不重建也不增量；`init --force` 只解除 home / 文件系统根保护，同样不重建。全量重建只有 `codegraph index`（插件未暴露）。
- 因此 `returncode == 0` 不能单独当作“索引已更新”的证据。成功文案由 `_INIT_DONE_PREFIX` / `_SYNC_DONE_PREFIX` 两个常量产生，`init_silent` 用它们反推 `mode` 并透传到 webapi 的 `data.mode`（`"init"` / `"sync"` / `null`）。
- 旧行为（`init` 报“已初始化” → `--force` 重试）已删除，改为 `sync` 兜底（覆盖预检与子进程之间的竞态、或 CLI 版本差异）。

## 原生工作区

工作区、当前目录、工作树、规范与写权限由同步升级的 AstrBot 管理。会话接口通过 tools/webapi/_chat_access.py 核对身份、路径和权限，再使用 request.require_chat_workspace() 返回的当前工作目录。Agent 工具通过 workspace_root_for_context 获取本次运行目录。不要在插件缓存会话绑定、添加第二套指令或动态写根。

## Web API 端点（供 Dashboard 消费）

Web 路由由 `tools/webapi/register_webapi_routes(plugin)` 在 `main.py.initialize()` 中注册，挂载前缀 `/spcode`。
工作台后端（文件、文档、Git、终端、btw）已迁入 AstrBot 内核，插件不再注册这些路由；
当前共 **7 条路由记录**（7 个唯一路径）：

| 端点 | 方法 | 用途 | 关键参数 |
|------|------|------|---------|
| `/spcode/codegraph-set` | POST | 静默切换 codegraph 默认项目 | body: `{umo, directory}` |
| `/spcode/codegraph-init` | POST | 静默初始化/更新 codegraph 索引 | body: `{umo, directory}` |
| `/spcode/operation-progress` | GET | 查询静默操作实时进度（Dashboard 轮询） | `umo`, `worktree?` |
| `/spcode/codegraph-status` | GET | codegraph MCP 运行状态 | - |
| `/spcode/vivado-status` | GET | vivado MCP 运行状态快照 | - |
| `/spcode/code-check` | POST | 对 repo 内单文件执行 code_check（ruff/cppcheck/clang-format） | body: `{path, linter?, fix?, umo, worktree?}` |
| `/spcode/code-format` | POST | 对 repo 内单文件执行 code_format（默认写回，check=true 预览） | body: `{path, check?, umo, worktree?}` |

已迁入内核的旧入口不再由插件注册，对应关系（与主仓库 `docs/zh/use/webui.md` 的「工作台接口入口迁移」一致）：

| 旧插件入口 | 当前核心入口 |
|------|------|
| `/spcode/file-browser`、`/spcode/file-binary`、`/spcode/file-search`、`/spcode/file-name-search` | `/api/v1/chat/file-browser`、`/api/v1/chat/file-binary`、`/api/v1/chat/file-search`、`/api/v1/chat/file-name-search` |
| `/spcode/file-write`、`/spcode/file-rename`、`/spcode/file-remove` | `/api/v1/chat/file-write`、`/api/v1/chat/file-rename`、`/api/v1/chat/file-remove` |
| `/spcode/file-remove/restore` | `/api/v1/chat/file-changes/restore-removed` |
| `/spcode/docs` | `/api/v1/chat/docs` |
| `/spcode/git-*` | `/api/v1/chat/git-*` |
| `/spcode/btw` | `/api/v1/chat/btw` |
| `/spcode/terminal/*` | `/api/v1/chat/terminal/*` |

> 完整的请求/返回字段与 ReasonCode 前端消费文档见 `docs/api/` 与 `docs/webapi_endpoints_report.md`。

### 统一响应 envelope

```json
{
  "success": true,
  "reason": null,
  "elapsed_ms": 42,
  "data": { /* 端点专有字段 */ }
}
```

失败时 `success=false` + `reason=<ReasonCode 字符串>`。

### ReasonCode 集中表（`tools/webapi/_helpers.py`）

| 类别 | 码 | 含义 |
|------|------|------|
| 通用前置 | `feature_disabled` / `no_project_loaded` / `worktree_invalid` | 工作目录 preflight 中止 |
| 通用前置 | `directory_missing` / `not_a_git_repo` / `git_unavailable` / `git_error` | 仓库上下文无效 |
| body 校验 | `invalid_body` / `invalid_files` / `invalid_all` | POST 输入结构错 |
| body 校验 | `invalid_message` / `empty_message`(legacy) / `message_too_long`(legacy) | message 校验失败 |
| 路径安全 | `path_unsafe` | 路径含 `..` / `.git/` / 绝对路径 / symlink |
| 业务结果 | `nothing_to_commit` / `nothing_staged`(legacy) | 无 staged 改动 |
| 业务结果 | `hook_rejected` / `pre_commit_hook_failed`(legacy) | pre-commit / commit-msg 失败 |
| 业务结果 | `identity_not_set` | user.email/name 未设 |
| 参数校验 | `invalid_param` | ref / max_files / content 等通用参数非法 |
| ref/仓库 | `empty_repository` / `ref_not_found` / `commit_too_large` | 空仓库 / ref 不存在 / 输出超上限（git-show/git-file） |
| file-search | `invalid_pattern` / `pattern_too_long` / `path_unsafe_filter` | pattern 非法 / >256 / path_filter 越界 |
| file-search | `search_timeout` / `search_unavailable` | 5s 超时 / python_ripgrep 库缺失或失败 |
| git-file/docs | `file_missing_at_ref` / `file_too_large` / `file_not_found` / `file_exists` | ref 下无此 path / blob 超 1MB / 目标不存在 / rename 目标已存在 |
| patch 输入 | `patch_empty` / `patch_too_large` / `patch_malformed` | patch_text 空 / 超 256 KB / 不是合法 unified diff（v2.16.0） |
| patch 路径 | `patch_unsafe_path` / `multi_file_patch` / `patch_file_mismatch` / `patch_binary` | patch 路径含 `..`/绝对/`.git/` / 多文件 / 文件不匹配 / binary（v2.16.0） |
| patch apply | `patch_check_failed` / `patch_apply_failed` | `git apply --check --reverse` 失败 / `git apply --reverse` 失败（v2.16.0） |
| MCP 状态 | `vivado_not_running` / `vivado_no_session` / `vivado_session_timeout` / `vivado_generic_error` / `vivado_executable_not_found` / `vivado_mcp_start_failed` / `vivado_already_running` / `vivado_session_not_found` | vivado MCP 运行状态 / 会话相关错误 (2026-07-23, PR-4) |
| git-merge (v2.22.0) | `merge_conflict` / `merge_already_up_to_date` / `unrelated_histories` | merge 冲突 / 已最新 / 不相关历史 |
| git-cherry-pick (v2.22.0) | `cherry_pick_conflict` / `cherry_pick_empty` | cherry-pick 冲突 / 空 commit |
| conflict lifecycle (v2.22.0) | `operation_in_progress` / `no_conflict_in_progress` / `file_not_conflicted` / `unresolved_conflicts_remain` | 冲突生命周期管理 |

### 写端点共享约束

**code-format（唯一的文件写入端点）**：
- 共享前置校验 `_git_endpoint_preflight`（核对本体工作目录、目录可用性和 Git 仓库）
- 文件路径必须经过 4 步防御（`_validate_repo_relative_file`）：含 `..` / 绝对路径 / `.git/` 段 / symlink 越界 -> `path_unsafe` 直接拒绝
- `check=true` 为预览（dry-run，只返回 diff），`check=false` 才写回
- body 校验统一 `invalid_body` / `invalid_param`

**code-check（只读端点）**：
- 共享同一套 preflight 与路径防御
- `linter` 仅接受 `auto` / `ruff` / `clang-format` / `cppcheck`
- `fix=true` 表示 `ruff check --fix`，仅 Python 文件有效

### 关键不变量

- **code-check / code-format**：路径必须落在本人会话解析出的工作区内，越界一律 `path_unsafe`
- **code-format**：`check=true` 永不写盘，必须由用户确认后再以 `check=false` 写回
- **codegraph-set / codegraph-init**：同一 `umo` 同时只允许一个静默操作，进行中返回 `operation_in_progress`
### 相关测试

- `tests/test_code_check_api.py` - code-check 端点单元测试
- `tests/test_code_format_api.py` - code-format 端点单元测试
- `tests/test_code_tools_webapi_helpers.py` - 两个端点共用的目标解析封装
- `tests/test_operation_progress_endpoint.py` - operation-progress 端点单元测试
- `tests/test_codegraph_status.py` / `test_codegraph_set_endpoint.py` / `test_codegraph_init_endpoint.py` - codegraph 端点单元测试
- `tests/test_vivado_status_endpoint.py` - vivado-status 端点单元测试
- `tests/test_webapi_end_to_end.py` - 路由表 + `_wrap` + `register_webapi_routes` smoke
- `tests/test_reason_code.py` - ReasonCode literal 定义校验
## 设计依据文档索引

- `docs/superpowers/specs/2026-06-18-git-worktree-switcher-design.md` - worktree 防御链
- `docs/superpowers/specs/2026-06-23-git-stage-untage-commit-log-design.md` - git workflow 4 端点
- `docs/superpowers/specs/2026-06-23-main-py-refactor-design.md` - main.py PR-0~PR-7 拆分
- `docs/superpowers/specs/2026-06-23-webapi-extraction-design.md` - webapi 提取
- `docs/superpowers/specs/2026-06-26-git-worktree-management-design.md` - v2.14.0 worktree management 4 端点
- `docs/superpowers/specs/2026-07-06-file-discard-hunk-design.md` - v2.16.0 file-discard-hunk
- `docs/superpowers/specs/2026-07-11-document-manager-backend-design.md` - spec B docs/git-file
- `docs/superpowers/specs/2026-07-15-git-init-branch-revert-design.md` - v2.17.0 git-init/branch/revert
- `docs/superpowers/specs/2026-07-16-git-init-force-design.md` - v2.17.1 git-init force 标志
- `docs/superpowers/specs/2026-09-08-git-log-tags-and-filters-design.md` - v2.26.0 git-log tags + 过滤器
- `docs/superpowers/specs/2026-09-09-git-reset-design.md` - v2.27.0 git-reset 重置当前分支
- `docs/superpowers/specs/2026-09-09-todo-subagent-isolation-design.md` - v2.28.0 todo 工具 subagent 隔离（per-agent scope + TTL 清理）
- `docs/superpowers/specs/2026-09-12-code-format-clang-native-config-design.md` - code_format/code_check clang-format 原生配置集（column_limit/tab_width/use_tab/break_before_braces/pointer_alignment）

## pytest 速查

```bash
pytest tests/                                # 全部
pytest tests/test_<module>.py                # 单文件
pytest tests/test_<module>.py::test_<name>   # 单用例（函数）
pytest tests/test_<module>.py::Cls::test_<m> # 单用例（类方法）
pytest tests/ -k "<keyword>"                 # 按关键字
pytest tests/ -v -x                          # 详细 + 遇错即停
pytest tests/ -s                             # 显示 print/logging
pytest tests/ --cov=tools                    # 覆盖率
```

---

> Author: elecvoid243 · 本文档同步至 v2.37.0 (2026-12-18)
