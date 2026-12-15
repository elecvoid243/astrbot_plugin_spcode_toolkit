"""Professional tools use the working directory of the actual agent run."""

from types import SimpleNamespace

import pytest
from astrbot.core.workspace import RunWorkspace

from tools.function_tools.file_diff import FileDiffTool


@pytest.mark.asyncio
async def test_compare_uses_current_worktree(tmp_path, monkeypatch):
    primary = tmp_path / "main"
    linked = tmp_path / "linked"
    for directory in (primary, linked):
        directory.mkdir()
        (directory / "before.txt").write_text("old")
        (directory / "after.txt").write_text(directory.name)
    monkeypatch.chdir(primary)
    context = SimpleNamespace(
        context=SimpleNamespace(
            context=None, event=None, run_workspace=RunWorkspace(primary, linked)
        )
    )
    result = await FileDiffTool().call(context, "before.txt", "after.txt")
    assert "+linked" in result
    assert "+main" not in result
