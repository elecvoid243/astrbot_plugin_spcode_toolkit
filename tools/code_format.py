"""code_format — auto-format source files with Ruff or clang-format.

与 code_check 的关系:code_check 是**只读**检查,code_format 是**写**工具
(可能修改文件)。LLM 在只读(readonly)文件访问模式下不应调用本工具。

设计要点(2026-06-25, v2.14 引入;2026-08-14 astyle → clang-format 迁移):

1. **formatter = "auto" 路由**
   - .py → ruff format
   - .c/.cpp/.cc/.cxx/.h/.hpp/.hxx/.hh/.java/.js/.jsx/.mjs/.cjs/.cs → clang-format

2. **clang-format 调用(2026-08-14 替换 astyle;2026-09-12 选项集扩展)**
   Spec: docs/superpowers/specs/2026-08-14-clang-format-unify-design.md
        docs/superpowers/specs/2026-09-12-code-format-clang-native-config-design.md
   - format 与 code_check 同源:同一参数链,保证"格式化后必通过格式检查"。
   - 永远 **stdin/stdout 二进制模式** 调用:
     - 读原文件字节 → stdin 喂给 clang-format(字节级保真,GBK/BOM 不被强转)
     - ``--assume-filename=<绝对路径>`` → 语言检测 + ``.clang-format`` 向上发现
     - 项目内 ``.clang-format`` 优先(自实现向上发现,找到 → ``--style=file``);
       找不到时用插件配置(default_style/default_indent + clang-format 原生
       选项集 column_limit/tab_width/use_tab/break_before_braces/
       pointer_alignment,见 CLANG_FORMAT_OPTION_SPEC)拼内联
       ``--style={BasedOnStyle: X, IndentWidth: N, ...}`` 兜底
       (clang-format 17 的 --fallback-style 只接受预设名,拒绝内联 YAML,
       故不用它)
     - 拿 stdout 字节与原文件比较
     - check=False 且 changed 才写回(写回 clang-format 原始输出字节)
     - check=True 时,**永远不写回**
   - clang-format 原生处理 CRLF(DeriveLineEnding 保留主导行尾),无需
     astyle 时代的 CRLF→LF 归一化 workaround。

3. **ruff 调用**
   - check=False: `ruff format <file>`(直接写回)
   - check=True:  `ruff format --check --diff <file>(不写,只报告)
   ruff 返回码 0 = 无需改,非 0 = 有改动;同时读 stdout 的 diff 摘要。

4. **idempotent 语义**
   第二次格式化同一文件 → changed=False(我们用 stdlib difflib 比对,
   不依赖工具本身的"未变"信号)。

5. **错误分类**
   - 工具未安装 → ok=False + error="X 未安装" + proposal(参考 code_check)
   - 不支持扩展名 → ok=False + supported_extensions
   - 文件不存在 → ok=False + 错误信息
   - 解析失败 → ok=False + 原始 stderr 摘要
   - 超时 → ok=False + error="X 超时"

Author: elecvoid243, 2026-06-25; clang-format 迁移 2026-08-14
"""

from __future__ import annotations

import difflib
import json
import logging
import os
import re
import stat
import subprocess
import time
from pathlib import Path

from ._code_detect import _SKIP_DIRS
from ._helpers import (
    _NO_WINDOW_KWARGS,
    _decode_text_bytes,
    proposal_reply,
)
from ._path_safety import is_path_safe
from ._tool_runtime import bundled_binary, runtime_tool

logger = logging.getLogger(__name__)

# ── 扩展名 → formatter 路由表 ─────────────────────────
# 顺序敏感:.py 必须先于 CLANG_FORMAT_SUFFIXES 集合。
PY_SUFFIXES = {".py"}

# clang-format 官方支持的语言: C, C++, Objective-C, C#, Java, JavaScript,
# TypeScript, ProtoBuf 等。本集合与 astyle 时代保持一致。
CLANG_FORMAT_SUFFIXES: set[str] = {
    # C / C++
    ".c",
    ".cpp",
    ".cc",
    ".cxx",
    ".h",
    ".hpp",
    ".hxx",
    ".hh",
    # Java
    ".java",
    # JavaScript
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    # C#
    ".cs",
}

# clang-format --fallback-style BasedOnStyle 的合法预设值
VALID_CLANG_FORMAT_STYLES: frozenset[str] = frozenset(
    {
        "llvm",
        "google",
        "chromium",
        "microsoft",
        "webkit",
        "gnu",
    }
)

