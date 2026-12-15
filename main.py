"""
astrbot_plugin_spcode_toolkit — spcode 精简开发工具箱

为 LLM Agent 提供 7 个核心开发工具：
  - code_check（Python / C·C++ 语法+风格合并检查）
  - code_format（源代码自动格式化，写工具）
  - codegraph（语义索引 + 调用链追踪）
  - es_search（文件名极速搜索）
  - file_remove（沙箱化删除）
  - file_compare（文件差异比较）
  - todo_list（LLM 自我管理）

参考自 Irmia DevKit 大幅精简。
"""

from __future__ import annotations

import asyncio
import json
import os

from astrbot.api import logger, star
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.provider import LLMResponse, ProviderRequest
from astrbot.api.star import (  # noqa: F401  (re-export for test compat: tests/test_todo_list.py uses main_mod.StarTools)
    StarTools,
    register,
)

# 业务子系统 import — 详见 docs/superpowers/specs/2026-06-23-main-py-refactor-design.md
# main.py 在 PR-0~PR-7 拆分后只保留插件入口职责; 业务逻辑全部下沉到 tools/* 子包。
from .tools._config_filter import ALL_TOOL_NAMES, filter_enabled_tools
from .tools._external_tools import merge_external_tool_defaults
from .tools._guidance_text import (
    CODE_CHECK_GUIDANCE,
    CODE_CHECK_GUIDANCE_MARKER,
    CODE_CRAP_GUIDANCE,
    CODE_CRAP_GUIDANCE_MARKER,
    CODE_FORMAT_GUIDANCE,
    CODE_FORMAT_GUIDANCE_MARKER,
    FILE_REMOVE_GUIDANCE,
    FILE_REMOVE_GUIDANCE_MARKER,
    PROJECT_CODEGRAPH_GUIDANCE,
    PROJECT_GUIDANCE_MARKER,
    TODO_GUIDANCE,
    TODO_GUIDANCE_MARKER,
)
from .tools.codegraph import (
    CodegraphManager,
    bootstrap_mcp,
    shutdown_mcp,
)
from .tools.codegraph import state as _codegraph_state

# re-export FunctionTool 类供 tests/test_*.py 旧用法 (main_mod.TodoCreateTool 等)
# v2.35 (PR-merge-todo): 6 个 todo 工具合并为 todo_manage
from .tools.function_tools import (  # noqa: F401  (re-export for test compat)
    ALL_TOOL_CLASSES,
    CodeCheckTool,
    CodeCrapTool,  # code_crap (2026-08-30)
    CodeFormatTool,  # v2.14
    EsSearchTool,
    FileDiffTool,
    FileRemoveTool,
    TodoManageTool,
)
from .tools.function_tools.todo_base import _TodoToolBase
from .tools.llm_inject import inject_guidance
from .tools.operation_progress import begin as _progress_begin
from .tools.operation_progress import finish as _progress_finish
from .tools.assistant_comments import (
    GUIDANCE as ASSISTANT_COMMENTS_GUIDANCE,
    GUIDANCE_MARKER as ASSISTANT_COMMENTS_MARKER,
    collect_assistant_comments,
)
from .tools.security import check_is_admin
from .tools.vivado import VivadoSubsystem, check_vivado_available
from .tools.webapi import register_webapi_routes
from .tools.webapi.git_diff import _GIT_DIFF_ENCODING

