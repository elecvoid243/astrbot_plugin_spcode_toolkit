"""
spcode_toolkit 共享辅助函数。
提供 subprocess 封装、JSON 错误包装、提案协议响应、异步桥接、编码探测。
"""

from __future__ import annotations

import asyncio
import json
import locale
import os
import subprocess
import sys
from dataclasses import dataclass
from typing import Any

# 抑制 pythonw.exe 启动下子进程弹 cmd 黑窗的统一直路常量。
#
# WHY:
#   AstrBot 主程序可能用 pythonw.exe(GUI subsystem,无控制台)启动;此时 Windows
#   内核会自动为每个 CUI 子进程(git.exe / cppcheck.exe / ruff.exe / codegraph
#   MCP launcher)创建并显示一个新控制台窗口后立即关闭——视觉上是一次黑窗闪烁。
#   修复:在 spawn 时显式传入 ``creationflags=CREATE_NO_WINDOW``。
#
# 用法:
#   - 同步: ``subprocess.run(..., **_NO_WINDOW_KWARGS)``
#   - 异步: ``asyncio.create_subprocess_exec(..., **_NO_WINDOW_KWARGS)``
#
# 跨平台:
#   - win32: 返回 ``{"creationflags": subprocess.CREATE_NO_WINDOW}``
#   - 其他: 返回 ``{}``,相当于无操作(non-Windows 上 ``CREATE_NO_WINDOW`` 不存在)
#
# Refs:
#   - subprocess.CREATE_NO_WINDOW 只在 win32 平台上有定义
#   - asyncio.create_subprocess_exec 同样支持 ``creationflags`` kwarg
_NO_WINDOW_KWARGS: dict[str, int] = (
    {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
)


def _get_console_python() -> str:
    """返回同环境的 CUI ``python.exe`` 绝对路径,用于启动 CLI 子进程(ruff / cpplint 等)。

    WHY:
        AstrBot 可能由 ``pythonw.exe``(GUI subsystem,无控制台)启动。
        若 ``code_check`` / ``code_format`` 直接用 ``[sys.executable, "-m", "ruff", ...]``
        spawn,Rust runtime 会主动调 ``AllocConsole()`` 弹出临时控制台窗口
        来显示输出 — ``creationflags=CREATE_NO_WINDOW`` **无法阻止**这种
        子进程主动行为,结果就是用户看到的"cmd 黑框一闪而过"。

        修复:在 win32 上,显式选同目录的 ``python.exe``(CUI subsystem)作为
        解释器启动 CLI 子进程。CUI 进程从一开始就连接 console,不需要也不
        会主动 ``AllocConsole()``,黑框消失。

    Returns:
        str: CUI ``python.exe`` 绝对路径。
              - win32 + 找到 ``python.exe``: 同目录下的 ``python.exe``
              - 其他平台 / 找不到 ``python.exe``: 回退 ``sys.executable``
                (POSIX 上无 pythonw 概念,无需切换;venv 极端情况兜底)
    """
    if sys.platform != "win32":
        return sys.executable
    # pythonw.exe 与 python.exe 通常在同一目录,仅末段差 w
    candidate = os.path.join(os.path.dirname(sys.executable), "python.exe")
    if os.path.isfile(candidate):
        return candidate
    return sys.executable  # 兜底:venv/embed 等可能没有独立 python.exe


def run_cmd(
    cmd_args: list[str],
    cwd: str = "",
    timeout: int = 15,
    encoding: str = "utf-8",
) -> dict:
    """统一 subprocess.run 封装。

    返回:
        ok=True  → {"ok": True, "stdout": str, "stderr": str, "code": int}
        ok=False → {"ok": False, "error": str}

    WHY ``**_NO_WINDOW_KWARGS``:
        本 wrapper 是 es_search / git_worktrees 等多个工具的中央入口。
        修复 pythonw.exe(GUI subsystem)启动下**所有**走本函数 spawn 的子
        进程弹 cmd 黑窗,只在 wrapper 这一处加 flag 即可;
        真正的 5+ 个 caller 自动继承。详见模块顶部 ``_NO_WINDOW_KWARGS`` 注释。
    """
    if not cwd:
        cwd = "."
    try:
        result = subprocess.run(
            cmd_args,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding=encoding,
            errors="replace",
            # pythonw.exe 启动下抑制 cmd 黑窗;非 Windows 上为 {}
            **_NO_WINDOW_KWARGS,
        )
        return {
            "ok": result.returncode == 0,
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
            "code": result.returncode,
        }
    except FileNotFoundError:
        cmd_name = cmd_args[0] if cmd_args else "command"
        return {"ok": False, "error": f"{cmd_name} 未安装或不在 PATH 中"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"命令超时 ({timeout}s)"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def err_json(error: str) -> str:
    """生成错误 JSON 字符串。"""
    return json.dumps({"ok": False, "error": error}, ensure_ascii=False)


def unwrap(result: Any) -> str:
    """把工具函数返回的 dict 序列化为 JSON 字符串，供 FunctionTool.call 返回。

    - 含 proposal/options/evidence/next_call 协议字段 → 直接透传
    - 纯 ok:false → 包装为简洁错误
    - 纯 ok:true → 包装进 data 字段
    """
    if not isinstance(result, dict):
        return err_json(f"工具返回了非预期类型: {type(result).__name__}")
    if any(k in result for k in ("proposal", "options", "evidence", "next_call")):
        return json.dumps(result, ensure_ascii=False)
    if result.get("ok") is False:
        return err_json(result.get("error", "未知错误"))
    return json.dumps({"ok": True, "data": result}, ensure_ascii=False)


async def run_sync(func, *args, **kwargs):
    """在默认线程池中运行同步函数，避免阻塞 AstrBot 事件循环。"""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, lambda: func(*args, **kwargs))


def detect_console_encoding() -> str:
    """探测控制台/子进程输出编码。

    WHY: Windows 原生 CLI 工具（Everything/es.exe、cppcheck.exe 等）的 stdout
    遵循**系统 ANSI 代码页**，中文 Windows 通常是 cp936 (GBK)。Python 用 utf-8
    解码 GBK 字节流会产生  之类乱码；errors="replace" 也无法恢复原字符。
    必须用与外部进程输出**一致**的编码去解码。

    探测策略：
      1. locale.getpreferredencoding(False) —— 中文 Windows → cp936
      2. sys.getfilesystemencoding() —— 通常与 1 一致；某些容器返回 ascii
      3. ascii/us-ascii/ansi_x3.4-1968 → 强制 fallback 到 utf-8（避免真出现时解码失败）

    Returns:
        编码名称字符串，永远不会是 ascii/us-ascii（已 fallback）。
    """
    enc = ""
    try:
        enc = locale.getpreferredencoding(False) or ""
    except Exception:
        enc = ""
    if not enc or enc.lower() in ("ascii", "us-ascii", "ansi_x3.4-1968"):
        enc = sys.getfilesystemencoding() or "utf-8"
    if enc.lower() in ("ascii", "us-ascii", "ansi_x3.4-1968"):
        enc = "utf-8"
    return enc


def safe_decode_bytes(
    data: bytes | str,
    preferred: str | None = None,
    fallback: tuple[str, ...] = ("cp936", "gbk", "utf-8", "latin-1"),
) -> str:
    """安全解码字节/字符串，多次兜底。

    WHY: 即使 detect_console_encoding 返回正确编码，子进程的 stderr 中也可能混入
    其它编码（例如 UTF-8 BOM、GBK escape 序列）。先尝试 preferred，再用 fallback
    链逐个尝试；仍失败则用 errors="replace" 兜底，保证**永不解码崩溃**。

    Args:
        data: 字节或字符串（已是 str 时直接返回）。
        preferred: 首选编码；None 时用 detect_console_encoding()。
        fallback: 兜底编码链（按顺序尝试）。

    Returns:
        字符串。
    """
    if isinstance(data, str):
        return data
    if not isinstance(data, (bytes, bytearray)):
        return str(data)
    if preferred is None:
        preferred = detect_console_encoding()
    candidates: list[str] = []
    if preferred:
        candidates.append(preferred)
    for enc in fallback:
        if enc.lower() != (preferred or "").lower() and enc not in candidates:
            candidates.append(enc)
    for enc in candidates:
        try:
            return bytes(data).decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    # 全部失败：errors="replace" 兜底
    return bytes(data).decode(preferred or "utf-8", errors="replace")


# ── 文本编码探测链（单一真相源）────────────────────────
# v2.23.0 (2026-08-11): 从 tools/webapi/file_browser.py 上移，供
# file-browser / file-write / code_format 共用同一解码链。
# 顺序设计:
#   1. utf-8     : 主流,快路径(strict decode 一次性成功,无 fallback 开销)
#   2. cp936     : 中文 Windows ANSI 代码页 = GBK 超集
#   3. gbk       : GBK 严格模式(cp936 decode 失败时退一步)
#   4. gb18030   : 中国国家标准,GBK 超集,涵盖更多生僻字
#   5. latin-1   : 永远能解码(0x00-0xFF 一一对应),最后兜底
# 选用 cp936 在 gbk 之前:cp936 是 gbk 的超集,优先尝试覆盖更广的字符集;
# 同理 gb18030 排在 gbk 后(covers everything gbk can decode, plus more)。
_TEXT_ENCODING_CANDIDATES: tuple[str, ...] = (
    "utf-8",
    "cp936",
    "gbk",
    "gb18030",
    "latin-1",
)
_UTF8_BOM: bytes = b"\xef\xbb\xbf"


def _decode_text_bytes(raw: bytes) -> tuple[str, str]:
    """将原始字节解码为文本,返回 ``(content, encoding_name)``。

    与 ``_is_binary``(NUL 嗅探)配合使用:本函数假设 caller 已经确认
    raw 不含 NUL 字节(即不是真二进制)。

    解码策略:
      1. UTF-8 BOM (EF BB BF) → 剥离 BOM,encoding="utf-8-sig"
      2. 严格 UTF-8 → encoding="utf-8"
      3. cp936 (中文 Windows ANSI) → "cp936"
      4. gbk → "gbk"
      5. gb18030 (GBK 超集,含扩展字符) → "gb18030"
      6. latin-1 (永远能解) → "latin-1"

    Returns:
        ``(decoded_string, encoding_name)``。encoding_name 永远是非空
        字符串(latin-1 兜底保证)。
    """
    if raw.startswith(_UTF8_BOM):
        return raw[len(_UTF8_BOM) :].decode("utf-8"), "utf-8-sig"
    for enc in _TEXT_ENCODING_CANDIDATES:
        try:
            return raw.decode(enc), enc
        except (UnicodeDecodeError, LookupError):
            continue
    # 不可达:latin-1 永远 decode 成功;若 cp936/gbk 链整个误配,
    # safe_decode_bytes 兜底再试一次,带 errors="replace" 兜底
    return safe_decode_bytes(raw, preferred=detect_console_encoding()), "utf-8"


# ── 文本格式保持（编码 + 主导换行）──────────────────
# v2.23.2 (2026-08-11): 从 tools/webapi/file_write.py 上移,供
# file-write / docs POST / git-conflict-resolve 统一"保持原格式"写盘。


@dataclass(frozen=True)
class _TextFileFormat:
    """已有文本文件需要保持的字符编码和主导换行格式。"""

    encoding: str
    newline: str


_DEFAULT_TEXT_FILE_FORMAT = _TextFileFormat(encoding="utf-8", newline="\n")


def _detect_newline(text: str) -> str:
    """返回文本主导换行;数量相同时按 CRLF、LF、CR 的顺序选择。"""
    crlf_count = text.count("\r\n")
    without_crlf = text.replace("\r\n", "")
    candidates = (
        ("\r\n", crlf_count),
        ("\n", without_crlf.count("\n")),
        ("\r", without_crlf.count("\r")),
    )
    newline, count = max(candidates, key=lambda item: item[1])
    return newline if count else "\n"


def _detect_text_format(raw: bytes) -> _TextFileFormat:
    """按统一解码链探测已有文件编码和主导换行。"""
    text, encoding = _decode_text_bytes(raw)
    return _TextFileFormat(encoding=encoding, newline=_detect_newline(text))


def _encode_content(content: str, file_format: _TextFileFormat) -> bytes:
    """把前端文本转换为目标文件原有的换行和字符编码。"""
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    if file_format.newline != "\n":
        normalized = normalized.replace("\n", file_format.newline)
    return normalized.encode(file_format.encoding)


def proposal_reply(
    ok: bool,
    proposal: str,
    *,
    error: str = "",
    evidence: dict | None = None,
    options: list | None = None,
    next_call: dict | None = None,
    **extra,
) -> dict:
    """构建统一提案协议返回，供 LLM 在歧义/失败场景下推理。"""
    result: dict = {"ok": ok, "proposal": proposal, **extra}
    if error:
        result["error"] = error
    if evidence:
        result["evidence"] = evidence
    if options:
        result["options"] = options
    if next_call:
        result["next_call"] = next_call
    return result


# ─── Git worktree helpers (spec §2.3) ───────────────────────────────────
# Author: elecvoid243 @ 2026-06-18
# Spec: docs/superpowers/specs/2026-06-18-git-worktree-switcher-design.md


def _is_valid_ref_name(ref: str | None) -> bool:
    """Lightweight git ref-format validation.

    Allows: branch names, tag names, commit SHAs (short or full),
    HEAD~N / HEAD^ shortcuts. Rejects: empty, too long (>1024 chars),
    or containing characters that git's check-ref-format rejects:
    space, ~, ^, :, ?, *, [, \\, .., ending in .lock/-/.
    """
    if not ref or not isinstance(ref, str):
        return False
    if len(ref) > 1024:
        return False
    # Disallowed character set per git-check-ref-format rules.
    # Tilde / caret are normally forbidden, but HEAD~N / HEAD^ are git's
    # revision expressions and the spec/plan tests require them to pass
    # (see tests/test_helpers_worktree.py::test_valid_HEAD_shorthand).
    is_head_expr = ref == "HEAD" or ref.startswith("HEAD~") or ref.startswith("HEAD^")
    forbidden = set(
        " ~^:?*[\\\x00\x01\x02\x03\x04\x05\x06\x07"
        "\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f"
        "\x10\x11\x12\x13\x14\x15\x16\x17"
        "\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f"
    )
    if is_head_expr:
        forbidden -= {"~", "^"}
    if any(c in forbidden for c in ref):
        return False
    # Range-based disallowed characters
    if ".." in ref:
        return False
    # No leading dash
    if ref.startswith("-"):
        return False
    # No trailing characters
    if ref.endswith(".") or ref.endswith(".lock") or ref.endswith("/"):
        return False
    # No @{ in middle
    if "@{" in ref:
        return False
    return True


# Added by v2170impl on 2026-07-16 09:26 CST.
def _is_commit_ref(git_bin: str, directory: str, ref: str) -> bool:
    """Check whether ``ref`` resolves to a commit in ``directory``.

    ``^{commit}`` rejects refs that resolve only to trees or blobs, which is
    required by the v2.17.0 git-revert endpoint.
    """
    result = subprocess.run(
        [git_bin, "-C", directory, "rev-parse", "--verify", f"{ref}^{{commit}}"],
        capture_output=True,
        text=True,
        # pythonw.exe 启动下抑制 cmd 黑窗;非 Windows 上为 {}
        **_NO_WINDOW_KWARGS,
    )
    return result.returncode == 0