# legacy astyle --style= 值 → clang-format 内联 style 基底(YAML 键值对)。
# 向后兼容:_conf_schema.json 的 default_style 历史上是 astyle 风格名,
# 既有用户配置里可能仍存着这些值(AGENTS.md 规则 9:不改字段名,迁移配置)。
# 这是**完整风格包**:包内键(BreakBeforeBraces/IndentWidth/UseTab)是该风格
# 的定义性语义,配置选项(见 CLANG_FORMAT_OPTION_SPEC)不可覆盖;
# 包外键(column_limit 等)正常叠加。
LEGACY_ASTYLE_STYLE_MAP: dict[str, dict[str, str]] = {
    "allman": {"BasedOnStyle": "llvm", "BreakBeforeBraces": "Allman"},
    "kr": {"BasedOnStyle": "llvm"},
    "stroustrup": {"BasedOnStyle": "llvm"},
    "linux": {"BasedOnStyle": "llvm", "IndentWidth": "8", "UseTab": "Always"},
    "java": {"BasedOnStyle": "llvm"},
    "whitesmith": {"BasedOnStyle": "llvm"},
    "horstmann": {"BasedOnStyle": "llvm"},
    "ratliff": {"BasedOnStyle": "llvm"},
    "vtk": {"BasedOnStyle": "llvm"},
    "none": {"BasedOnStyle": "llvm"},
}

# 插件配置键 → (clang-format YAML 键, 类型, 约束)。
# 2026-09-12:让 clang-format 的常用原生参数可从插件配置直达(fallback 场景,
# 项目内 .clang-format 文件仍优先)。约束语义:
#   - "int":  (lo, hi) 闭区间;注意 bool 是 int 子类,显式拒绝
#   - "bool": None(渲染为 UseTab: Always / Never)
#   - "enum": {小写配置值: YAML 枚举值}(大小写不敏感)
# 新增选项时:在此注册 + _conf_schema.json 同步 + main.py 注入链 + 测试。
CLANG_FORMAT_OPTION_SPEC: dict[str, tuple[str, str, object]] = {
    "column_limit": ("ColumnLimit", "int", (0, 1000)),  # 0 = 不限制
    "tab_width": ("TabWidth", "int", (1, 16)),
    "use_tab": ("UseTab", "bool", None),
    "break_before_braces": (
        "BreakBeforeBraces",
        "enum",
        {
            "attach": "Attach",
            "linux": "Linux",
            "mozilla": "Mozilla",
            "stroustrup": "Stroustrup",
            "whitesmiths": "Whitesmiths",
            "allman": "Allman",
            "gnu": "GNU",
            "webkit": "WebKit",
        },
    ),
    "pointer_alignment": (
        "PointerAlignment",
        "enum",
        {"left": "Left", "right": "Right", "middle": "Middle"},
    ),
}

# 格式化文件大小上限(10 MB)。超过则拒绝,防止 LLM 误把巨型文件喂进来。
_MAX_FILE_SIZE = 10 * 1024 * 1024

# subprocess 超时(秒)。30s 对 10MB 文件已足够,astyle / ruff 都很快。
_FORMAT_TIMEOUT = 30

# Leave time for the last file's format and optional clang-format config dump
# before the runtime's 120-second hard timeout.
_BATCH_START_TIMEOUT = 55
_BATCH_DETAIL_LIMIT = 50

# diff 摘要最多展示多少行(给 LLM 看,避免上下文爆炸)
_DIFF_PREVIEW_LINES = 20


# ── 公开 API ────────────────────────────────────────