_DEFAULT_CONFIG = {
    "es_path": "",  # Everything es.exe 路径（空值由 AstrBot 内置 external_tools 默认路径填充）
    "git_path": "",  # git 可执行文件绝对路径;留空走系统 PATH
    "cppcheck_path": "",  # 兼容历史配置；cppcheck 固定由独立运行包提供
    "cppcheck_shortcircuit": "error",  # cppcheck 短路策略：error/warning/never（仅 auto 模式生效）
    "cppcheck_enable": [],  # cppcheck 启用的额外检查类目（空=只报 error）:warning/style/performance/portability
    "codegraph_enabled": True,  # 是否启用 codegraph MCP 集成
    "codegraph_install_dir": "",  # 优先使用配置目录,再查 tc_memory standalone 和 external_tools
    "codegraph_project": "",  # codegraph daemon 默认操作的工程根目录
    "allowed_ids": "",  # 逗号分隔额外允许的用户 ID
    "enabled_tools": [],  # 启用的工具名列表；空 = 全部禁用（安全默认）
    "file_remove_blacklist": [],  # file_remove 用户自定义黑名单：绝对路径前缀列表
    # v2.14.1: code_format 配置(从 code_format 分组拍平;LLM 不可见,
    # 注入到 CodeFormatTool 实例属性 default_style / default_indent)
    "default_style": "llvm",  # clang-format 默认风格(兼容 legacy astyle 风格名)
    "default_indent": 4,  # clang-format 默认缩进空格数
    "code_format_directory_enabled": False,
    # 2026-09-12: clang-format 原生选项集(键见 tools/code_format.py
    # CLANG_FORMAT_OPTION_SPEC;fallback 场景,项目内 .clang-format 文件优先)
    "column_limit": 80,  # ColumnLimit:单行最大列数(0 = 不限制)
    "tab_width": 8,  # TabWidth:Tab 字符等效空格数
    "use_tab": False,  # UseTab:缩进用 Tab(false=Never,true=Always)
    "break_before_braces": "attach",  # BreakBeforeBraces:花括号换行风格
    "pointer_alignment": "right",  # PointerAlignment:指针/引用贴靠方向
    "max_crap": 30,  # code_crap CRAP 告警阈值(risk 分档与 proposal 用)
}


_PLUGINS_TOOLS = [cls() for cls in ALL_TOOL_CLASSES]

# Task 5 (2026-10-05) 优雅降级 shim 状态:True = 运行时核心已提供内置
# ``astrbot_file_remove``,插件跳过自身同名工具注册。在 __init__ 探测后赋值,
# 模块级默认 False(旧核心回退 = 照常注册)。详见
# docs/superpowers/specs/2026-10-04-file-remove-core-integration-design.md §4.1。
_CORE_PROVIDES_FILE_REMOVE = False


