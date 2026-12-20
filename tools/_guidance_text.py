"""LLM system_prompt 注入文本常量(从 main.py 提取)。

设计:marker + 完整文本配对。
- marker 用于防重复注入检测(同一请求多次走钩子时)
- 完整文本是注入到 system_prompt 末尾的引导

历史:
    v2.7 由 main.py 第 152-173 行内部定义,本文件是 PR-1 提取的迁移目标。
"""

from __future__ import annotations

PROJECT_GUIDANCE_MARKER: str = "# Use Codegraph"

# v2.24.1 (2026-08-15): codegraph >= 1.5 默认仅暴露 codegraph_explore 一个工具
# (官方有意裁剪, tools.ts DEFAULT_MCP_TOOLS = {'explore'}),故指引从 codegraph_*
# 泛称收紧为 codegraph_explore,避免 LLM 尝试调用不可见的 codegraph_node/status 等。
# 2026-08-15: 第二条改为"永远显式传 projectPath"——避免 LLM 省略参数时
# 落到 --path 默认项目之外的上下文(跨项目/多项目场景更可靠)。
PROJECT_CODEGRAPH_GUIDANCE: str = f"""
{PROJECT_GUIDANCE_MARKER}
A codegraph project is loaded. When dealing with the code for this project:
- Priority use the `codegraph_explore` tool for code lookup, call chain analysis, and symbol localization.
- Always explicitly pass the `projectPath` argument in every `codegraph_explore` call.
- When `codegraph_explore` is unavailable or when viewing non code index files (e.g. configurations, logs), return to a generic lookup tool like `astrbot_file_grep_tool`
"""


CODE_CHECK_GUIDANCE_MARKER: str = "# Use `code_check` for linting"

CODE_CHECK_GUIDANCE: str = f"""
{CODE_CHECK_GUIDANCE_MARKER}
When you need to lint or inspect a Python or C/C++ source file:
- Priority use the built-in `code_check` tool. It runs ruff (for .py) or cppcheck + clang-format (for .c/.cpp/.h/.hpp).
- DO NOT call `ruff check`, `cppcheck`, or `clang-format` via `subprocess.run([...])` or shell.
"""


CODE_FORMAT_GUIDANCE_MARKER: str = "# Use `code_format` for formatting"

CODE_FORMAT_GUIDANCE: str = f"""
{CODE_FORMAT_GUIDANCE_MARKER}
When you need to format a Python or C/C++/Java/JS/TS/C# source file:
- Priority use the built-in `code_format` tool. It runs ruff format (for .py) or clang-format (for other supported extensions) internally without spawning a subprocess.
- DO NOT call `ruff format`, `clang-format`, or any other external formatter via `subprocess.run([...])` or shell.
"""

CODE_CRAP_GUIDANCE_MARKER: str = "# Use `code_crap` for change-risk checks"

CODE_CRAP_GUIDANCE: str = f"""
{CODE_CRAP_GUIDANCE_MARKER}
When you write or modify Python or C/C++ code, use the built-in `code_crap` tool to measure change risk (CRAP combines cyclomatic complexity with test coverage per function):
- After implementing or refactoring functions in a file, run `code_crap` on it; fix functions flagged `moderate`/`high` (split complex functions, add tests).
- Pass `lcov` when a coverage file exists; without it scores are worst-case (coverage assumed 0%).
"""

# vivado-mcp 集成 (PR-5 2026-07-23)
# 2026-10-08: 指引正文由中文改为英文(system_prompt 内所有指引语种统一)。
# VIVADO_INJECTION_MARKER 是 inject_vivado_guidance 的防重复哨兵(子串匹配),
# 必须出现在渲染结果首行 — 改措辞时不要动 {marker} 位置与文案。
VIVADO_INJECTION_MARKER: str = (
    "# === vivado-mcp integration guidance (auto-injected by spcode) ==="
)

VIVADO_WRITE_TOOLS: tuple[str, ...] = (
    "mcp_vivado__add_files",
    "mcp_vivado__close_project",
    "mcp_vivado__create_project",
    "mcp_vivado__generate_bitstream",
    "mcp_vivado__open_project",
    "mcp_vivado__program_device",
    "mcp_vivado__run_implementation",
    "mcp_vivado__run_synthesis",
    "mcp_vivado__run_tcl",
    "mcp_vivado__start_session",
    "mcp_vivado__stop_session",
)

VIVADO_GUIDANCE_TEMPLATE: str = """{marker}
[vivado-mcp integration]
This plugin integrates vivado-mcp ({tool_count} tools), communicating over the MCP protocol via Python stdio.
- Default session_id = "{session_default}". Use a dedicated session for long-running tasks.
- Write tools ({write_tool_count} of them: {write_tools_sample}) are callable only when the file access mode is not readonly.
- Programming the device (program_device) is irreversible — verify the bitstream is correct first.
- start_session supports GUI, Tcl, and attach modes. Choose the mode explicitly; attach reuses an existing instrumented Vivado session.
- For vivado session status, use the chat command /vivado status or GET /spcode/vivado-status.
- Vivado path precedence: spcode config `vivado_executable` > system `VIVADO_PATH` env > auto-detect.""".strip()
