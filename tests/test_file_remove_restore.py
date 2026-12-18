"""FileRemoveTool turn-removal bookkeeping tests."""

from __future__ import annotations

from types import SimpleNamespace

from tools.function_tools.file_remove import _record_turn_removal


def _make_ctx(extra=None):
    return SimpleNamespace(
        context=SimpleNamespace(extra=extra if extra is not None else {})
    )


def test_record_turn_removal_ok():
    ctx = _make_ctx()
    _record_turn_removal(ctx, "D:/proj/a.txt", {"ok": True, "deleted": 1})
    entries = ctx.context.extra["changed_files"]
    assert len(entries) == 1
    assert entries[0]["kind"] == "remove"
    assert entries[0]["backup_id"] == ""
    assert entries[0]["runtime"] == "local"
    assert entries[0]["ts"] > 0
    assert entries[0]["path"].endswith("a.txt")


def test_record_turn_removal_failure_noop():
    ctx = _make_ctx()
    _record_turn_removal(ctx, "D:/proj/a.txt", {"ok": False, "error": "x"})
    assert ctx.context.extra.get("changed_files", []) == []


def test_record_turn_removal_context_without_extra():
    """A minimal context without extra must not raise."""

    ctx = SimpleNamespace(context=SimpleNamespace())
    _record_turn_removal(ctx, "D:/proj/a.txt", {"ok": True})
