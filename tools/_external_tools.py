"""Default paths for external tools bundled with AstrBot / sibling plugins.

Author: elecvoid243
Date: 2026-07-24
Updated: 2026-10-09  codegraph 默认安装位置改为优先同级插件 tc_memory 内置副本
"""

import sys
from pathlib import Path  # noqa: I001

from astrbot.core.utils.astrbot_path import get_astrbot_root

# 本插件所在目录的上一级 —— 即 astrbot/data/plugins。
# tc_memory 与本插件同级安装,故其内置 codegraph 用 plugins 目录相对定位。
# 用 absolute() 而非 resolve():不解析符号链接,即使本插件以符号链接
# 方式部署到 data/plugins,也能正确找到同级插件目录。
_PLUGINS_DIR = Path(__file__).absolute().parent.parent.parent

# tc_memory 插件内置的 codegraph 安装目录(优先默认)。
# 打包于 tc_memory 内的 standalone codegraph: data/plugins/astrbot_plugin_tc_memory/standalone/codegraph-win32-x64
_TC_MEMORY_CODEGRAPH_DIR = (
    _PLUGINS_DIR / "astrbot_plugin_tc_memory" / "standalone" / "codegraph-win32-x64"
)

# 旧默认位置:AstrBot 根目录 external_tools 下(向后兼容兜底)。
_ASTRBOT_CODEGRAPH_DIR = Path("external_tools") / "codegraph-win32-x64"

# 仅保留仍相对 AstrBot 根目录解析的工具(es / cppcheck)。
_EXTERNAL_TOOL_RELATIVE_PATHS = {
    "es_path": Path("external_tools") / "Everything" / "es.exe",
    "cppcheck_path": Path("external_tools") / "cppcheck" / "cppcheck.exe",
}


def _looks_like_codegraph_install(directory: Path) -> bool:
    """判断目录是否为可用的 codegraph 安装(含 bundled node 与入口 js)。

    与 detect_codegraph_launcher 的验证口径一致:Windows 认 node.exe,
    其他平台认 node;入口为 lib/dist/bin/codegraph.js 或根目录 codegraph.js。
    """
    if not directory.is_dir():
        return False
    node_exe = directory / ("node.exe" if sys.platform == "win32" else "node")
    if not node_exe.exists():
        return False
    entry = directory / "lib" / "dist" / "bin" / "codegraph.js"
    if not entry.exists():
        entry = directory / "codegraph.js"
    return entry.exists()


def codegraph_install_dir_default() -> str:
    """解析 codegraph 安装目录的默认值。

    优先级(存在且结构完整者优先):
    1. 同级插件 tc_memory 内置副本:
       <plugins_dir>/astrbot_plugin_tc_memory/standalone/codegraph-win32-x64
    2. AstrBot 根目录 external_tools 旧位置(向后兼容):
       <astrbot_root>/external_tools/codegraph-win32-x64
    两者都不可用时返回 tc_memory 路径作为向前默认值。
    """
    candidates = [
        _TC_MEMORY_CODEGRAPH_DIR,
        Path(get_astrbot_root()) / _ASTRBOT_CODEGRAPH_DIR,
    ]
    for candidate in candidates:
        if _looks_like_codegraph_install(candidate):
            return str(candidate)
    return str(candidates[0])


def external_tool_defaults() -> dict[str, str]:
    """Return bundled external-tool paths.

    es/cppcheck 相对 AstrBot 根目录;codegraph 单独走
    codegraph_install_dir_default() 的解析链。
    """
    root = Path(get_astrbot_root())
    defaults = {
        key: str(root / relative_path)
        for key, relative_path in _EXTERNAL_TOOL_RELATIVE_PATHS.items()
    }
    defaults["codegraph_install_dir"] = codegraph_install_dir_default()
    return defaults


def merge_external_tool_defaults(config: dict) -> dict:
    """Fill empty external-tool settings without overriding explicit values."""
    merged = dict(config)
    for key, value in external_tool_defaults().items():
        if merged.get(key) in (None, "", []):
            merged[key] = value
    return merged
