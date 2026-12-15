"""function_tools 内部共享 helper — 统一 run_sync + record + err_json 模式。"""

from __future__ import annotations

import logging
import traceback
from pathlib import Path
from astrbot.core.agent.run_context import ContextWrapper
from astrbot.core.astr_agent_context import AstrAgentContext

from .._path_safety import is_path_safe
from .._helpers import err_json, run_sync, unwrap
from .._stats import _record


logger = logging.getLogger(__name__)


def tool_path_error(exc: OSError | ValueError) -> str:
    """Report failed path resolution without logging user-supplied paths.

    Args:
        exc: Exception raised while resolving a tool argument.

    Returns:
        The original tool error encoded as JSON.
    """
    logger.error(
        "Tool path resolution failed (%s)\n%s",
        type(exc).__name__,
        "".join(traceback.format_tb(exc.__traceback__)),
    )
    return err_json(str(exc))


async def record_and_run(name: str, fn, *args, err_prefix: str = "", **kwargs):
    """统一模板: _record → run_sync → unwrap,异常时 err_json 包装。

    适用于 code_check / es_search / file_remove / file_compare 这 4 个
    "调一次同步函数,返回 dict" 模式的工具。
    """
    _record(name)
    try:
        result = await run_sync(fn, *args, **kwargs)
        return unwrap(result)
    except Exception as e:
        prefix = f"{err_prefix} 失败: " if err_prefix else "失败: "
        return err_json(f"{prefix}{e}")


async def tool_path(context: ContextWrapper[AstrAgentContext], value: str) -> str:
    """Anchor a local tool argument before crossing the worker boundary.

    Args:
        context: Current AstrBot agent run.
        value: User-supplied path.

    Returns:
        Absolute path, retaining the final symlink for tools that reject links.

    Raises:
        PermissionError: The working directory or path is unavailable.
    """
    from astrbot.core.tools.computer_tools.util import workspace_root_for_context

    target = Path(value)
    if not target.is_absolute():
        if not value.strip() or target.anchor:
            raise PermissionError("Invalid relative path")
        target = await workspace_root_for_context(context) / target
    safe, reason = is_path_safe(target)
    if not safe:
        raise PermissionError(reason)
    return str(target)
