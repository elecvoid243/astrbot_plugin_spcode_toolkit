"""Register the professional SPCode operations."""

from __future__ import annotations

import inspect
import logging
import traceback
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from main import SPCodeToolkit

from . import (
    code_check,  # 2026-08-12 — POST code-check
    code_format,  # 2026-08-12 — POST code-format
    codegraph_init,  # 2026-09-08 静默初始化/更新 codegraph 索引 (POST /spcode/codegraph-init)
    codegraph_set,  # 2026-08-06 静默切换 codegraph 项目 (POST /spcode/codegraph-set)
    codegraph_status,  # v2.14.x (2026-06-28)
    git_pull,  # 2026-08-12 — POST git-pull
    git_push,  # 2026-08-12 — POST git-push
    git_remote_remove,  # 2026-08-16 — POST git-remote-remove
    git_remote_set_url,  # 2026-08-12 — POST git-remote-set-url
    operation_progress,  # 2026-08-06 静默操作实时进度 (GET /spcode/operation-progress)
    vivado_status,  # PR-4 2026-07-23
)

logger = logging.getLogger(__name__)

# (route, methods, handler, desc) — registration order is stable
ROUTES: list[tuple[str, list[str], Callable, str]] = [
    (
        "/spcode/codegraph-set",  # 2026-08-06 静默切换 codegraph 默认项目
        ["POST"],
        codegraph_set.handle,
        "静默切换 codegraph 默认项目(供 dashboard 调用)",
    ),
    (
        "/spcode/codegraph-init",  # 2026-09-08 静默初始化/更新 codegraph 索引
        ["POST"],
        codegraph_init.handle,
        "静默初始化/更新 codegraph 索引(供 dashboard 调用)",
    ),
    (
        "/spcode/operation-progress",  # 2026-08-06 静默操作实时进度
        ["GET"],
        operation_progress.handle,
        "查询静默操作实时进度(供 dashboard 轮询)",
    ),
    (
        "/spcode/codegraph-status",  # v2.14.x (2026-06-28)
        ["GET"],
        codegraph_status.handle,
        "获取 codegraph MCP 运行状态(供 dashboard 显示)",
    ),
    (
        "/spcode/vivado-status",  # PR-4 2026-07-23
        ["GET"],
        vivado_status.handle,
        "获取 vivado MCP 运行状态快照(供 dashboard 显示)",
    ),
    (
        "/spcode/git-pull",  # 2026-08-12
        ["POST"],
        git_pull.handle,
        "git pull --no-edit（支持 ff_only / rebase，禁交互认证）",
    ),
    (
        "/spcode/git-push",  # 2026-08-12
        ["POST"],
        git_push.handle,
        "git push（无 upstream 时自动 -u 设置 upstream）",
    ),
    (
        "/spcode/git-remote-set-url",  # 2026-08-12
        ["POST"],
        git_remote_set_url.handle,
        "upsert git remote URL（存在则 set-url，不存在则 add）",
    ),
    (
        "/spcode/git-remote-remove",  # 2026-08-16
        ["POST"],
        git_remote_remove.handle,
        "删除已配置 git remote",
    ),
    (
        "/spcode/code-check",  # 2026-08-12
        ["POST"],
        code_check.handle,
        "对 repo 内单文件执行 code_check（ruff/cppcheck/clang-format）",
    ),
    (
        "/spcode/code-format",  # 2026-08-12
        ["POST"],
        code_format.handle,
        "对 repo 内单文件执行 code_format（默认写回，check=true 预览）",
    ),
]

# 旧方法名 -> 新模块级 handler (for back-compat / introspection)
HANDLERS: dict[str, Callable] = {
    "handle_get_codegraph_status": codegraph_status.handle,  # v2.14.x (2026-06-28)
    "handle_get_vivado_status": vivado_status.handle,  # PR-4 2026-07-23
    "handle_post_git_pull": git_pull.handle,  # 2026-08-12
    "handle_post_git_push": git_push.handle,  # 2026-08-12
    "handle_post_git_remote_set_url": git_remote_set_url.handle,  # 2026-08-12
    "handle_post_git_remote_remove": git_remote_remove.handle,  # 2026-08-16
    "handle_post_code_check": code_check.handle,  # 2026-08-12
    "handle_post_code_format": code_format.handle,  # 2026-08-12
}