@runtime_tool("code_format")
def format(
    filepath: str,
    formatter: str = "auto",
    *,
    check: bool = False,
    style: str = "llvm",
    indent: int = 4,
    options: dict | None = None,
    allow_directory: bool = False,
) -> dict:
    """格式化单个源文件，或在调用方允许时递归格式化目录。

    Args:
        filepath: 源文件或目录的绝对路径。
        formatter: auto / ruff / clang-format。
        check: True=dry-run,只检测不写入。
        style: clang-format 预设(llvm/google/chromium/microsoft/webkit/gnu);
            兼容 legacy astyle 风格名(自动映射,见 LEGACY_ASTYLE_STYLE_MAP)。
            仅 clang-format 生效,且仅在项目内无 .clang-format 文件时作为
            fallback-style 生效。
        indent: 缩进空格数(clang-format → IndentWidth;ruff 不支持,作为 metadata)。
        options: clang-format 原生选项(插件配置键,见 CLANG_FORMAT_OPTION_SPEC):
            column_limit / tab_width / use_tab / break_before_braces /
            pointer_alignment。仅 clang-format 生效,且仅在无 .clang-format
            文件时随内联 style 生效;值非法整体拒绝(ok=False)。
        allow_directory: 调用方已启用目录模式，目录使用扩展名自动路由。

    Returns:
        目录模式返回文件统计、改动路径和失败详情。单文件结果如下。
        ok=True  → {
            "ok": True, "formatter": "...",
            "formatter_options": {"style": "..", "indent": N,
                                  "options": {YAML键: 值}},
            "check": bool,
            "changed": bool,
            "file_size_before": int, "file_size_after": int,
            "diff_summary": "..." (changed=True 时),
            "proposal": "..."
        }
        ok=False → {
            "ok": False, "error": "...", "proposal": "..."(可能),
            "options": [...], "supported_extensions": [...](可能),
            "supported_options": [...](options 非法时)
        }
    """
    p = Path(filepath)
    if allow_directory and p.is_dir():
        return _format_directory(
            p, check=check, style=style, indent=indent, options=options
        )

    # ── 1. 文件级前置校验 ──
    if not p.exists():
        return {"ok": False, "error": f"文件不存在: {filepath}"}
    if not p.is_file():
        return {"ok": False, "error": f"不是普通文件: {filepath}"}
    try:
        file_size = p.stat().st_size
    except OSError as e:
        return {"ok": False, "error": f"无法 stat 文件: {e}"}
    if file_size > _MAX_FILE_SIZE:
        return {
            "ok": False,
            "error": (
                f"文件过大 ({file_size} > {_MAX_FILE_SIZE} 字节),"
                f"为防止误操作,code_format 拒绝处理 >10MB 的文件"
            ),
        }

    # ── 2. formatter 路由 ──
    if formatter == "auto":
        formatter = _detect_formatter(p)
        if formatter is None:
            return {
                "ok": False,
                "error": (
                    f"不支持的扩展名: {p.suffix}。"
                    f"code_format 仅支持 Python 和 clang-format 支持的语言。"
                ),
                "supported_extensions": _supported_extensions(),
            }
    elif formatter not in ("ruff", "clang-format"):
        return {
            "ok": False,
            "error": f"不支持的 formatter: {formatter}",
            "supported": ["auto", "ruff", "clang-format"],
        }

    # ── 3. 风格参数校验(clang-format) ──
    overrides: dict[str, str] = {}
    if formatter == "clang-format":
        if (
            style not in VALID_CLANG_FORMAT_STYLES
            and style not in LEGACY_ASTYLE_STYLE_MAP
        ):
            return {
                "ok": False,
                "error": f"不支持的 clang-format 风格: {style}",
                "supported_styles": sorted(VALID_CLANG_FORMAT_STYLES),
                "legacy_styles": sorted(LEGACY_ASTYLE_STYLE_MAP),
            }
        overrides, options_error = _normalize_clang_format_options(options)
        if options_error:
            return {
                "ok": False,
                "error": options_error,
                "supported_options": sorted(CLANG_FORMAT_OPTION_SPEC),
            }
    formatter_options = {"style": style, "indent": indent, "options": overrides}
    if not isinstance(indent, int) or indent < 1 or indent > 16:
        return {
            "ok": False,
            "error": f"indent 必须是 1-16 之间的整数,收到: {indent}",
        }

    # ── 4. 分派 ──
    if formatter == "ruff":
        result = _format_with_ruff(p, check=check, indent=indent)
    else:
        result = _format_with_clang_format(
            p,
            check=check,
            style=style,
            indent=indent,
            overrides=overrides,
        )

    # 统一附加 check / formatter_options 字段
    result["check"] = check
    result.setdefault("formatter_options", formatter_options)
    return result


def _directory_sources(root: Path, deadline: float) -> list[Path]:
    """Find supported regular files without following links or junctions."""
    pending = [root]
    sources: list[Path] = []
    while pending:
        directory = pending.pop()
        if time.monotonic() >= deadline:
            raise TimeoutError("扫描源码目录超时")
        if directory.resolve(strict=True) != directory:
            raise ValueError(f"扫描期间目录路径已变化: {directory}")
        with os.scandir(directory) as entries:
            for entry in entries:
                if time.monotonic() >= deadline:
                    raise TimeoutError("扫描源码目录超时")
                info = entry.stat(follow_symlinks=False)
                if (
                    getattr(info, "st_file_attributes", 0)
                    & stat.FILE_ATTRIBUTE_REPARSE_POINT
                ):
                    continue
                path = Path(entry.path)
                if stat.S_ISDIR(info.st_mode):
                    if (
                        not entry.name.startswith(".")
                        and entry.name.lower() not in _SKIP_DIRS
                        and is_path_safe(path)[0]
                    ):
                        pending.append(path)
                elif stat.S_ISREG(info.st_mode) and _detect_formatter(path):
                    sources.append(path)
    return sorted(sources)


