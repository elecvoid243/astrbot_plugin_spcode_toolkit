"""Simulate one verified AstrBot plugin request in endpoint tests."""

from pathlib import Path

chat_origin: str | None = None
_root: Path | None = None


def select(umo: str, directory: str) -> None:
    global chat_origin, _root
    chat_origin = umo
    _root = Path(directory)


def reset() -> None:
    global chat_origin, _root
    chat_origin = None
    _root = None


async def require_chat_workspace(*, worktree: str | None = None) -> Path:
    assert _root is not None
    if worktree and Path(worktree) != _root:
        raise PermissionError("Unexpected checkout")
    return _root
