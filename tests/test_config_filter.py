"""_config_filter 配置过滤逻辑测试（迁移后：仅保留插件自有的 5 个工具）。"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools._config_filter import ALL_TOOL_NAMES, _TOOL_GROUPS, filter_enabled_tools  # noqa: E402


def test_empty_config_disables_all_tools():
    enabled, unknown = filter_enabled_tools(ALL_TOOL_NAMES, [])
    assert enabled == []
    assert unknown == set()


def test_none_config_disables_all_tools():
    enabled, unknown = filter_enabled_tools(ALL_TOOL_NAMES, None)
    assert enabled == []
    assert unknown == set()


def test_explicit_single_tool_enabled():
    enabled, unknown = filter_enabled_tools(ALL_TOOL_NAMES, ["code_check"])
    assert enabled == ["code_check"]
    assert unknown == set()


def test_explicit_multiple_tools_enabled_sorted():
    enabled, unknown = filter_enabled_tools(
        ALL_TOOL_NAMES, ["es_search", "code_check", "astrbot_file_compare"]
    )
    assert enabled == ["astrbot_file_compare", "code_check", "es_search"]
    assert unknown == set()


def test_unknown_tool_name_reported():
    enabled, unknown = filter_enabled_tools(
        ALL_TOOL_NAMES, ["code_check", "bogus_tool", "another_bogus"]
    )
    assert enabled == ["code_check"]
    assert unknown == {"bogus_tool", "another_bogus"}


def test_duplicate_tool_names_deduplicated():
    enabled, unknown = filter_enabled_tools(
        ALL_TOOL_NAMES, ["code_check", "code_check", "es_search", "es_search"]
    )
    assert enabled == ["code_check", "es_search"]
    assert unknown == set()


def test_file_compare_group_expands_to_file_compare():
    enabled, unknown = filter_enabled_tools(ALL_TOOL_NAMES, ["file_compare"])
    assert enabled == ["astrbot_file_compare"]
    assert unknown == set()


def test_removed_todo_and_file_remove_entries_are_unknown():
    """这两个工具迁入内核后，旧插件配置条目会提示 unknown。"""
    for name in ("todo_list", "todo_manage", "file_remove", "astrbot_file_remove"):
        enabled, unknown = filter_enabled_tools(ALL_TOOL_NAMES, [name])
        assert enabled == []
        assert name in unknown


def test_all_tool_names_excludes_group_aliases():
    assert "file_compare" not in ALL_TOOL_NAMES
    assert "todo_list" not in ALL_TOOL_NAMES
    assert "file_remove" not in ALL_TOOL_NAMES


def test_all_tool_names_contains_all_group_children():
    all_set = set(ALL_TOOL_NAMES)
    for group_name, children in _TOOL_GROUPS.items():
        missing = [c for c in children if c not in all_set]
        assert not missing, (
            f"组 `{group_name}` 包含不在 ALL_TOOL_NAMES 中的工具: {missing}"
        )


def test_all_tool_names_after_migration():
    assert set(ALL_TOOL_NAMES) == {
        "code_check",
        "code_format",
        "code_crap",
        "es_search",
        "astrbot_file_compare",
    }
