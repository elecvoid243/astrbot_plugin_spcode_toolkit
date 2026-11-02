"""vivado-mcp 集成的纯函数工具集 (PR-1 2026-07-23)。

仿 tools/_codegraph_mcp.py 设计,提供:
- detect_vivado_launcher: 检测 vivado-mcp Python 包可用性
- find_vivado_executable: 查找 Vivado 工具链可执行文件 (三层 fallback)
- build_env: 构造透传给 MCP 子进程的环境变量 (VIVADO_PATH)
- normalize_path: Windows 反斜杠转正斜杠 (Tcl 兼容)
"""

from __future__ import annotations

import importlib.util
import logging
import os
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

# .venv-vivado/Scripts/python.exe 可运行性探测(--version)超时(秒)。
# 坏 launcher(base 解释器被删)立即返回 rc=103;5s 足够区分"慢"与"坏"。
_VIVADO_PYTHON_PROBE_TIMEOUT = 5


class VivadoNotFoundError(Exception):
    """找不到 Vivado 工具链。检查: 配置/系统 VIVADO_PATH/Vivado 默认安装路径。"""


def _python_usable(exe: str) -> bool:
    """探测 python 可执行能否真正运行(``--version`` 快速自检)。

    WHY: 与 code-format 的 ``_clang_format_usable`` 同类问题 ——
    ``.venv-vivado/Scripts/python.exe`` 只是 venv launcher 文件,base 解释器
    被删除后文件仍在但无法启动(rc=103 "No Python at ...")。``is_file()``
    只证明存在,不能证明可用;探测失败应回退当前解释器。
    """
    if not exe:
        return False
    try:
        r = subprocess.run(
            [exe, "--version"],
            capture_output=True,
            timeout=_VIVADO_PYTHON_PROBE_TIMEOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
    except Exception:
        return False
    if r.returncode != 0:
        return False
    return b"python" in (r.stdout or b"").lower()


def detect_vivado_launcher() -> dict | None:
    """跨平台检测 vivado-mcp 启动器。

    Returns:
        {"type": "stdio", "command": str, "args": list[str]} 或 None (未安装)。
        Prefers the isolated environment, then the current interpreter.
        隔离环境仅在 ``--version`` 探活通过时采用;坏 launcher(文件存在但
        base 解释器失效)跳过并回退当前解释器。
    """
    isolated_root = Path(__file__).resolve().parents[1] / ".venv-vivado"
    isolated_python = isolated_root / (
        "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
    )
    if isolated_python.is_file() and _python_usable(str(isolated_python)):
        return {
            "type": "stdio",
            "command": str(isolated_python),
            "args": ["-m", "vivado_mcp"],
        }
    if importlib.util.find_spec("vivado_mcp") is None:
        logger.warning(
            "Vivado MCP is unavailable; run python scripts/install_vivado_mcp.py in the plugin repository."
        )
        return None
    return {
        "type": "stdio",
        "command": sys.executable,
        "args": ["-m", "vivado_mcp"],
    }


def normalize_path(path: str) -> str:
    """Windows 反斜杠转正斜杠 (Tcl 兼容)。"""
    return path.replace("\\", "/")


def build_env(*, vivado_executable: str) -> dict[str, str]:
    """构造透传给 MCP 子进程的环境变量。

    Args:
        vivado_executable: spcode 配置的 Vivado 路径, 可空字符串。

    Returns:
        环境变量 dict, 为空字符串/不存在 → {} (让 vivado-mcp 自动检测);
        存在 → {"VIVADO_PATH": 正斜杠路径}
    """
    env: dict[str, str] = {}
    if vivado_executable and os.path.isfile(vivado_executable):
        env["VIVADO_PATH"] = normalize_path(vivado_executable)
    return env


def find_vivado_executable(*, configured: str = "") -> str:
    """查找 Vivado 工具链可执行文件路径 (三层 fallback)。

    优先级: configured > 系统 VIVADO_PATH env > vivado-mcp 内部 find_vivado()

    Args:
        configured: 来自 plugin._config["vivado_executable"], 可空。

    Returns:
        正斜杠格式的绝对路径。

    Raises:
        VivadoNotFoundError: 三层都找不到。
    """
    if configured and os.path.isfile(configured):
        return normalize_path(configured)
    env_path = os.environ.get("VIVADO_PATH", "")
    if env_path and os.path.isfile(env_path):
        return normalize_path(env_path)
    try:
        from vivado_mcp.config import find_vivado

        return find_vivado()
    except (FileNotFoundError, ImportError) as e:
        raise VivadoNotFoundError(
            f"未找到 Vivado 安装。请设置 VIVADO_PATH 环境变量, "
            f"或在 spcode 配置的 vivado_executable 字段填入 Vivado 路径。"
            f" (底层错误: {e})"
        ) from e