def _format_directory(
    root: Path, *, check: bool, style: str, indent: int, options: dict | None
) -> dict:
    """Run the single-file formatter for each source and report partial results."""
    deadline = time.monotonic() + _BATCH_START_TIMEOUT
    try:
        if (
            not root.is_absolute()
            or root.resolve(strict=True) != root
            or any(part.lower() == ".git" for part in root.parts)
        ):
            return {"ok": False, "error": "目录批量格式化需要安全的绝对目录路径"}
        safe, reason = is_path_safe(root)
        if not safe:
            return {"ok": False, "error": reason}
        sources = _directory_sources(root, deadline)
    except (OSError, RuntimeError, ValueError) as exc:
        logger.exception("Unable to scan source directory %s", root)
        return {"ok": False, "error": f"无法扫描源码目录: {exc}"}

    changed_files: list[str] = []
    failures: list[dict[str, str]] = []
    processed = changed_count = failed_count = 0
    for source in sources:
        if time.monotonic() >= deadline:
            break
        path = source.relative_to(root).as_posix()
        try:
            safe, reason = is_path_safe(source)
            if not safe:
                raise ValueError(reason)
            if source.resolve(strict=True) != source:
                raise ValueError("扫描后文件路径已变化")
            result = format(
                str(source), check=check, style=style, indent=indent, options=options
            )
        except (OSError, RuntimeError, ValueError) as exc:
            logger.exception("Unable to format source file %s", source)
            result = {"ok": False, "error": str(exc)}

        processed += 1
        if not result["ok"]:
            failed_count += 1
            if len(failures) < _BATCH_DETAIL_LIMIT:
                details = result.get("evidence") or {}
                failures.append(
                    {
                        "path": path,
                        "error": str(details.get("stderr") or result["error"])[:500],
                    }
                )
        elif result.get("changed"):
            changed_count += 1
            if len(changed_files) < _BATCH_DETAIL_LIMIT:
                changed_files.append(path)

    remaining = len(sources) - processed
    unchanged_count = processed - changed_count - failed_count
    action = "待格式化" if check else "已格式化"
    proposal = (
        f"共 {len(sources)} 个源码文件，{action} {changed_count} 个，"
        f"无需改动 {unchanged_count} 个，失败 {failed_count} 个。"
    )
    if remaining:
        proposal += f"达到批处理时限，还有 {remaining} 个文件未处理。"
    return {
        "ok": failed_count == 0 and remaining == 0,
        "directory": str(root),
        "check": check,
        "changed": changed_count > 0,
        "total_count": len(sources),
        "changed_count": changed_count,
        "unchanged_count": unchanged_count,
        "failed_count": failed_count,
        "remaining_count": remaining,
        "changed_files": changed_files,
        "failures": failures,
        "proposal": proposal,
    }


# ── 路由辅助 ─────────────────────────────────────────


def _detect_formatter(p: Path) -> str | None:
    """根据文件扩展名选择 formatter。返回 None 表示不支持。"""
    suffix = p.suffix.lower()
    if suffix in PY_SUFFIXES:
        return "ruff"
    if suffix in CLANG_FORMAT_SUFFIXES:
        return "clang-format"
    return None


def _supported_extensions() -> list[str]:
    return sorted(PY_SUFFIXES | CLANG_FORMAT_SUFFIXES)


# ── ruff 路径 ────────────────────────────────────────
#
# 运行包内的 Scripts/ruff.exe 是 Rust 原生程序,不是 pip 的 Python 启动器。
# 固定使用其绝对路径,避免 ruff.__main__ 在包损坏时查找用户目录的其它安装。
# 版本锁定于 scripts/runtime-requirements.lock,子进程始终携带隐藏窗口标志。


