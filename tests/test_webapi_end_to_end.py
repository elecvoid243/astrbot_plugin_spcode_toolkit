"""End-to-end smoke test for the spcode webapi surface.

The Dashboard talks to AstrBot via the 24 ``/spcode/*`` HTTP endpoints
registered by :func:`tools.webapi.register_webapi_routes`.  This
test exercises the route table and each handler in isolation:

* All handlers are present, callable, and accept the
  ``plugin`` positional + keyword args documented in their
  signatures.
* The ``_wrap`` adapter pulls the right values out of a fake
  Starlette/Quart ``request`` and forwards them.
* ``register_webapi_routes`` is idempotent and defensive — a
  broken endpoint is logged but does not abort the others.

The tests use a plain :class:`unittest.mock.MagicMock` for
``plugin``; handler-specific state is set up inline.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from tools.webapi import HANDLERS, ROUTES, _wrap, register_webapi_routes

# === All 6 handlers are present and call-return-dict =====================


def _make_minimal_plugin() -> MagicMock:
    """Plugin mock with the attributes most handlers touch."""
    plugin = MagicMock()
    plugin._config = {
        "codegraph_enabled": False,
        "git_path": "",
    }
    return plugin


# file_browser.handle reads ``path`` from ``web.request`` directly (legacy
# pattern: it predates the ``_wrap`` adapter's kwargs injection).  Exercising
# it requires a starlette/quart ``request`` contextvar; the dedicated
# ``tests/test_file_browser.py`` already covers that path in isolation.
#
# git_log.handle reads ``n/ref/path/author/since/until`` from ``web.request.query``
# directly (because _wrap only injects umo/worktree/...; query-string filters
# like n=20&author=foo are handled inline).  The dedicated
# ``tests/test_git_log.py`` covers the full path with monkeypatched web.request.
_SKIP_FILE_BROWSER = frozenset(
    {
        "handle_get_file_browser",
        "handle_get_git_log",  # PR-2 (2026-06-24)
        "handle_get_git_show",  # v3.8 (2026-06-25)
        "handle_get_git_file",  # spec B (2026-07-11) — uses web.request.query inline
        "handle_get_git_file_diff",  # v2.30.0 (2026-10-06) — uses web.request.query inline
        "handle_post_btw",  # v2.20 (2026-07-17) — 需要 body 形参(_wrap 注入)
        # 2026-09-08: terminal 系列 handler 的 umo 是必填位置参数
        # (``handle_status(plugin, umo)``),无参 smoke 调用会 TypeError;
        # 覆盖在 tests/test_terminal_webapi.py。
        "handle_post_terminal_start",
        "handle_post_terminal_input",
        "handle_post_terminal_interrupt",
        "handle_post_terminal_stop",
        "handle_get_terminal_stream",
        "handle_get_terminal_status",
    }
)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "handler_name",
    sorted(set(HANDLERS.keys()) - _SKIP_FILE_BROWSER),
)
async def test_handler_callable_returns_dict(handler_name: str) -> None:
    """Every handler in :data:`HANDLERS` can be awaited with a mock
    plugin and returns a dict-shaped object (possibly an error envelope,
    或 ``_JSONResponseCompat`` — starlette-compatible 双面体)。
    """
    from tools.webapi._helpers import _JSONResponseCompat

    plugin = _make_minimal_plugin()
    handler = HANDLERS[handler_name]
    # We pass empty kwargs so handlers fall through to their default
    # (no-umo / no-worktree / no-scope) branches.
    result = await handler(plugin)
    assert isinstance(result, (dict, _JSONResponseCompat)), (
        f"{handler_name} returned {type(result)!r}"
    )


def test_file_browser_handler_excluded_from_smoke() -> None:
    """Pin the exclusion so we notice if a refactor enables plain calls."""
    assert "handle_get_file_browser" not in (set(HANDLERS.keys()) - _SKIP_FILE_BROWSER)


def test_git_log_handler_excluded_from_smoke() -> None:
    """Pin the exclusion (PR-2): git_log uses web.request.query inline."""
    assert "handle_get_git_log" not in (set(HANDLERS.keys()) - _SKIP_FILE_BROWSER)


def test_git_show_handler_excluded_from_smoke() -> None:
    """Pin the exclusion (v3.8): git_show uses web.request.query inline."""
    assert "handle_get_git_show" not in (set(HANDLERS.keys()) - _SKIP_FILE_BROWSER)


def test_btw_handler_excluded_from_smoke() -> None:
    """v2.20: handle_post_btw 需要 body 形参,smoke parametrize 自动调
    handler(plugin) 无 body 会触发 TypeError (body is keyword-only)。"""
    assert "handle_post_btw" not in (set(HANDLERS.keys()) - _SKIP_FILE_BROWSER)


def test_routes_table_covers_all_endpoints() -> None:
    routes = {entry[0] for entry in ROUTES}
    assert routes == {
        "/spcode/host-file-write",
        "/spcode/host-file-manage",
        "/spcode/git-diff",
        "/spcode/git-diff/file",  # v2.32.0 渐进式加载(单文件按需 patch)
        "/spcode/git-diff/full",  # v2.32.0 渐进式加载(提交对话框全量)
        "/spcode/git-status",  # v2.13 (2026-06-24)
        "/spcode/git-log",  # PR-2 (2026-06-24)
        "/spcode/git-show",  # v3.8 (2026-06-25)
        "/spcode/git-stats",  # v2.21 (2026-07-18)
        "/spcode/git-stage",  # PR-3 (2026-06-24)
        "/spcode/git-unstage",  # PR-4 (2026-06-24)
        "/spcode/git-commit",  # PR-5 (2026-06-24)
        "/spcode/file-browser",
        "/spcode/file-binary",  # 2026-07-22 — 原始字节流(供 BinaryPreview)
        "/spcode/file-restore",
        "/spcode/file-discard-hunk",  # v2.16.0 (2026-07-06)
        "/spcode/codegraph-status",  # v2.14.x (2026-06-28)
        # ── v2.20 (2026-07-17) — POST /spcode/btw ──
        "/spcode/btw",  # v2.20 btw endpoint (顺便问问)
        "/spcode/file-search",  # v2.15.0 (2026-07-02)
        "/spcode/file-name-search",  # v2.15.0 (2026-07-02)
        "/spcode/git-file",  # spec B (2026-07-11)
        "/spcode/git-file-diff",  # v2.30.0 (2026-10-06) — 任意两版本单文件比较
        "/spcode/git-file-export",  # v2.31.0 (2026-10-06) — 历史版本导出到临时文件
        "/spcode/docs",  # spec B (2026-07-11)
        # ── v2.17.0 (2026-07-15) PR-B ~ PR-G 新增 6 端点 ──
        "/spcode/git-init",  # v2.17.0 PR-B
        "/spcode/git-branches",  # v2.17.0 PR-C GET
        "/spcode/git-branch-create",  # v2.17.0 PR-D
        "/spcode/git-branch-delete",  # v2.17.0 PR-E
        "/spcode/git-branch-switch",  # v2.17.0 PR-F
        "/spcode/git-revert",  # v2.17.0 PR-G
        "/spcode/git-reset",  # v2.27.0 (2026-09-09) 重置当前分支到指定 commit
        "/spcode/git-repo-check",  # v2.18.0 (2026-07-16)
        "/spcode/file-write",  # 2026-07-17 (workspace file editor)
        "/spcode/file-rename",  # 2026-07-18 (workspace file editor)
        "/spcode/file-remove",  # 2026-07-18 (workspace file editor)
        "/spcode/file-remove/restore",  # 2026-09-14 回收站恢复(be03cc7 补登)
        "/spcode/vivado-status",  # PR-4 (2026-07-23)
        # ── v2.22.0+ 冲突/合并系列(此前漏记,2026-08-06 对账补登) ──
        "/spcode/git-merge",
        "/spcode/git-cherry-pick",
        "/spcode/git-conflict-status",
        "/spcode/git-conflict-resolve",
        "/spcode/git-conflict-continue",
        "/spcode/git-conflict-abort",
        "/spcode/git-pull",
        "/spcode/git-push",
        "/spcode/git-remote-set-url",
        "/spcode/git-remotes",  # 2026-08-16 — 列出 remote (GET)
        "/spcode/git-remote-remove",  # 2026-08-16 — 删除 remote (POST)
        "/spcode/code-check",
        "/spcode/code-format",
        "/spcode/git-commit-amend",
        "/spcode/git-tag-create",  # 2026-09-12 创建轻量 tag(提交对话框打 tag)
        "/spcode/git-squash",  # 2026-08-03
        # ── 2026-08-06 静默操作系列 ──
        "/spcode/codegraph-set",
        "/spcode/operation-progress",
        # ── 2026-08-20 / 2026-08-21 ──
        "/spcode/git-stash",
        "/spcode/git-stash-pop",
        "/spcode/git-stash-drop",
        # ── 2026-09-01 终端系列 ──
        "/spcode/terminal/start",
        "/spcode/terminal/stream",
        "/spcode/terminal/input",
        "/spcode/terminal/interrupt",
        "/spcode/terminal/stop",
        "/spcode/terminal/status",
        # ── 2026-09-08 codegraph init/update ──
        "/spcode/codegraph-init",
    }
    # Methods sanity:
    methods = [m for entry in ROUTES for m in entry[1]]
    assert (
        methods.count("GET") == 21
    )  # +git-diff/file +git-diff/full (渐进式加载,v2.32.0)
    assert (
        methods.count("POST") == 45
    )  # +terminal 4 +codegraph-init +git-reset +git-tag-create +file-remove/restore +git-file-export
    assert methods.count("PATCH") == 1
    assert methods.count("DELETE") == 1


class TestV217NewEndpointsSmoke:
    """v2.17.0 6 个新端点的 smoke 验证(纯 import + route 检查)。

    spec §6.4 端到端烟囱测试:每个新端点被注册到 ROUTES 表 + handler
    模块可正确 import。handler 的实质逻辑在专属 test file
    (``tests/test_git_*``) 验证。
    """

    @staticmethod
    def _route_paths() -> set[str]:
        from tools.webapi import ROUTES

        return {r[0] for r in ROUTES}

    def test_git_init_route_registered(self) -> None:
        from tools.webapi import git_init
        from tools.webapi import ROUTES  # noqa: F401  (consistency)

        assert git_init.handle is not None
        assert "/spcode/git-init" in self._route_paths()

    def test_git_branches_route_registered(self) -> None:
        from tools.webapi import git_branches

        assert git_branches.handle is not None
        assert "/spcode/git-branches" in self._route_paths()

    def test_git_branch_create_route_registered(self) -> None:
        from tools.webapi import git_branch_create

        assert git_branch_create.handle is not None
        assert "/spcode/git-branch-create" in self._route_paths()

    def test_git_branch_delete_route_registered(self) -> None:
        from tools.webapi import git_branch_delete

        assert git_branch_delete.handle is not None
        assert "/spcode/git-branch-delete" in self._route_paths()

    def test_git_branch_switch_route_registered(self) -> None:
        from tools.webapi import git_branch_switch

        assert git_branch_switch.handle is not None
        assert "/spcode/git-branch-switch" in self._route_paths()

    def test_git_revert_route_registered(self) -> None:
        from tools.webapi import git_revert

        assert git_revert.handle is not None
        assert "/spcode/git-revert" in self._route_paths()


class TestGitRemoteSyncEndpointsSmoke:
    """2026-08-12 git pull/push/remote-set-url route registration smoke."""

    @staticmethod
    def _route_paths() -> set[str]:
        from tools.webapi import ROUTES

        return {route[0] for route in ROUTES}

    def test_git_pull_route_registered(self) -> None:
        from tools.webapi import git_pull

        assert git_pull.handle is not None
        assert "/spcode/git-pull" in self._route_paths()

    def test_git_push_route_registered(self) -> None:
        from tools.webapi import git_push

        assert git_push.handle is not None
        assert "/spcode/git-push" in self._route_paths()

    def test_git_remote_set_url_route_registered(self) -> None:
        from tools.webapi import git_remote_set_url

        assert git_remote_set_url.handle is not None
        assert "/spcode/git-remote-set-url" in self._route_paths()


class TestCodeToolsEndpointsSmoke:
    """2026-08-12 code-check/code-format route registration smoke."""

    @staticmethod
    def _route_paths() -> set[str]:
        from tools.webapi import ROUTES

        return {route[0] for route in ROUTES}

    def test_code_check_route_registered(self) -> None:
        from tools.webapi import code_check

        assert code_check.handle is not None
        assert "/spcode/code-check" in self._route_paths()

    def test_code_format_route_registered(self) -> None:
        from tools.webapi import code_format

        assert code_format.handle is not None
        assert "/spcode/code-format" in self._route_paths()


class TestGitCommitAmendEndpointSmoke:
    """2026-08-13 git-commit-amend route registration smoke."""

    @staticmethod
    def _route_paths() -> set[str]:
        from tools.webapi import ROUTES

        return {route[0] for route in ROUTES}

    def test_git_commit_amend_route_registered(self) -> None:
        from tools.webapi import git_commit_amend

        assert git_commit_amend.handle is not None
        assert "/spcode/git-commit-amend" in self._route_paths()


class TestGitRemotesEndpointsSmoke:
    """2026-08-16 git-remotes / git-remote-remove route registration smoke."""

    @staticmethod
    def _route_paths() -> set[str]:
        from tools.webapi import ROUTES

        return {entry[0] for entry in ROUTES}

    def test_git_remotes_route_registered(self) -> None:
        from tools.webapi import git_remotes

        assert git_remotes.handle is not None
        assert "/spcode/git-remotes" in self._route_paths()

    def test_git_remote_remove_route_registered(self) -> None:
        from tools.webapi import git_remote_remove

        assert git_remote_remove.handle is not None
        assert "/spcode/git-remote-remove" in self._route_paths()


# === _wrap adapter ====================================================


@pytest.mark.asyncio
async def test_wrap_injects_umo_from_get_query(monkeypatch) -> None:
    """GET 路径:``_wrap`` 从 ``web.request.query`` 读取 ``umo``。"""
    from astrbot.api import web
    from tests.conftest import make_web_request_mock

    captured: dict = {}

    async def handler(plugin, *, umo=None):  # type: ignore[no-untyped-def]
        captured["umo"] = umo
        return {"status": "ok"}

    mock_req = make_web_request_mock(query={"umo": "abc:1"})
    mock_req.method = "GET"
    monkeypatch.setattr(web, "request", mock_req)

    view = _wrap(handler, plugin=None)
    await view()
    assert captured["umo"] == "abc:1"


@pytest.mark.asyncio
async def test_wrap_injects_umo_from_post_body(monkeypatch) -> None:
    """POST 路径:``_wrap`` 从 ``web.request.json()`` 读取 ``umo``。"""
    from astrbot.api import web
    from tests.conftest import make_web_request_mock

    captured: dict = {}

    async def handler(plugin, *, umo=None):  # type: ignore[no-untyped-def]
        captured["umo"] = umo
        return {"status": "ok"}

    mock_req = make_web_request_mock()

    async def _json(default=None):  # type: ignore[no-untyped-def]
        return {"umo": "xyz:2"}

    mock_req.method = "POST"
    mock_req.json = _json
    monkeypatch.setattr(web, "request", mock_req)

    view = _wrap(handler, plugin=None)
    await view()
    assert captured["umo"] == "xyz:2"


@pytest.mark.asyncio
async def test_wrap_injects_scope_with_default(monkeypatch) -> None:
    """GET 缺省 scope → 注入 ``"unstaged"``。"""
    from astrbot.api import web
    from tests.conftest import make_web_request_mock

    captured: dict = {}

    async def handler(plugin, *, scope=None):  # type: ignore[no-untyped-def]
        captured["scope"] = scope
        return {"status": "ok"}

    mock_req = make_web_request_mock(query={})
    mock_req.method = "GET"
    monkeypatch.setattr(web, "request", mock_req)

    view = _wrap(handler, plugin=None)
    await view()
    assert captured["scope"] == "unstaged"


# === _wrap adapter — real framework call pattern ======================
# v3.7 regression: AstrBot's registered_web_api dispatcher invokes the
# wrapped handler as ``view_func(**path_values)`` — no positional
# ``request`` argument.  The previous _wrap tried to pull ``request``
# from ``args[0]`` and silently got ``None``, so every POST endpoint
# (git-stage / git-unstage / git-commit) received ``body=None`` and
# returned ``invalid_body``.  These tests pin down the framework
# contract: ``_wrap`` must read the request from
# ``astrbot.api.web.request`` (the Quart-style proxy bound by the
# framework's ``bind_request_context``), regardless of how the caller
# invokes the wrapper.


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["POST", "PATCH", "DELETE"])
async def test_wrap_post_body_via_web_request(monkeypatch, method) -> None:
    """POST with body — framework calls ``view()`` with no positional args.

    ``_wrap`` must read body from ``web.request.json()`` and forward
    body / umo / worktree as kwargs to the handler.
    """
    from astrbot.api import web
    from tests.conftest import make_web_request_mock

    captured: dict = {}

    async def handler(plugin, *, body=None, umo=None, worktree=None):  # type: ignore[no-untyped-def]
        captured["body"] = body
        captured["umo"] = umo
        captured["worktree"] = worktree
        return {"status": "ok"}

    payload = {
        "files": ["a.py", "b.py"],
        "umo": "abc:1",
        "worktree": "feat/x",
    }

    async def _json(default=None):  # type: ignore[no-untyped-def]
        return payload

    mock_req = make_web_request_mock()
    mock_req.method = method
    mock_req.json = _json
    monkeypatch.setattr(web, "request", mock_req)

    view = _wrap(handler, plugin=None)
    # Real framework call pattern — no positional args.
    await view()

    assert captured["body"] == payload
    assert captured["umo"] == "abc:1"
    assert captured["worktree"] == "feat/x"


@pytest.mark.asyncio
async def test_wrap_get_query_via_web_request(monkeypatch) -> None:
    """GET with query — framework calls ``view()`` with no positional args.

    ``_wrap`` must read umo/worktree/scope/path from ``web.request.query``.
    """
    from astrbot.api import web
    from tests.conftest import make_web_request_mock

    captured: dict = {}

    async def handler(plugin, *, umo=None, worktree=None, scope=None):  # type: ignore[no-untyped-def]
        captured["umo"] = umo
        captured["worktree"] = worktree
        captured["scope"] = scope
        return {"status": "ok"}

    mock_req = make_web_request_mock(
        query={"umo": "u:m", "worktree": "feat/y", "scope": "staged"},
    )
    mock_req.method = "GET"
    monkeypatch.setattr(web, "request", mock_req)

    view = _wrap(handler, plugin=None)
    await view()

    assert captured["umo"] == "u:m"
    assert captured["worktree"] == "feat/y"
    assert captured["scope"] == "staged"


# === register_webapi_routes ===========================================


def test_register_webapi_routes_once_per_operation() -> None:
    plugin = MagicMock()
    register_webapi_routes(plugin)
    assert plugin.context.register_web_api.call_count == 68


def test_register_webapi_routes_continues_on_failure() -> None:
    """A single failure must not abort the rest of the loop."""

    plugin = MagicMock()
    call_count = 0

    def _maybe_fail(*args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal call_count
        call_count += 1
        if call_count == 3:
            raise RuntimeError("simulated failure")

    plugin.context.register_web_api.side_effect = _maybe_fail

    register_webapi_routes(plugin)
    assert call_count == 68


@pytest.mark.asyncio
async def test_wrap_post_umo_falls_back_to_query(
    monkeypatch,
    tmp_path,
) -> None:
    """E2E:_wrap 对 POST 的 umo 支持 query 兜底。

    回归(2026-09-16):前端 worktree 管理组合式函数只把 umo 放在 ``?umo=``
    上,而 _wrap 此前对 POST 只读 body → handler 收到 umo=None → preflight
    回退到"最近加载的项目",于是 A 会话点创建却建到了 B 会话的仓库里。
    这里锁定"body 优先、query 兜底"的契约。
    """
    from astrbot.api import web
    from tests.conftest import make_web_request_mock
    from tools.webapi import _wrap

    captured: dict = {}

    async def stub_handle(plugin, *, body=None, umo=None, worktree=None):  # type: ignore[no-untyped-def]
        captured["umo"] = umo
        captured["worktree"] = worktree
        return {"status": "ok", "data": {"reason": None}}

    async def _json(default=None):  # type: ignore[no-untyped-def]
        # 组合式函数发的 body:不含 umo
        return {"path": str(tmp_path / "x"), "branch": "feat"}

    mock_req = make_web_request_mock(query={"umo": "sess-A:1", "worktree": "/wt/a"})
    mock_req.method = "POST"
    mock_req.json = _json
    monkeypatch.setattr(web, "request", mock_req)

    await _wrap(stub_handle, plugin=None)()

    assert captured["umo"] == "sess-A:1"
    assert captured["worktree"] == "/wt/a"


@pytest.mark.asyncio
async def test_wrap_post_umo_body_wins_over_query(
    monkeypatch,
    tmp_path,
) -> None:
    """E2E:POST 的 umo 同时出现时,body 优先于 query。"""
    from astrbot.api import web
    from tests.conftest import make_web_request_mock
    from tools.webapi import _wrap

    captured: dict = {}

    async def stub_handle(plugin, *, body=None, umo=None, worktree=None):  # type: ignore[no-untyped-def]
        captured["umo"] = umo
        return {"status": "ok", "data": {"reason": None}}

    async def _json(default=None):  # type: ignore[no-untyped-def]
        return {"umo": "from-body"}

    mock_req = make_web_request_mock(query={"umo": "from-query"})
    mock_req.method = "POST"
    mock_req.json = _json
    monkeypatch.setattr(web, "request", mock_req)

    await _wrap(stub_handle, plugin=None)()

    assert captured["umo"] == "from-body"


# ─── v2.16.0 (2026-07-06) file-discard-hunk ───────────────────────


def test_handlers_dict_has_discard_hunk_entry() -> None:
    """HANDLERS 表应包含 handle_post_file_discard_hunk(v2.16.0)。"""
    assert "handle_post_file_discard_hunk" in HANDLERS


@pytest.mark.asyncio
async def test_wrap_injects_body_for_post(monkeypatch) -> None:
    """POST 路径:_wrap 为声明 body 的 handler 注入 JSON body。"""
    from astrbot.api import web
    from tests.conftest import make_web_request_mock

    captured: dict = {}

    async def handler(plugin, *, body=None):  # type: ignore[no-untyped-def]
        captured["body"] = body
        return {"status": "ok"}

    payload = {
        "file": "src/app.py",
        "patch_text": "diff --git a/src/app.py b/src/app.py\n",
    }

    async def _json(default=None):  # type: ignore[no-untyped-def]
        return payload

    mock_req = make_web_request_mock(query={})
    mock_req.method = "POST"
    mock_req.json = _json
    monkeypatch.setattr(web, "request", mock_req)

    view = _wrap(handler, plugin=None)
    await view()

    assert captured["body"] == payload