def _wrap(
    handler: Callable, plugin: SPCodeToolkit, route: str | None = None
) -> Callable:
    """Adapt a handler to the ``view_handler`` interface.

    Reads request fields from ``astrbot.api.web.request`` — the
    Quart-style proxy bound by AstrBot's ``bind_request_context`` for
    the lifetime of the request.  Individual endpoint modules can
    declare keyword-only parameters and the adapter forwards matching
    values from the request:

    * ``umo``             — GET  ``query.umo``  /  POST ``body.umo``
    * ``worktree``        — GET  ``query.worktree``  /  POST ``body.worktree``
                            (same body-first / query-fallback rule)
    * ``scope``           — GET  ``query.scope`` (default ``"unstaged"``)
    * ``path``            — GET  ``query.path`` (default ``""``)
    * ``if_none_match``   — GET  ``headers.If-None-Match``
    * ``body``            — POST parsed JSON body (as dict)

    The wrapped callable accepts arbitrary positional/keyword args but
    ignores them — the framework invokes it as
    ``view_func(**path_values)`` (no positional request).  The
    plugin is closed over so the adapter stays a regular ``async def``.

    Note:
        v3.7.1 — Previously the adapter tried to pull a FastAPI
        ``Request`` from ``args[0]`` / ``kwargs["request"]``.  The
        framework never passes one (it binds the request via
        ``bind_request_context``), so ``request`` was always ``None``
        and every POST handler received ``body=None`` → ``invalid_body``.
        Switched to ``web.request`` so the adapter works regardless of
        how the caller invokes the wrapper.
    """
    sig = inspect.signature(handler)
    accepts = set(sig.parameters) - {"plugin"}

    async def view(*_args: Any, **_kwargs: Any) -> Any:
        if getattr(plugin, "_webapi_active", True) is False:
            return {"status": "error", "message": "spcode is disabled", "data": None}
        # Late import: ``astrbot.api.web`` requires the plugin runtime
        # to be initialised.  Importing at module scope would break
        # unit tests that mock ``web.request`` before ``register_webapi_routes``
        # is called.
        from astrbot.api import web

        if route in CHAT_FIELDS:
            if not isinstance(getattr(web.request, "chat_origin", None), str):
                return web.error_response("An owned chat is required", status_code=403)
            from ._chat_access import authorize_chat_consumer

            try:
                await authorize_chat_consumer(route, web.request)
            except (OSError, RuntimeError, ValueError) as exc:
                logger.error(
                    "Chat authorization failed (%s)\n%s",
                    type(exc).__name__,
                    "".join(traceback.format_tb(exc.__traceback__)),
                )
                return web.error_response(str(exc), status_code=403)

        has_body = web.request.method in ("POST", "PATCH", "DELETE")
        call_kwargs: dict[str, Any] = {}

        # Parse the JSON body once for mutating requests — used by umo,
        # worktree and body injection below.
        body: dict = {}
        if has_body and (accepts & {"umo", "worktree", "body"}):
            body = (await web.request.json(default={})) or {}

        if "umo" in accepts:
            if has_body:
                call_kwargs["umo"] = (
                    body.get("umo") or web.request.query.get("umo") or None
                )
            else:
                call_kwargs["umo"] = web.request.query.get("umo") or None

        if "worktree" in accepts:
            if has_body:
                # Same body-first / query-fallback rule as ``umo`` above.
                call_kwargs["worktree"] = body.get("worktree") or (
                    web.request.query.get("worktree")
                )
            else:
                call_kwargs["worktree"] = web.request.query.get("worktree")

        if "scope" in accepts:
            call_kwargs["scope"] = web.request.query.get("scope") or "unstaged"

        if "path" in accepts:
            call_kwargs["path"] = web.request.query.get("path", "").strip()

        if "if_none_match" in accepts:
            call_kwargs["if_none_match"] = web.request.headers.get("if-none-match")

        if "body" in accepts:
            call_kwargs["body"] = body

        return await handler(plugin, **call_kwargs)

    from ._chat_access import CHAT_FIELDS

    if route in CHAT_FIELDS:
        view.__astrbot_chat_guard__ = "spcode-owned-workspace-v2"
    return view


def register_webapi_routes(plugin: SPCodeToolkit) -> None:
    """Register the extension's enabled Web API handlers.

    Args:
        plugin: Initialized SPCode instance.
    """
    for route, methods, handler, desc in ROUTES:
        try:
            plugin.context.register_web_api(
                route=route,
                view_handler=_wrap(handler, plugin, route.removeprefix("/spcode/")),
                methods=methods,
                desc=desc,
            )
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("注册 spcode %s web API 失败: %s", route, exc)


__all__ = [
    "ROUTES",
    "HANDLERS",
    "_wrap",
    "register_webapi_routes",
    "code_check",  # 2026-08-12
    "code_format",  # 2026-08-12
    "codegraph_init",  # 2026-09-08
    "codegraph_status",  # v2.14.x (2026-06-28)
    "git_pull",  # 2026-08-12
    "git_push",  # 2026-08-12
    "git_remote_remove",  # 2026-08-16
    "git_remote_set_url",  # 2026-08-12
    "vivado_status",  # PR-4 2026-07-23
]