def _format_with_ruff(p: Path, *, check: bool, indent: int) -> dict:
    """Python: 调用运行包内的 Ruff 原生程序。

    设计要点:
      - 固定使用运行包内的原生程序,不搜索宿主、PATH 或用户 site-packages。
      - indent 仅作 metadata(ruff 用自身默认配置,不读我们的 indent 参数)。

    Args:
        p: 待格式化 .py 文件路径
        check: True = dry-run,不写回
        indent: 缩进空格数(本函数忽略,仅 ruff 内部风格用)

    Returns:
        标准 format() 返回 dict
    """
    before_bytes = p.read_bytes()
    file_size_before = len(before_bytes)

    command = bundled_binary("ruff")
    if not command:
        return {"ok": False, "error": "运行包内缺少 ruff 原生程序，请运行 scripts/install_tool_runtime.py"}

    if check:
        # --check 不写回;--diff 输出 diff 文本(写到 stdout)
        args = command + [
            "format",
            "--check",
            "--diff",
            str(p),
        ]
    else:
        # 直接格式化(写回原文件)
        args = command + ["format", str(p)]

    try:
        r = subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_FORMAT_TIMEOUT,
            # pythonw.exe 启动下抑制 cmd 黑窗;非 Windows 上为 {}
            **_NO_WINDOW_KWARGS,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "ruff 超时"}
    except Exception as e:
        # FileNotFoundError(ruff 未装)/其他 → 一律"未安装"提示
        return proposal_reply(
            False,
            "ruff 未安装,无法格式化 Python 文件。请运行: python scripts/install_tool_runtime.py",
            error="ruff 未安装",
            evidence={"python_file": str(p), "exception": str(e)},
            options=[
                "python scripts/install_tool_runtime.py",
                "切换到 formatter=clang-format(不适用,仅 C/C++/Java/JS/TS/C#)",
            ],
        )

    if r.returncode not in (0, 1, 2) or (r.returncode == 1 and (not check or not r.stdout)):
        return {"ok": False, "error": f"ruff 执行失败 ({r.returncode}): {r.stderr.strip()[:2000]}"}

    # ── 解析结果 ──
    # ruff format 返回码语义:
    #   0  = 无需修改(或 --check 下完全合规)
    #   1  = 有差异(--check 下报告)
    #   2  = 错误
    # 注意:check 模式下文件未被改写,file_size 必然不变;
    # 此时唯一判断 changed 的依据是 ruff 的 returncode。
    if check:
        file_size_after = file_size_before
        changed = r.returncode != 0
    else:
        after_bytes = p.read_bytes()
        file_size_after = len(after_bytes)
        changed = after_bytes != before_bytes

    if r.returncode == 2:
        # 错误:读取 stderr 第一行作为错误描述
        err = (r.stderr or "").strip().splitlines()
        err_msg = err[0] if err else "ruff 返回错误"
        return {
            "ok": False,
            "error": f"ruff 格式化失败: {err_msg}",
            "evidence": {"stderr": (r.stderr or "")[:500]},
        }

    result: dict = {
        "ok": True,
        "formatter": "ruff",
        "changed": changed,
        "file_size_before": file_size_before,
        "file_size_after": file_size_after,
    }

    if check and changed:
        # --check --diff 模式下,stdout 是 diff 文本
        diff_text = (r.stdout or "").rstrip()
        result["diff_summary"] = _summarize_diff(diff_text)

    if not changed:
        result["proposal"] = f"{p.name} 已符合 ruff 格式规范"
    else:
        delta = file_size_after - file_size_before
        sign = "+" if delta >= 0 else ""
        result["proposal"] = (
            f"ruff 重新格式化了 {p.name}({sign}{delta} 字节, "
            f"{file_size_before} → {file_size_after})"
        )
    return result


# ── clang-format 路径 ────────────────────────────────
#
# 2026-08-14 迁移:astyle → clang-format。
# Spec: docs/superpowers/specs/2026-08-14-clang-format-unify-design.md
#
# 设计要点:
#   1. clang-format 来自 runtime/python/Lib/site-packages/clang_format/data/bin/。
#      固定使用原生二进制,不执行 pip 的绝对路径启动器,不搜索宿主或 PATH。
#   2. 永远 **二进制 stdin/stdout** 调用:读原文件 bytes → stdin → stdout bytes
#      直接写回。clang-format 对 stdin 字节流透明传递(不重编码),GBK 源文件、
#      UTF-8 BOM 都保持字节级保真(astyle 时代的编码 workaround 全部移除)。
#   3. ``--assume-filename=<绝对路径>``:clang-format 用它做语言检测,并从
#      该路径向上递归查找 ``.clang-format`` / ``_clang-format``。
#   4. ``--style=file --fallback-style=<兜底>``:项目内 .clang-format 优先;
#      没有时 fallback-style 生效(配置 default_style/default_indent)。
#   5. clang-format 原生保留主导行尾(DeriveLineEnding),CRLF 源文件不会
#      出现 astyle 时代的双空行 bug,无需 CRLF→LF 归一化。
#
# Author: elecvoid243, 2026-08-14


def _find_clang_format() -> list[str]:
    """Select the bundled native binary; never probe the host or PATH."""
    return bundled_binary("clang-format")


