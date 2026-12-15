"""Account-backed Chat consumers over the existing Web API handlers."""

from pathlib import Path
from typing import Any

from .._path_safety import is_path_safe

CHAT_FIELDS: dict[str, set[str]] = {
    "host-file-write": {
        "umo",
        "path",
        "content",
        "base_revision",
        "encoding",
        "newline",
    },
    "host-file-manage": {"umo", "path", "operation", "new_name"},
    "operation-progress": {"umo", "worktree"},
    "git-diff": {"limit", "offset", "path", "scope", "umo", "worktree"},
    "git-diff/file": {"limit", "offset", "path", "scope", "umo", "worktree"},
    "git-diff/full": {"limit", "offset", "path", "scope", "umo", "worktree"},
    "git-status": {"umo", "worktree"},
    "git-log": {
        "all",
        "topo",
        "author",
        "grep",
        "n",
        "path",
        "ref",
        "since",
        "umo",
        "until",
        "worktree",
    },
    "git-branches": {"umo", "worktree"},
    "git-branch-create": {"force", "name", "start_point", "umo", "worktree"},
    "git-branch-delete": {"force", "name", "umo", "worktree"},
    "git-branch-switch": {
        "create",
        "detach",
        "force",
        "name",
        "start_point",
        "umo",
        "worktree",
    },
    "git-revert": {"no_edit", "ref", "umo", "worktree"},
    "git-reset": {"mode", "ref", "umo", "worktree"},
    "git-squash": {"commits", "message", "umo", "worktree"},
    "git-repo-check": {"path", "umo", "worktree"},
    "git-show": {"full_patch", "max_files", "path", "ref", "umo", "worktree"},
    "git-stats": {
        "max_commits",
        "ref",
        "since",
        "top_files",
        "umo",
        "until",
        "worktree",
    },
    "git-init": {"worktree", "bare", "force", "initial_branch", "path", "umo"},
    "git-stage": {"all", "files", "umo", "worktree"},
    "git-unstage": {"all", "files", "umo", "worktree"},
    "git-commit": {"message", "umo", "worktree"},
    "git-commit-amend": {"message", "umo", "worktree"},
    "git-tag-create": {"rev", "tag", "umo", "worktree"},
    "file-browser": {"etag", "path", "scope", "umo", "worktree"},
    "file-binary": {"path", "scope", "ref", "umo", "worktree"},
    "file-search": {
        "case_sensitive",
        "context_chars",
        "glob_filter",
        "max_results",
        "path_filter",
        "pattern",
        "regex",
        "umo",
        "worktree",
    },
    "file-name-search": {
        "case_sensitive",
        "glob_filter",
        "max_results",
        "path_filter",
        "pattern",
        "regex",
        "umo",
        "worktree",
    },
    "file-restore": {"file", "umo", "worktree"},
    "file-discard-hunk": {"file", "patch_text", "scope", "umo", "worktree"},
    "btw": {"umo", "prompt", "provider_id"},
    "git-file": {"path", "ref", "umo", "worktree"},
    "git-file-diff": {"from", "path", "to", "umo", "worktree"},
    "git-file-export": {"path", "ref", "umo", "worktree"},
    "docs": {"content", "new_path", "path", "umo", "worktree"},
    "file-write": {"content", "path", "umo", "worktree"},
    "file-rename": {"new_name", "path", "umo", "worktree"},
    "file-remove": {"path", "umo", "worktree"},
    "git-merge": {"ff_only", "message", "no_ff", "source", "squash", "umo", "worktree"},
    "git-cherry-pick": {"mainline", "ref", "umo", "worktree"},
    "git-conflict-status": {"umo", "worktree"},
    "git-conflict-resolve": {
        "all",
        "choice",
        "content",
        "file",
        "hunks",
        "index",
        "resolution",
        "umo",
        "worktree",
    },
    "git-conflict-continue": {"message", "umo", "worktree"},
    "git-conflict-abort": {"umo", "worktree"},
    "git-pull": {"branch", "ff_only", "rebase", "remote", "umo", "worktree"},
    "git-push": {"branch", "remote", "remote_branch", "umo", "worktree"},
    "git-remote-set-url": {"remote", "umo", "url", "worktree"},
    "git-remotes": {"umo", "worktree"},
    "git-remote-remove": {"remote", "umo", "worktree"},
    "git-stash": {"index", "message", "umo", "worktree"},
    "git-stash-pop": {"index", "message", "umo", "worktree"},
    "git-stash-drop": {"index", "message", "umo", "worktree"},
    "code-check": {"fix", "linter", "path", "umo", "worktree"},
    "code-format": {"check", "path", "umo", "worktree"},
    "terminal/start": {"cwd", "shell", "umo"},
    "terminal/stream": {"cursor", "session_id", "umo"},
    "terminal/input": {"chars", "session_id", "umo"},
    "terminal/interrupt": {"session_id", "umo"},
    "terminal/stop": {"session_id", "umo"},
    "terminal/status": {"umo"},
}


async def authorize_chat_consumer(route: str, request: Any) -> None:
    """Constrain the actual plugin workspace and paths of an owned Chat call.

    Args:
        route: Exact consumer operation registered by this version.
        request: Host request carrying a server-verified account and chat origin.

    Raises:
        PermissionError: A field, origin, runtime directory or path is unavailable.

    """
    if route not in CHAT_FIELDS:
        raise PermissionError("This extension is not a Chat consumer")
    body = (
        await request.json(default={})
        if request.method in {"POST", "PATCH", "DELETE"}
        else {}
    )
    if not isinstance(body, dict):
        raise PermissionError("Unsupported extension fields")
    query = dict(request.query.items())
    if (set(body) | set(query)) - CHAT_FIELDS[route]:
        raise PermissionError("Unsupported extension fields")
    for key in set(body) & set(query):
        if str(body[key]) != str(query[key]):
            raise PermissionError("Conflicting extension fields")
    values = {**query, **body}
    umo = values.get("umo")
    if umo != request.chat_origin:
        raise PermissionError("Resource is unavailable")
    # Terminal manager operations verify both the owner UMO and terminal ID.
    # Operation progress is already keyed only by this UMO.
    if route in {
        "operation-progress",
        "terminal/stream",
        "terminal/input",
        "terminal/interrupt",
        "terminal/stop",
        "terminal/status",
    }:
        return
    root = await request.require_chat_workspace(worktree=values.get("worktree"))
    if route == "terminal/start":
        await request.require_chat_workspace(values.get("cwd"))
    if route in {"git-init", "git-repo-check"}:
        await request.require_chat_workspace(values.get("path"))
    if request.account.role == "admin" and route in {
        "file-browser",
        "file-binary",
        "host-file-write",
        "host-file-manage",
    }:
        return
    for key in (
        "path",
        "file",
        "new_path",
        "path_filter",
        "cwd",
        "directory",
    ):
        value = values.get(key)
        if value in (None, ""):
            continue
        if not isinstance(value, str) or "\x00" in value:
            raise PermissionError("Invalid extension path")
        candidate = Path(value)
        target = (candidate if candidate.is_absolute() else root / candidate).resolve()
        safe, _ = is_path_safe(str(target))
        if not safe or not target.is_relative_to(root):
            raise PermissionError("Path is outside the owned workspace")
    files = values.get("files", [])
    if not isinstance(files, list):
        raise PermissionError("Invalid file list")
    for value in files:
        if not isinstance(value, str):
            raise PermissionError("Invalid file path")
        target = (root / value).resolve()
        safe, _ = is_path_safe(str(target))
        if not safe or not target.is_relative_to(root):
            raise PermissionError("Path is outside the owned workspace")
