"""spcode 工具箱全局配置与状态(集中管理)。

从 main.py 抽出的模块级状态,目的:
- 减少 main.py 体积与职责
- 让 unittest 可在无 AstrBot runtime 下单独引用

包含:
- ``DEFAULT_CONFIG`` — 插件默认配置
- ``_stats`` / ``record()`` — 工具调用统计(供 dashboard 调试)
- ``_GIT_OUTPUT_ENCODING`` — git 子进程输出编码(进程内一次探测)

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


# ── git 子进程输出编码 ──────────────────────────────────
#
# 历史:这个常量原本是 main.py 模块级,
# 启动期会调用一次 ``detect_console_encoding()`` 把结果缓存到 _GIT_OUTPUT_ENCODING。


_GIT_OUTPUT_ENCODING: str = detect_console_encoding()  # 进程内一次探测