def _normalize_clang_format_options(
    options: dict | None,
) -> tuple[dict[str, str], str | None]:
    """把插件级 clang-format 选项 dict 规范化为 ``{YAML键: YAML值字符串}``。

    键集合与约束见 CLANG_FORMAT_OPTION_SPEC。枚举值大小写不敏感
    (``"Allman"`` == ``"allman"``);int 选项显式拒绝 bool(bool 是 int
    子类,``column_limit=true`` 属于配置错误而非 1)。

    Returns:
        (normalized, error):error 非 None 表示存在非法键/值,此时
        normalized 为 {}(整体拒绝,不做部分应用——避免半套参数静默生效)。
    """
    if options is None:
        return {}, None
    if not isinstance(options, dict):
        return {}, f"clang-format 选项必须是对象/dict,收到: {type(options).__name__}"
    unknown = sorted(set(options) - set(CLANG_FORMAT_OPTION_SPEC))
    if unknown:
        return {}, (
            f"不支持的 clang-format 选项: {', '.join(unknown)};"
            f"受支持的键: {', '.join(sorted(CLANG_FORMAT_OPTION_SPEC))}"
        )
    normalized: dict[str, str] = {}
    for key, (yaml_key, kind, constraint) in CLANG_FORMAT_OPTION_SPEC.items():
        if key not in options:
            continue
        raw = options[key]
        if kind == "int":
            lo, hi = constraint  # type: ignore[misc]
            if isinstance(raw, bool) or not isinstance(raw, int):
                return {}, f"clang-format 选项 {key} 必须是整数,收到: {raw!r}"
            if not lo <= raw <= hi:
                return {}, f"clang-format 选项 {key} 必须在 {lo}-{hi} 之间,收到: {raw}"
            normalized[yaml_key] = str(raw)
        elif kind == "bool":
            if not isinstance(raw, bool):
                return {}, f"clang-format 选项 {key} 必须是布尔值,收到: {raw!r}"
            normalized[yaml_key] = "Always" if raw else "Never"
        else:  # enum:constraint = {小写配置值: YAML 枚举值}
            allowed: dict = constraint  # type: ignore[assignment]
            if not isinstance(raw, str) or raw.lower() not in allowed:
                return {}, (
                    f"clang-format 选项 {key} 必须是 {'/'.join(allowed)} 之一,"
                    f"收到: {raw!r}"
                )
            normalized[yaml_key] = allowed[raw.lower()]
    return normalized, None


def _resolve_clang_format_style(
    style: str,
    indent: int,
    overrides: dict[str, str] | None = None,
) -> str:
    """把配置的 style(+indent+overrides) 解析为 clang-format 内联 ``--style={...}`` 串。

    - clang-format 预设(llvm/google/...)→ 基底 ``{BasedOnStyle: <预设>}``
    - legacy astyle 风格名 → 查 LEGACY_ASTYLE_STYLE_MAP(**完整风格包**,
      包内键是该风格的定义性语义,overrides 不可覆盖;如 linux 的
      ``IndentWidth: 8`` + ``UseTab: Always``)
    - overrides:已由 _normalize_clang_format_options 规范化的 YAML 键值对,
      依 CLANG_FORMAT_OPTION_SPEC 的注册顺序叠加在基底之上
    - 基底未自带 IndentWidth 时补 ``IndentWidth: <indent>``,保证
      default_indent 始终生效(linux 例外,包内自带 8)

    本函数同时被 tools/code_check.py 复用,保证 format 与 check 的
    style 参数链完全一致(format/check 同源)。

    实现备注(2026-08-14):最初设计用 ``--style=file --fallback-style={...}``,
    但 clang-format 17 的 ``--fallback-style`` 只接受预设名(none/llvm/...),
    拒绝内联 ``{...}`` YAML,IndentWidth 无法随行。因此改为自实现
    ``.clang-format`` 向上发现(见 _clang_format_flags):找到 → ``--style=file``;
    找不到 → ``--style=<本函数返回的内联串>``,语义与 fallback-style 等价。
    """
    pairs: dict[str, str] = {}
    is_legacy = style in LEGACY_ASTYLE_STYLE_MAP
    if is_legacy:
        pairs.update(LEGACY_ASTYLE_STYLE_MAP[style])
    else:
        pairs["BasedOnStyle"] = style
    for yaml_key, yaml_value in (overrides or {}).items():
        if yaml_key in pairs:
            # legacy 风格包的定义性键优先于配置选项(见 LEGACY_ASTYLE_STYLE_MAP 注释)
            logger.debug(
                "[code_format] 选项 %s=%s 与 legacy 风格 %r 的固定语义冲突,已忽略",
                yaml_key,
                yaml_value,
                style,
            )
            continue
        pairs[yaml_key] = yaml_value
    if "IndentWidth" not in pairs:
        pairs["IndentWidth"] = str(indent)
    resolved = "{" + ", ".join(f"{k}: {v}" for k, v in pairs.items()) + "}"
    if is_legacy:
        logger.warning(
            "[code_format] default_style=%r 是 legacy astyle 风格名,"
            "已映射为 clang-format %r;建议在插件配置中改用 clang-format 预设"
            "(llvm/google/chromium/microsoft/webkit/gnu)",
            style,
            resolved,
        )
    return resolved


# clang-format 配置文件名(向上递归查找,与 clang-format 原生 --style=file 行为一致)
_CLANG_FORMAT_CONFIG_NAMES = (".clang-format", "_clang-format")


