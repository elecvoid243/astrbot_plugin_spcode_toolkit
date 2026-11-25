"""CodeFormatTool — 源代码自动格式化(Python/C·C++/Java/JS·TS/C#)。

v2.14 (2026-06-25) 引入。
v2.14.1 (2026-06-25) 简化 LLM 暴露面:
  - 移除 formatter 参数:后缀名自动路由(.py → ruff, 其他 → clang-format)
  - 移除 style/indent 参数:从插件配置注入(``code_format.default_style`` /
    ``code_format.default_indent``),LLM 不再关心风格细节
2026-08-14: astyle → clang-format 迁移(format/check 同源,
  项目内 .clang-format 文件优先,配置作 fallback-style)。

仿照 file_remove.custom_blacklist 模式:FunctionTool 实例属性
``default_style`` / ``default_indent`` / ``default_options`` 由 main.py
在初始化时从 _config 注入(``default_options`` 为 clang-format 原生选项集:
column_limit / tab_width / use_tab / break_before_braces / pointer_alignment,
2026-09-12 引入,Spec: docs/superpowers/specs/2026-09-12-code-format-clang-native-config-design.md)。

- Python: ruff format
- C/C++/Java/JS/TS/C#: clang-format(通过 stdin/stdout 二进制管道调用)

Author: elecvoid243, 2026-06-25; clang-format 迁移 2026-08-14
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from astrbot.api import FunctionTool
from astrbot.core.agent.run_context import ContextWrapper
from astrbot.core.agent.tool import ToolExecResult
from astrbot.core.astr_agent_context import AstrAgentContext

from .._helpers import err_json, run_sync
from .._path_safety import is_path_safe
from ._common import record_and_run

logger = logging.getLogger(__name__)


@dataclass
class CodeFormatTool(FunctionTool):
    name: str = "code_format"
    description: str = (
        "Auto-format a source file in-place. With directory formatting enabled "
        "in plugin settings, format supported source files recursively. "
        "Set check=true for dry-run (detect changes without writing files). "
        "Supported extensions: .py (ruff format); "
        ".c/.cpp/.h/.hpp/.cc/.cxx/.hxx/.hh/.java/.js/.jsx/.mjs/.cjs/.cs "
        "(clang-format). Directory batches skip unsupported extensions. "
        "IMPORTANT: `filepath` MUST be an absolute path (e.g. "
        "`F:/repo/src/main.py`); relative paths are resolved against the "
        "AstrBot root directory, NOT the agent workspace, and will likely "
        "fail with 'file not found'."
    )
    parameters: dict = field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "filepath": {
                    "type": "string",
                    "description": (
                        "ABSOLUTE path of the source file or, when enabled, "
                        "a source directory (MUST be absolute, "
                        "e.g. `F:/repo/src/main.py`). Relative paths are "
                        "resolved against the AstrBot root directory, not the "
                        "agent workspace, and will likely fail. "
                        "Extension determines the formatter "
                        "(.py → ruff; other supported extensions → clang-format)."
                    ),
                },
                "check": {
                    "type": "boolean",
                    "description": (
                        "Dry-run: detect changes WITHOUT writing any files. "
                        "Returns changed=true if formatting would modify any file."
                    ),
                    "default": False,
                },
            },
            "required": ["filepath"],
        }
    )

    default_style: str = "llvm"
    default_indent: int = 4
    # clang-format 原生选项集(插件配置键),main.py 从 code_format 配置组注入
    default_options: dict = field(default_factory=dict)
    directory_enabled: bool = False

    async def call(
        self,
        context: ContextWrapper[AstrAgentContext],
        filepath: str,
        check: bool = False,
        **kwargs,
    ) -> ToolExecResult:
        from astrbot.core.tools import fs_access

        from .. import code_format

        try:
            target = Path(filepath)
            is_directory = await run_sync(target.is_dir)
        except (OSError, TypeError, ValueError) as exc:
            return err_json(f"无法检查路径: {exc}")
        if is_directory:
            if not self.directory_enabled:
                return err_json(
                    "目录批量格式化未启用，请开启 code_format_directory_enabled"
                )
            if not target.is_absolute():
                return err_json("目录批量格式化需要绝对路径")
            try:
                target = await run_sync(target.resolve, strict=True)
            except (OSError, RuntimeError, ValueError) as exc:
                return err_json(f"无法解析目录: {exc}")
            safe, reason = is_path_safe(target)
            if not safe:
                return err_json(reason)
            filepath = str(target)

        if not check:
            # Descendants inherit the directory's write scope. The worker only
            # formats files whose resolved paths stay under the checked root.
            try:
                await fs_access.assert_writable(filepath, context)
            except PermissionError as exc:
                return f"Error: {exc}"
        if is_directory:
            logger.info("[code_format] 批量格式化目录 %s (check=%s)", filepath, check)
        # LLM 不再传 formatter/style/indent/options,全部从实例属性读
        return await record_and_run(
            self.name,
            code_format.format,
            filepath,
            "auto",
            check=check,
            style=self.default_style,
            indent=self.default_indent,
            options=dict(self.default_options or {}),
            allow_directory=is_directory,
            err_prefix="code_format",
        )
