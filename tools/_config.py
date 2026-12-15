"""spcode 工具箱全局配置与状态(集中管理)。

从 main.py 抽出的模块级状态,目的:
- 减少 main.py 体积与职责
- 让 unittest 可在无 AstrBot runtime 下单独引用

包含:
- ``DEFAULT_CONFIG`` — 插件默认配置
- ``_stats`` / ``record()`` — 工具调用统计(供 dashboard 调试)
- ``MAX_GIT_DIFF_BYTES`` / ``_GIT_DIFF_ENCODING`` — git-diff 端点常量
- ``make_git_diff_empty_envelope()`` — git-diff 失败路径响应骨架
- ``_FILE_REMOVE_GUIDANCE_MARKER`` / ``_FILE_REMOVE_GUIDANCE`` — file_remove 优先使用指引

Author: elecvoid243
"""

from __future__ import annotations

import time
from collections import defaultdict
from typing import Any

from ._helpers import detect_console_encoding

# ── 默认配置 ─────────────────────────────────────────────


DEFAULT_CONFIG: dict[str, Any] = {
    "es_path": "",  # Everything es.exe 路径(Windows);Linux/macOS 留空
    "git_path": "",  # git 可执行文件绝对路径;留空走系统 PATH
    "cppcheck_path": "",  # 兼容历史配置；cppcheck 固定由独立运行包提供
    "cppcheck_shortcircuit": "error",  # cppcheck 短路策略:error/warning/never(仅 auto 模式生效)
    "cppcheck_enable": [],  # cppcheck 启用的额外检查类目(空=只报 error):warning/style/performance/portability
    "default_style": "llvm",  # clang-format 默认风格(兼容 legacy astyle 风格名)
    "default_indent": 4,  # clang-format 默认缩进空格数(fallback-style IndentWidth)
    # 2026-09-12:clang-format 原生选项集(fallback 场景,项目内 .clang-format 优先)
    "column_limit": 80,  # ColumnLimit:单行最大列数(0 = 不限制)
    "tab_width": 8,  # TabWidth:Tab 字符等效空格数
    "use_tab": False,  # UseTab:缩进用 Tab(false=Never,true=Always)
    "break_before_braces": "attach",  # BreakBeforeBraces:花括号换行风格
    "pointer_alignment": "right",  # PointerAlignment:指针/引用贴靠方向
    "codegraph_enabled": True,  # 是否启用 codegraph MCP 集成
    "codegraph_install_dir": "",  # 留空依次查 tc_memory standalone 和 AstrBot external_tools
    "codegraph_project": "",  # codegraph daemon 默认操作的工程根目录
    "allowed_ids": "",  # 逗号分隔额外允许的用户 ID
    "enabled_tools": [],  # 启用的工具名列表;空 = 全部禁用(安全默认)
    "file_remove_blacklist": [],  # file_remove 用户自定义黑名单:绝对路径前缀列表
}


# ── 工具调用统计(供 dashboard 调试)─────────────────────
#
# 设计:_stats 是模块级 dict,供所有工具的 record() 共享写入。
# 暴露给外部(非下划线惯例)以便后续 /spcode/stats 等端点直接读。
# key = 工具名,value = {"count": int, "last": float}


_stats: dict[str, dict[str, float]] = defaultdict(lambda: {"count": 0, "last": 0.0})


def record(name: str) -> None:
    """记录一次工具调用:增加计数 + 更新 last 时间戳。

    异常防御:任何写入异常都应被 swallow,绝不能污染 LLM 调用路径。
    历史上 main.py 的实现也带 try/except;这里保持同样语义。
    """
    try:
        entry = _stats[name]
        entry["count"] += 1
        entry["last"] = time.time()
    except Exception:
        pass


# ── git-diff 端点常量 ──────────────────────────────────
#
# 历史:这两个常量原本是 main.py 模块级,
# 启动期会调用一次 ``detect_console_encoding()`` 把结果缓存到 _GIT_DIFF_ENCODING。


MAX_GIT_DIFF_BYTES: int = 1 * 1024 * 1024  # 1 MB 硬上限
_GIT_DIFF_ENCODING: str = detect_console_encoding()  # 进程内一次探测


def make_git_diff_empty_envelope(
    umo: str | None,
    reason: str,
    directory: str | None = None,
    stderr: str = "",
    elapsed_ms: int = 0,
) -> dict:
    """构造未载入 / 失败路径的响应骨架(对称于 handle_get_project_status 风格)。

    Args:
        umo: 统一消息源标识,None 时表示 dashboard 端未指定。
        reason: 失败原因 code(no_project_loaded / not_a_git_repo / git_unavailable / ...)。
        directory: 项目目录(若已知)。
        stderr: git 进程 stderr(若有)。会被序列化到 data.stderr,便于客户端排错。
        elapsed_ms: 处理耗时(毫秒)。

    Returns:
        dict: ``{"status": "ok", "data": {...}}`` 形状的响应骨架。
    """
    return {
        "status": "ok",
        "data": {
            "loaded": False,
            "directory": directory,
            "umo": umo,
            "reason": reason,
            "diff": None,
            "stat": None,
            "files_changed": [],
            "truncated": False,
            "truncated_at_bytes": 0,
            "max_bytes": MAX_GIT_DIFF_BYTES,
            "elapsed_ms": elapsed_ms,
            "stderr": stderr,
        },
    }


# astrbot_file_remove_tool 启用时注入到 system_prompt 末尾的指引。
# 设计目标:让 LLM 优先使用 file_remove 工具(自带路径安全 + 回收站)而非绕过。
# 无 session state 依赖——只靠 self._tool_names 作为 gate。
_FILE_REMOVE_GUIDANCE_MARKER: str = "# Delete only if when necessary"

_FILE_REMOVE_GUIDANCE: str = f"""
{_FILE_REMOVE_GUIDANCE_MARKER}
Priority use 'astrbot_file_remove' for file or directory deletion. DO NOT use shell commands (such as' rm '/' del ') or Python calls to bypass it.
"""