def _find_clang_format_config(p: Path) -> Path | None:
    """从文件所在目录向上递归查找 .clang-format / _clang-format。"""
    d = p if p.is_dir() else p.parent
    for parent in (d, *d.parents):
        for name in _CLANG_FORMAT_CONFIG_NAMES:
            candidate = parent / name
            if candidate.is_file():
                return candidate
    return None


def _clang_format_flags(
    p: Path,
    *,
    style: str,
    indent: int,
    overrides: dict[str, str] | None = None,
) -> list[str]:
    """clang-format 旗标部分(不含可执行路径),供测试断言与 code_check 复用。

    - 项目内存在 .clang-format → ``--style=file``(clang-format 原生发现)
    - 否则 → ``--style={BasedOnStyle: X, IndentWidth: N, ...}`` 内联兜底
      (overrides 为已规范化的 YAML 键值对,见 CLANG_FORMAT_OPTION_SPEC)
    """
    flags = [f"--assume-filename={p}"]
    if _find_clang_format_config(p) is not None:
        flags.append("--style=file")
    else:
        flags.append(f"--style={_resolve_clang_format_style(style, indent, overrides)}")
    return flags


def _format_with_clang_format(
    p: Path,
    *,
    check: bool,
    style: str,
    indent: int,
    overrides: dict[str, str] | None = None,
) -> dict:
    """C/C++/Java/JS/TS/C#: 调 clang-format (CLI,二进制 stdin/stdout)。

    流程:
      1. ``_find_clang_format()`` 定位可执行文件(包内 → 同目录 → Scripts/ → PATH)
      2. 读原文件 bytes(不做任何重编码/行尾归一化)
      3. ``subprocess.run(args, input=before_bytes)`` 二进制管道
      4. 字节级/text 级比较 → changed
      5. check=False & changed=True → 写回 clang-format 原始输出字节
      6. check=True → 永远不写

    Args:
        p: 待格式化 C/C++/Java/JS/TS/C# 文件路径
        check: True = dry-run,不写回
        style: clang-format 预设或 legacy astyle 风格名
        indent: 缩进空格数(IndentWidth)
        overrides: 已规范化的 clang-format 选项键值对(ColumnLimit 等)

    Returns:
        标准 format() 返回 dict
    """
    cmd = _find_clang_format()
    if not cmd:
        return proposal_reply(
            False,
            "clang-format 未安装,无法格式化 C/C++/Java/JS/TS/C# 文件。"
            "请运行: python scripts/install_tool_runtime.py",
            error="clang-format 未安装",
            evidence={"file": str(p)},
            options=[
                "python scripts/install_tool_runtime.py",
                "切换到 formatter=ruff(不适用,仅 Python)",
            ],
        )

    # 二进制读取:不重编码、不归一化行尾,保持字节级保真
    before_bytes = p.read_bytes()
    file_size_before = len(before_bytes)
    # 解码仅供 changed 检测/diff 摘要(utf-8-sig BOM → utf-8 → cp936 → ...)
    before_text, _encoding = _decode_text_bytes(before_bytes)

    args = cmd + _clang_format_flags(p, style=style, indent=indent, overrides=overrides)
    try:
        r = subprocess.run(
            args,
            input=before_bytes,
            capture_output=True,
            timeout=_FORMAT_TIMEOUT,
            # pythonw.exe 启动下抑制 cmd 黑窗;非 Windows 上为 {}
            **_NO_WINDOW_KWARGS,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "clang-format 超时"}
    except Exception as e:
        return {"ok": False, "error": f"clang-format 调用失败: {e}"}

    if r.returncode != 0:
        err_text, _ = _decode_text_bytes(r.stderr or b"")
        return {
            "ok": False,
            "error": f"clang-format 返回异常退出码 {r.returncode}",
            "evidence": {"stderr": err_text[:500]},
        }

    after_bytes = r.stdout or b""
    after_text, _ = _decode_text_bytes(after_bytes)
    file_size_after = len(after_bytes)

    # 用 splitlines() 行级比较,容错 \n / \r\n / \r 差异
    changed = _content_changed(before_text, after_text)

    result: dict = {
        "ok": True,
        "formatter": "clang-format",
        "changed": changed,
        "file_size_before": file_size_before,
        "file_size_after": file_size_after,
    }

    config_file = _find_clang_format_config(p)
    if config_file is not None:
        # Ask the same executable with the same input/flags, allowing native
        # language sections and InheritParentConfig to resolve correctly.
        try:
            dumped = subprocess.run(
                [*args, "--dump-config"],
                input=before_bytes,
                capture_output=True,
                timeout=_FORMAT_TIMEOUT,
                **_NO_WINDOW_KWARGS,
            )
            if dumped.returncode != 0:
                raise ValueError(_decode_text_bytes(dumped.stderr or b"")[0][:500])
            config_text, _ = _decode_text_bytes(dumped.stdout or b"")
            effective = dict(
                re.findall(
                    r"^([A-Za-z][A-Za-z0-9]*):[ \t]*(.*?)\s*$",
                    config_text,
                    re.MULTILINE,
                )
            )
            result["formatter_options"] = {
                "style": "file",
                "indent": int(effective["IndentWidth"]),
                "options": {
                    spec[0]: effective[spec[0]]
                    for spec in CLANG_FORMAT_OPTION_SPEC.values()
                    if spec[0] in effective
                },
                "config_file": str(config_file),
            }
        except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
            logger.warning("Unable to resolve effective clang-format options: %s", exc)
            result["formatter_options"] = {
                "style": "file",
                "indent": None,
                "options": {},
                "config_file": str(config_file),
                "error": str(exc),
            }

    if check:
        # dry-run: 不写回
        if changed:
            diff_text = _make_unified_diff(
                before_text,
                after_text,
                fromfile=str(p),
                tofile=f"{p} (formatted)",
            )
            result["diff_summary"] = _summarize_diff(diff_text)
    else:
        if changed:
            # 写回 clang-format 原始输出字节:编码/BOM/行尾全部保持
            try:
                p.write_bytes(after_bytes)
            except OSError as e:
                return {"ok": False, "error": f"写回文件失败: {e}"}

    if not changed:
        result["proposal"] = f"{p.name} 已符合 clang-format 格式规范"
    else:
        delta = file_size_after - file_size_before
        sign = "+" if delta >= 0 else ""
        action = "预览将格式化" if check else "已重新格式化"
        result["proposal"] = (
            f"clang-format {action} {p.name}({sign}{delta} 字节,"
            f" {file_size_before} → {file_size_after})"
        )

    return result