@register(
    "astrbot_plugin_spcode_toolkit",
    "elecvoid243",
    ("spcode 开发工具箱 — 提供实用开发工具, 部分实现基于Irmia DevKit插件。"),
    "v2.36.0",
)
class SPCodeToolkit(star.Star):
    def __init__(self, context: star.Context, config: dict = None) -> None:
        super().__init__(context)
        self.context = context

        # 合并配置(拍平嵌套分组,详见 _flatten_config)
        _config = merge_external_tool_defaults(_DEFAULT_CONFIG)
        if config:
            config = self._flatten_config(config)
            for k, v in config.items():
                if v not in (None, "", []):
                    _config[k] = v
        self._config = _config

        # 注入环境变量供子模块读取
        if _config.get("es_path"):
            os.environ["ES_PATH"] = _config["es_path"]
        if _config.get("cppcheck_path"):
            os.environ["CPPCHECK_PATH"] = _config["cppcheck_path"]
        os.environ["CPPCHECK_SHORTCIRCUIT"] = _config.get(
            "cppcheck_shortcircuit", "all"
        )
        # clang-format 风格配置注入环境变量,供 tools/code_check.py 的
        # 格式检查路径读取(code_format 走 FunctionTool 实例属性,见下方注入)
        os.environ["CLANG_FORMAT_STYLE"] = str(_config.get("default_style") or "llvm")
        os.environ["CLANG_FORMAT_INDENT"] = str(_config.get("default_indent") or 4)
        self._clang_format_opts = {
            "column_limit": _config.get("column_limit", 80),
            "tab_width": _config.get("tab_width", 8),
            "use_tab": bool(_config.get("use_tab", False)),
            "break_before_braces": str(_config.get("break_before_braces") or "attach"),
            "pointer_alignment": str(_config.get("pointer_alignment") or "right"),
        }
        os.environ["CLANG_FORMAT_OPTIONS"] = json.dumps(self._clang_format_opts)

        # 子系统管理器句柄 — 详见 tools/*/ 子包
        self.codegraph = CodegraphManager(self)
        self._vivado = VivadoSubsystem(plugin=self)
        # 根据 enabled_tools 配置过滤实际注册的工具
        enabled_names, unknown = filter_enabled_tools(
            ALL_TOOL_NAMES,
            _config.get("enabled_tools") or [],
        )
        if unknown:
            logger.warning(
                f"enabled_tools 中包含未识别的工具名: {sorted(unknown)}，已忽略"
            )
        tools_to_register = [t for t in _PLUGINS_TOOLS if t.name in enabled_names]

        # Task 5 (2026-10-05): 优雅降级 shim — 核心已提供同名内置
        # ``astrbot_file_remove`` 时插件让位,不重复注册。旧核心无
        # ``astrbot.core.tools.registry``(ImportError)视为"未提供",维持现状
        # 注册,能力不丢。详见 spec §4.1。
        global _CORE_PROVIDES_FILE_REMOVE
        try:
            from astrbot.core.tools.registry import get_builtin_tool_class

            _CORE_PROVIDES_FILE_REMOVE = (
                get_builtin_tool_class("astrbot_file_remove") is not None
            )
        except ImportError:  # 旧核心无 registry → 视为未提供
            _CORE_PROVIDES_FILE_REMOVE = False

        if _CORE_PROVIDES_FILE_REMOVE:
            tools_to_register = [
                t for t in tools_to_register if not isinstance(t, FileRemoveTool)
            ]
            logger.info("[file_remove] 核心已提供内置 astrbot_file_remove，插件让位")

        # file_remove_blacklist 注入(必须在 enabled_tools 过滤之后)
        for t in tools_to_register:
            if isinstance(t, FileRemoveTool):
                t.custom_blacklist = list(_config.get("file_remove_blacklist") or [])
            # v2.14.1: code_format 的 default_style/default_indent 注入(LLM 不可见,
            # 走实例属性。_conf_schema.json 的 code_format 分组已定义默认值;
            # _flatten_config 会把 code_format.{default_style, default_indent}
            # 拍平为顶层的 default_style / default_indent,与其他 flat key 风格一致。
            # 缺失时用 dataclass 默认("llvm" / 4)。2026-09-12 起同时注入
            # clang-format 原生选项集 default_options。)
            elif isinstance(t, CodeFormatTool):
                t.directory_enabled = (
                    _config.get("code_format_directory_enabled") is True
                )
                t.default_style = str(_config.get("default_style") or "llvm")
                try:
                    t.default_indent = int(_config.get("default_indent") or 4)
                except (TypeError, ValueError):
                    t.default_indent = 4
                t.default_options = dict(self._clang_format_opts)
            elif isinstance(t, CodeCrapTool):
                # code_crap 的 CRAP 告警阈值注入(LLM 不可见,走实例属性;
                # 调用参数 max_crap 显式传值时可覆盖)
                try:
                    t.max_crap_threshold = float(_config.get("max_crap") or 30)
                except (TypeError, ValueError):
                    t.max_crap_threshold = 30.0
            elif isinstance(t, _TodoToolBase):
                # v2.28.0: todo subagent 隔离 + TTL 清理配置注入(LLM 不可见,
                # 走实例属性;缺失时用基类默认值 True / 30)。
                iso = _config.get("todo_subagent_isolation")
                t.subagent_isolation = True if iso is None else bool(iso)
                raw_ttl = _config.get("todo_subagent_ttl_days")
                try:
                    t.subagent_ttl_days = 30 if raw_ttl is None else int(raw_ttl)
                except (TypeError, ValueError):
                    t.subagent_ttl_days = 30

        # 注册过滤后的工具
        self._tool_names = {t.name for t in tools_to_register}
        context.add_llm_tools(*tools_to_register)
        if tools_to_register:
            logger.info(
                f"spcode_toolkit ready — {len(tools_to_register)} tools registered: "
                f"{sorted(t.name for t in tools_to_register)}"
            )
        else:
            logger.warning(
                "spcode_toolkit ready — 0 tools registered (enabled_tools 为空)。"
                "请在 WebUI 配置页勾选要启用的工具后重启 AstrBot。"
            )

        # 异步启动 codegraph MCP(task 登记到 tools.codegraph.state)
        if _config.get("codegraph_enabled", True):
            _codegraph_state.set_task(asyncio.create_task(bootstrap_mcp(self)))

        # 异步启动 vivado MCP(PR-2 2026-07-23, task 登记到 tools.vivado.state)
        from .tools.vivado import state as _vivado_state_module

        if _config.get("vivado_enabled", True):
            _vivado_state_module.get_state().set_task(
                asyncio.create_task(self._vivado.bootstrap())
            )

        # git 可用性探测(失败仅记 WARNING,不阻塞插件加载)
        try:
            import subprocess as _sp
            import sys as _sys

            # pythonw.exe 启动下抑制 cmd 黑窗;非 Windows 上为 {}
            # CREATE_NO_WINDOW 仅 win32 有定义(由 subprocess 模块按平台条件导出)。
            _NO_WINDOW: dict = (
                {"creationflags": _sp.CREATE_NO_WINDOW}
                if _sys.platform == "win32"
                else {}
            )

            _git_probe = _sp.run(
                [self._git_binary(), "--version"],
                capture_output=True,
                text=True,
                timeout=5,
                encoding=_GIT_DIFF_ENCODING,
                errors="replace",
                **_NO_WINDOW,
            )
            if _git_probe.returncode == 0:
                _first_line = (
                    (_git_probe.stdout or "").splitlines()[0]
                    if _git_probe.stdout
                    else "unknown"
                )
                logger.info(f"[git-diff] detected: {_first_line}")
            else:
                logger.warning(
                    f"[git-diff] git 探测失败(returncode={_git_probe.returncode}, "
                    f"stderr={(_git_probe.stderr or '').strip()!r})"
                    " — /spcode/git-diff 端点将不可用。"
                    " 请安装 git 或在插件配置中设置 git_path。"
                )
        except FileNotFoundError:
            logger.warning(
                "[git-diff] git 未安装或不在 PATH 中"
                " — /spcode/git-diff 端点将不可用。"
                " 请安装 git 或在插件配置中设置 git_path。"
            )
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning(f"[git-diff] 启动期探测异常: {exc!s}")

        # 注:v2.15.0 (2026-07-02) 起 /spcode/file-search 端点改用
        # ``python_ripgrep.search``(AstrBot 自带依赖,见
        # ``astrbot/core/computer/booters/local.py:13``),无需再做 ripgrep
        # 启动期探测。原先这里的 ``_rg_available`` / ``_rg_path`` 探测块与
        # ``_conf_schema.json`` 的 ``search.rg_path`` 字段均已删除。

    async def initialize(self) -> None:
        """插件激活(AstrBot 框架在 __init__ 后调用)。"""
        self._webapi_active = True
        register_webapi_routes(self)

        # 构造 terminal 会话管理器并写入 tools.terminal.runtime 模块级单例
        from .tools.terminal import runtime as _terminal_runtime
        from .tools.terminal.component import TerminalSessionManager

        _terminal_runtime.component = TerminalSessionManager()
        logger.info("[terminal] manager initialized")

    @staticmethod
    def _flatten_config(config: dict) -> dict:
        """拍平嵌套分组: {"codegraph": {"install_dir": "..."}} → {"codegraph_install_dir": "..."}。"""
        flat: dict = {}
        for key, value in config.items():
            if isinstance(value, dict):
                flat.update(value)
            else:
                flat[key] = value
        return flat

    def _git_binary(self) -> str:
        """解析 git 二进制路径(优先级: 配置 git_path > 默认 "git")。"""
        raw = self._config.get("git_path") or "git"
        return raw.strip() or "git"

    @filter.command_group("codegraph", alias={"cg"})
    def codegraph(self):
        """codegraph 项目管理指令组。"""
        pass

    @codegraph.command("init")
    async def codegraph_init(self, event, directory: str):
        """/codegraph init <directory>(委托给 ``CodegraphManager.init``)。"""
        async for msg in self.codegraph.init(event, directory):
            yield msg

    @codegraph.command("uninit")
    async def codegraph_uninit(self, event, directory: str):
        """/codegraph uninit <directory>(委托给 ``CodegraphManager.uninit``)。"""
        async for msg in self.codegraph.uninit(event, directory):
            yield msg

    @codegraph.command("set")
    async def codegraph_set(self, event, directory: str):
        """/codegraph set <directory>(委托给 ``CodegraphManager.set_project``)。

        v2.24.2 (2026-08-15): 包装 operation-progress(operation=
        "codegraph_set"),使 chat 命令触发的 MCP 重启也能被 dashboard 的
        进度轮询感知(SpcodeProjectIndicator 状态气泡"正在重启 codegraph")。
        - 若同 umo 已有 running 操作(begin 返回 False)则跳过,避免覆盖;
        - finish 的 ok/reason 按 yield 消息判定(与 set_project_silent 的
          ❌ 前缀约定一致)。
        """
        umo = event.unified_msg_origin
        began = _progress_begin(umo, "codegraph_set")
        messages: list[str] = []
        try:
            async for msg in self.codegraph.set_project(event, directory):
                messages.append(str(msg))
                yield msg
        finally:
            if began:
                ok = not any(m.startswith("❌") for m in messages)
                reason = None
                if not ok:
                    reason = (
                        "path_invalid"
                        if messages and messages[0].startswith("❌")
                        else "mcp_restart_failed"
                    )
                _progress_finish(umo, ok=ok, reason=reason)

    @filter.command_group("vivado")
    def vivado(self):
        """vivado 会话管理指令组。"""
        pass

    @staticmethod
    def _vivado_check(plugin: SPCodeToolkit) -> tuple[bool, str | None]:
        """/vivado 子命令统一前置检查 (PR 2026-07-24)。

        三个条件全满足返回 (True, None); 任一不满足返回 (False, 错误消息)。
        handler 拿到结果后 if not ok: yield msg; return。

        抽到独立方法避免 4 个 handler 内联重复。
        用 @staticmethod 因为不需要访问 self 任何状态 (只读 plugin 的 _config 和 context)。
        """
        ok, reason = check_vivado_available(plugin)
        if ok:
            return True, None
        messages = {
            "disabled": (
                "❌ vivado 功能已被禁用 (vivado_enabled=false)。\n"
                "   请在插件配置中启用后重启 AstrBot。"
            ),
            "not_installed": (
                "❌ vivado_mcp 未安装, /vivado 命令不可用。\n"
                "   请在插件目录运行 `python scripts/install_vivado_mcp.py` 后重启 AstrBot。"
            ),
            "not_running": (
                "❌ vivado MCP 未运行, /vivado 命令不可用。\n"
                "   请检查 AstrBot 日志中 [vivado] bootstrap 相关错误。"
            ),
        }
        return False, messages[reason]

    @vivado.command("status")
    async def vivado_status(self, event):
        """/vivado status - 列出活跃 vivado sessions。"""
        ok, msg = self._vivado_check(self)
        if not ok:
            yield event.plain_result(msg)
            return
        async for msg in self._vivado.cmd_status(event):
            yield msg

    @vivado.command("start")
    async def vivado_start(self, event, name: str = "default"):
        """/vivado start [name] - 引导启动 vivado session（默认 name=default）。"""
        ok, msg = self._vivado_check(self)
        if not ok:
            yield event.plain_result(msg)
            return
        async for msg in self._vivado.cmd_start(event, name):
            yield msg

    @vivado.command("stop")
    async def vivado_stop(self, event, name: str):
        """/vivado stop <name> - 引导停止指定 vivado session。"""
        ok, msg = self._vivado_check(self)
        if not ok:
            yield event.plain_result(msg)
            return
        async for msg in self._vivado.cmd_stop(event, name):
            yield msg

    @vivado.command("path")
    async def vivado_path(self, event):
        """/vivado path - 显示当前 VIVADO_PATH。"""
        ok, msg = self._vivado_check(self)
        if not ok:
            yield event.plain_result(msg)
            return
        async for msg in self._vivado.cmd_path(event):
            yield msg

    async def terminate(self) -> None:
        """Star 框架在插件卸载/重载时调用。"""
        # Registered callbacks can outlive the plugin instance's active lifecycle.
        self._webapi_active = False

        # 停 terminal 管理器:终止所有残留终端进程
        from .tools.terminal import runtime as _terminal_runtime

        if _terminal_runtime.component is not None:
            try:
                logger.info("[terminal] terminating manager...")
                await _terminal_runtime.component.shutdown_sessions()
            except Exception as e:  # pragma: no cover — 防御性
                logger.warning("[terminal] shutdown error: %s", e)
            finally:
                _terminal_runtime.component = None

        # vivado shutdown (PR-2 2026-07-23, before codegraph)
        await self._vivado.shutdown()

        # 取消 codegraph MCP task + 停 MCP(详见 tools/codegraph.shutdown_mcp)
        await shutdown_mcp(self)

    @filter.on_llm_request()
    async def _review_guidance(
        self, event: AstrMessageEvent, req: ProviderRequest
    ) -> None:
        """Anchor review comments to the directory selected for this run.

        Args:
            event: Current platform event with the host's immutable selection.
            req: Model request receiving the review instructions.
        """
        from astrbot.core.workspace import RunWorkspace

        selected = getattr(event, "run_workspace", None)
        if not isinstance(selected, RunWorkspace):
            return
        if callable(getattr(event, "stage_assistant_file_comments", None)):
            event.set_extra("_spcode_assistant_comment_root", str(selected.cwd))
            inject_guidance(req, ASSISTANT_COMMENTS_GUIDANCE, ASSISTANT_COMMENTS_MARKER)
        if self._config.get(
            "codegraph_enabled", True
        ) and _codegraph_state.get_active_project_path() == str(selected.cwd):
            inject_guidance(req, PROJECT_CODEGRAPH_GUIDANCE, PROJECT_GUIDANCE_MARKER)

    @filter.on_llm_response()
    async def _collect_assistant_file_comments(
        self, event: AstrMessageEvent, response: LLMResponse | None
    ) -> None:
        """Attach verified source locations to the completed WebChat reply.

        Args:
            event: Current platform event with its request-time worktree.
            response: Final model response, if the run produced one.
        """
        root = event.get_extra("_spcode_assistant_comment_root")
        stage_comments = getattr(event, "stage_assistant_file_comments", None)
        if (
            not root
            or not callable(stage_comments)
            or response is None
            or response.role != "assistant"
        ):
            return
        if "::code-comment{" not in response.completion_text:
            return
        comments = await asyncio.to_thread(
            collect_assistant_comments, response.completion_text, root
        )
        if comments:
            stage_comments(comments)

    @filter.on_llm_request()
    async def _file_remove_inject_guidance(
        self, event: AstrMessageEvent, req: ProviderRequest
    ):
        """astrbot_file_remove 启用时,把"优先使用 file_remove"指引注入到 system_prompt 末尾。"""
        if not (
            "astrbot_file_remove" in self._tool_names
            or "astrbot_file_remove_tool" in self._tool_names
        ):
            return
        if inject_guidance(req, FILE_REMOVE_GUIDANCE, FILE_REMOVE_GUIDANCE_MARKER):
            logger.debug("[file_remove] 已向 system_prompt 注入优先使用指引")

    @filter.on_llm_request()
    async def _todo_inject_guidance(
        self, event: AstrMessageEvent, req: ProviderRequest
    ):
        """任一 todo_* 工具启用时,把"及时更新 todo 列表"约束注入到 system_prompt 末尾。

        - 触发条件:任一 todo_* 工具在 self._tool_names 中
        - 注入位置:req.system_prompt 末尾
        - 防重复:由 inject_guidance 的 marker 机制保证

        """
        _TODO_TOOL_NAMES = ("todo_manage",)
        if not any(name in self._tool_names for name in _TODO_TOOL_NAMES):
            return
        if inject_guidance(req, TODO_GUIDANCE, TODO_GUIDANCE_MARKER):
            logger.debug("[todo] 已向 system_prompt 注入及时更新约束")

    @filter.on_llm_request()
    async def _code_check_inject_guidance(
        self, event: AstrMessageEvent, req: ProviderRequest
    ):
        """code_check 工具启用时,把"优先使用 code_check"指引注入到 system_prompt 末尾。

        - 触发条件:code_check 在 self._tool_names 中(独立 gate)
        - 注入位置:req.system_prompt 末尾
        - 防重复:由 inject_guidance 的 marker 机制保证
        """
        if "code_check" not in self._tool_names:
            return
        if inject_guidance(req, CODE_CHECK_GUIDANCE, CODE_CHECK_GUIDANCE_MARKER):
            logger.debug("[code_check] 已向 system_prompt 注入优先使用指引")

    @filter.on_llm_request()
    async def _code_format_inject_guidance(
        self, event: AstrMessageEvent, req: ProviderRequest
    ):
        """code_format 工具启用时,把"优先使用 code_format"指引注入到 system_prompt 末尾。

        - 触发条件:code_format 在 self._tool_names 中(独立 gate)
        - 注入位置:req.system_prompt 末尾
        - 防重复:由 inject_guidance 的 marker 机制保证
        """
        if "code_format" not in self._tool_names:
            return
        if inject_guidance(req, CODE_FORMAT_GUIDANCE, CODE_FORMAT_GUIDANCE_MARKER):
            logger.debug("[code_format] 已向 system_prompt 注入优先使用指引")

    @filter.on_llm_request()
    async def _code_crap_inject_guidance(
        self, event: AstrMessageEvent, req: ProviderRequest
    ):
        """code_crap 工具启用时,把"优先使用 code_crap"指引注入到 system_prompt 末尾。

        - 触发条件:code_crap 在 self._tool_names 中(独立 gate)
        - 注入位置:req.system_prompt 末尾
        - 防重复:由 inject_guidance 的 marker 机制保证
        """
        if "code_crap" not in self._tool_names:
            return
        if inject_guidance(req, CODE_CRAP_GUIDANCE, CODE_CRAP_GUIDANCE_MARKER):
            logger.debug("[code_crap] 已向 system_prompt 注入优先使用指引")

    @filter.on_llm_request()
    async def _vivado_inject(self, event, req: ProviderRequest):
        """向 system_prompt 注入 vivado-mcp 工具使用说明。"""
        await self._vivado.on_llm_request(event, req)

    @filter.on_llm_request()
    async def _auth_guard(self, event, req: ProviderRequest):
        """L1 鉴权:非管理员从工具列表中移除本插件工具。"""
        if not req.func_tool:
            return
        if check_is_admin(event):
            return
        # 管理员可见全部；非管理员 → 全部隐藏（spcode_toolkit 是管理员工具集）
        kept = []
        removed = []
        admin_only_mcp_servers = set(self._config.get("admin_only_mcp_servers") or [])
        for tool in req.func_tool.tools:
            if tool.name in self._tool_names:
                removed.append(tool.name)
                continue
            # PR-4 2026-07-23: mcp_<X>__* 工具, 当 X 在 admin_only_mcp_servers 列表时也隐藏
            if tool.name.startswith("mcp_"):
                rest = tool.name[4:]
                if "__" in rest:
                    server = rest.split("__", 1)[0]
                    if server in admin_only_mcp_servers:
                        removed.append(tool.name)
                        continue
            kept.append(tool)
        if removed:
            try:
                from astrbot.core.agent.tool import ToolSet

                new_set = ToolSet()
                for tool in kept:
                    new_set.add_tool(tool)
                req.func_tool = new_set
            except Exception as exc:
                logger.warning(f"spcode_toolkit 鉴权失败: {exc}")

    # ── file-browser 端点(v3.2) — 入口路由在 initialize() 中注册 ──
