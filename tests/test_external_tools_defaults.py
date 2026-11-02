import sys


def _make_valid_codegraph_install(directory, platform=None):
    """构造一个可用的 codegraph 安装目录(bundled node + 入口 js)。"""
    platform = platform or sys.platform
    directory.mkdir(parents=True, exist_ok=True)
    (directory / ("node.exe" if platform == "win32" else "node")).write_bytes(b"")
    (directory / "lib" / "dist" / "bin").mkdir(parents=True, exist_ok=True)
    (directory / "lib" / "dist" / "bin" / "codegraph.js").write_bytes(b"")
    return directory


def test_external_tool_defaults_use_astrbot_root(monkeypatch, tmp_path):
    from tools import _external_tools

    monkeypatch.setattr(_external_tools, "get_astrbot_root", lambda: tmp_path)
    # 把 tc_memory 候选也指到 tmp_path 下且不创建 → 默认回落到 tc_memory 向前默认
    tc_dir = (
        tmp_path / "astrbot_plugin_tc_memory" / "standalone" / "codegraph-win32-x64"
    )
    monkeypatch.setattr(_external_tools, "_TC_MEMORY_CODEGRAPH_DIR", tc_dir)

    defaults = _external_tools.external_tool_defaults()

    assert defaults == {
        "es_path": str(tmp_path / "external_tools" / "Everything" / "es.exe"),
        "codegraph_install_dir": str(tc_dir),
        "cppcheck_path": str(tmp_path / "external_tools" / "cppcheck" / "cppcheck.exe"),
    }


def test_external_tool_defaults_do_not_override_explicit_config(monkeypatch, tmp_path):
    from tools import _external_tools

    monkeypatch.setattr(_external_tools, "get_astrbot_root", lambda: tmp_path)
    explicit = {
        "es_path": "D:/custom/es.exe",
        "codegraph_install_dir": "D:/custom/codegraph",
        "cppcheck_path": "D:/custom/cppcheck.exe",
    }

    merged = _external_tools.merge_external_tool_defaults(explicit)

    assert merged == explicit


def test_codegraph_default_prefers_tc_memory_bundled(monkeypatch, tmp_path):
    """tc_memory 内置副本存在时,即使 external_tools 也有,仍优先 tc_memory。"""
    from tools import _external_tools

    tc_dir = (
        tmp_path / "astrbot_plugin_tc_memory" / "standalone" / "codegraph-win32-x64"
    )
    _make_valid_codegraph_install(tc_dir)
    root = tmp_path / "astrbot_root"
    _make_valid_codegraph_install(root / "external_tools" / "codegraph-win32-x64")
    monkeypatch.setattr(_external_tools, "get_astrbot_root", lambda: str(root))
    monkeypatch.setattr(_external_tools, "_TC_MEMORY_CODEGRAPH_DIR", tc_dir)

    assert _external_tools.codegraph_install_dir_default() == str(tc_dir)


def test_codegraph_default_falls_back_to_astrbot_external_tools(
    monkeypatch, tmp_path
):
    """tc_memory 副本缺失/不可用时,回退 AstrBot 根目录 external_tools 旧位置。"""
    from tools import _external_tools

    tc_dir = (
        tmp_path / "astrbot_plugin_tc_memory" / "standalone" / "codegraph-win32-x64"
    )
    root = tmp_path / "astrbot_root"
    astrbot_dir = root / "external_tools" / "codegraph-win32-x64"
    _make_valid_codegraph_install(astrbot_dir)
    monkeypatch.setattr(_external_tools, "get_astrbot_root", lambda: str(root))
    monkeypatch.setattr(_external_tools, "_TC_MEMORY_CODEGRAPH_DIR", tc_dir)

    assert _external_tools.codegraph_install_dir_default() == str(astrbot_dir)


def test_codegraph_default_returns_tc_memory_when_neither_usable(monkeypatch, tmp_path):
    """两处都不可用时,返回 tc_memory 路径作为向前默认值。"""
    from tools import _external_tools

    tc_dir = (
        tmp_path / "astrbot_plugin_tc_memory" / "standalone" / "codegraph-win32-x64"
    )
    root = tmp_path / "astrbot_root"
    monkeypatch.setattr(_external_tools, "get_astrbot_root", lambda: str(root))
    monkeypatch.setattr(_external_tools, "_TC_MEMORY_CODEGRAPH_DIR", tc_dir)

    assert _external_tools.codegraph_install_dir_default() == str(tc_dir)


def test_codegraph_default_ignores_partial_tc_memory_install(monkeypatch, tmp_path):
    """tc_memory 副本目录存在但缺 node/入口 js(不完整安装)→ 不算可用,走兜底。"""
    from tools import _external_tools

    tc_dir = (
        tmp_path / "astrbot_plugin_tc_memory" / "standalone" / "codegraph-win32-x64"
    )
    tc_dir.mkdir(parents=True)
    (tc_dir / "node.exe").write_bytes(b"")  # 缺 codegraph.js
    root = tmp_path / "astrbot_root"
    astrbot_dir = root / "external_tools" / "codegraph-win32-x64"
    _make_valid_codegraph_install(astrbot_dir)
    monkeypatch.setattr(_external_tools, "get_astrbot_root", lambda: str(root))
    monkeypatch.setattr(_external_tools, "_TC_MEMORY_CODEGRAPH_DIR", tc_dir)

    assert _external_tools.codegraph_install_dir_default() == str(astrbot_dir)