# ── Diff 摘要 ──────────────────────────────────────


def _make_unified_diff(
    before: str, after: str, fromfile: str = "before", tofile: str = "after"
) -> str:
    """生成 unified diff 文本(供 LLM 预览改动)。"""
    before_lines = before.splitlines(keepends=True)
    after_lines = after.splitlines(keepends=True)
    diff = difflib.unified_diff(
        before_lines,
        after_lines,
        fromfile=fromfile,
        tofile=tofile,
        n=3,
    )
    return "".join(diff)


def _summarize_diff(diff_text: str, max_lines: int = _DIFF_PREVIEW_LINES) -> str:
    """截取 diff 文本前 N 行 + 统计。给 LLM 看,避免上下文爆炸。"""
    lines = diff_text.splitlines()
    total = len(lines)
    if total == 0:
        return ""
    head = lines[:max_lines]
    if total > max_lines:
        head.append(f"... (还有 {total - max_lines} 行未显示)")
    return "\n".join(head)


def _content_changed(before: str, after: str) -> bool:
    """判断两段文本内容是否实质不同(行尾规范化)。

    WHY: 行尾差异(``\\n`` vs ``\\r\\n``)不应误判为 changed(导致
    idempotent 失效)。

    实现:用 ``splitlines()`` 拆成行列表比较——它自动处理 ``\\n`` /
    ``\\r\\n`` / ``\\r`` 任意混合,行内字符原样。
    """
    return before.splitlines() != after.splitlines()


# ── 模块级 __all__ ─────────────────────────────────


__all__ = [
    "format",
    "PY_SUFFIXES",
    "CLANG_FORMAT_SUFFIXES",
    "VALID_CLANG_FORMAT_STYLES",
    "LEGACY_ASTYLE_STYLE_MAP",
    "CLANG_FORMAT_OPTION_SPEC",
    "_detect_formatter",
    "_supported_extensions",
    "_find_clang_format",
    "_normalize_clang_format_options",
    "_resolve_clang_format_style",
    "_clang_format_flags",
    "_format_with_ruff",
    "_format_with_clang_format",
]


# ── 调试入口 ──────────────────────────────────────


if __name__ == "__main__":  # pragma: no cover
    import sys as _sys

    if len(_sys.argv) < 2:
        print("Usage: python -m tools.code_format <filepath> [--check] [--style=...]")
        _sys.exit(2)
    fp = _sys.argv[1]
    rest = _sys.argv[2:]
    kw: dict = {}
    if "--check" in rest:
        kw["check"] = True
    for a in rest:
        if a.startswith("--style="):
            kw["style"] = a.split("=", 1)[1]
        elif a.startswith("--indent="):
            kw["indent"] = int(a.split("=", 1)[1])
        elif a.startswith("--options="):
            kw["options"] = json.loads(a.split("=", 1)[1])
    print(json.dumps(format(fp, **kw), ensure_ascii=False, indent=2))
