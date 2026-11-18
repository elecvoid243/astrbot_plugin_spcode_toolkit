"""codegraph 命令 handler(/codegraph init/uninit/set)(从 main.py 提取,PR-6 2026-06-23)。

公开 API:
    CodegraphManager(plugin) — 业务 manager,提供 4 个 async-gen handler:
        - init(event, directory)         /codegraph init <dir>
        - uninit(event, directory)       /codegraph uninit <dir>
        - set_project(event, directory)  /codegraph set <dir>
        - _init_or_uninit(...)           init/uninit 共享实现(内部 helper)

对应原 main.py:
    init/uninit  <-> _codegraph_init_or_uninit  (main.py:1015-1165)
    set_project  <-> _codegraph_set_project      (main.py:941-1013)
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent

from .._codegraph_mcp import (
    build_cli_launcher,
    detect_codegraph_launcher,
    resolve_project_path,
)
from .._helpers import _NO_WINDOW_KWARGS
from .._stdio_allowlist import ensure_stdio_command
from ..operation_progress import ProgressList
from ..operation_progress import finish as _progress_finish
from . import state as _state
from .bootstrap import build_mcp_cfg

# 成功消息前缀。init_silent 用它们反推本次走的是哪条子命令(mode),
# 与下面 yield 的文案是同一份常量,避免两处字面量漂移。
_INIT_DONE_PREFIX = "✅ codegraph 初始化完成"
_SYNC_DONE_PREFIX = "✅ codegraph 索引已更新"


class _CliTimeout(Exception):
    """codegraph CLI 调用超时(进程已 kill)。"""


def has_codegraph_index(project_dir: Path) -> bool:
    """目录下是否已有可用的 codegraph 索引。

    WHY: codegraph 1.6 的 `init` 在已初始化目录上只打印 "Already initialized"
    并以退出码 0 返回 —— 既不建库也不增量更新(实测 DB 的 size/mtime 不变),
    `init --force` 同样如此(`--force` 只解除 home / 文件系统根的保护)。
    真正的增量入口是 `sync`,全量重建是 `index`。判据与 CLI 内部
    `isInitialized()` 一致:必须有 `.codegraph/codegraph.db`,光有目录不算。
    """
    return (project_dir / ".codegraph" / "codegraph.db").is_file()


def _detect_mode(messages: list[str]) -> str | None:
    """从 init 的 yield 文案反推本次执行的子命令。

    返回 ``"sync"``(目录已有索引,走了增量更新)/ ``"init"``(新建索引)/
    ``None``(失败)。前缀常量与 :meth:`_init_or_uninit` 共用,改文案只需改常量。
    """
    if any(m.startswith(_SYNC_DONE_PREFIX) for m in messages):
        return "sync"
    if any(m.startswith(_INIT_DONE_PREFIX) for m in messages):
        return "init"
    return None


async def _run_codegraph_cli(
    launcher: dict, args: list[str], timeout: int
) -> tuple[int, str]:
    """执行一次 codegraph CLI,返回 (退出码, 输出文本)。

    Raises:
        FileNotFoundError: 启动器不可执行。
        _CliTimeout: 超过 ``timeout`` 秒(进程已 kill)。
    """
    proc = await asyncio.create_subprocess_exec(
        launcher["command"],
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        # pythonw.exe 启动下抑制 cmd 黑窗;非 Windows 上为 {}
        **_NO_WINDOW_KWARGS,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        try:
            await asyncio.wait_for(proc.wait(), timeout=5)
        except asyncio.TimeoutError:
            pass
        raise _CliTimeout from None
    # stderr 优先:codegraph 的错误分类关键词只出现在 stderr
    text = (stderr or stdout or b"").decode("utf-8", errors="replace").strip()
    return proc.returncode, text


class CodegraphManager:
    """codegraph 命令业务 manager。

    设计意图:
    - init / uninit 走同一个 _init_or_uninit(init flag 区分)
      (与 main.py 原版保持一致 — 避免拆分两个近似方法)
    - set_project 单独实现(逻辑与 init/uninit 完全不同)
    - 所有 handler 都是 async generator(用 yield 抛消息)
    - 状态(per-dir lock)走 tools.codegraph.state,不再回写 plugin 实例属性
    """

    def __init__(self, plugin) -> None:
        self._plugin = plugin

    async def init(self, event: AstrMessageEvent, directory: str):
        """/codegraph init <dir> 命令 handler。"""
        async for msg in self._init_or_uninit(event, directory, init=True):
            yield msg

    async def uninit(self, event: AstrMessageEvent, directory: str):
        """/codegraph uninit <dir> 命令 handler。"""
        async for msg in self._init_or_uninit(event, directory, init=False):
            yield msg

    async def set_project(self, event: AstrMessageEvent, directory: str):
        """`/codegraph set <dir>` 命令实现:修改 codegraph 的默认项目根目录。

        行为:
        1. 校验目录(必须存在)
        2. 更新 plugin._config["codegraph_project"]
        3. 如果 MCP server 正在跑,重启它以应用新的 --path 参数
        4. 后续 LLM 调用的 codegraph_explore 会以新项目为默认根
        """
        # 1. 路径校验(必须存在的目录)
        target = resolve_project_path(
            directory,
            init=True,
            user_blacklist=self._plugin._config.get("file_remove_blacklist") or [],
        )
        if isinstance(target, str):  # 错误消息
            yield event.plain_result(target)
            return

        target_str = str(target)
        # 2. 更新配置
        old = (self._plugin._config.get("codegraph_project") or "").strip()
        self._plugin._config["codegraph_project"] = target_str
        logger.info(f"codegraph_project: {old!r} → {target_str!r}")

        mgr = self._plugin.context.get_llm_tool_manager()
        mcp_running = "codegraph" in mgr.mcp_server_runtime

        # 3a. 如果 MCP 没在跑(可能 install_dir 未配置 / 验证失败),
        # 不重启,只更新 config;bootstrap 或下次重启会生效
        if not mcp_running:
            yield event.plain_result(
                f"✅ codegraph_project 已更新为: {target_str}\n"
                "   (MCP 当前未运行,新项目将在下次启动 codegraph MCP 时生效)"
            )
            return

        # 3b. MCP 在跑 → 重启以应用新 --path
        try:
            yield event.plain_result(
                f"🔄 正在重启 codegraph MCP 以应用新项目: {target_str}..."
            )
            await mgr.disable_mcp_server("codegraph", timeout=15)
        except Exception as e:
            logger.warning(f"codegraph MCP 关闭失败(可能 zombie 进程): {e}")
            # 继续尝试启动新实例

        # ── AstrBot v4.26.x (commit 3ce66576f / PR #9070) workaround ─────
        # `func_tool_manager.connect_and_lifecycle` 的 finally 用了
        # `asyncio.shield(self._terminate_mcp_client(name))`,这把 cleanup
        # 隔离在外层 cancel 之外,导致 disable 早退时旧 runtime 仍在
        # `_mcp_server_runtime` 里(等后台的 _terminate_mcp_client 跑完才
        # pop)。此时立刻 enable_mcp_server 会撞到 idempotent 检查里的
        # `ignoring this startup request` 短路,新 MCP 起不来。
        # 这里轮询等待旧 runtime 真正被 pop,最多 3s。
        for _ in range(30):
            if "codegraph" not in mgr.mcp_server_runtime:
                break
            await asyncio.sleep(0.1)
        else:
            logger.warning(
                "codegraph MCP 旧 runtime 在 3s 内未释放,后续 enable 仍可能"
                " 被 `ignoring this startup request` 短路(AstrBot #9070 副作用)"
            )

        try:
            cfg = build_mcp_cfg(self._plugin)
            if not cfg:
                yield event.plain_result(
                    f"⚠️ 已更新 codegraph_project,但无法构造新 MCP 配置"
                    f"(install_dir 可能已失效)。新值: {target_str}"
                )
                return
            if not ensure_stdio_command(cfg["command"]):
                yield event.plain_result(
                    "⚠️ codegraph MCP 启动命令未被 AstrBot 的 stdio 白名单放行,"
                    "已跳过重启(codegraph_project 已更新,详见日志)"
                )
                return
            await mgr.enable_mcp_server(
                name="codegraph",
                config=cfg,
                timeout=180,
            )
            _state.set_active_project_path(target_str)
            yield event.plain_result(
                f"✅ codegraph 已切换到新项目: {target_str}\n"
                "   后续 LLM 调用的 codegraph_explore 默认在此目录下操作"
                "(codegraph >= 1.5 默认仅暴露该工具)"
            )
            logger.info(f"codegraph MCP 已重启,新 --path: {target_str}")
        except Exception as e:
            logger.warning(f"codegraph MCP 重启失败: {e}")
            yield event.plain_result(
                f"❌ codegraph MCP 重启失败: {e}\n"
                f"   (codegraph_project 已更新为 {target_str},"
                f"重启 AstrBot 后生效)"
            )

    async def set_project_silent(
        self, event: AstrMessageEvent, directory: str
    ) -> dict:
        """``/codegraph set`` 的静默变体,供 webapi 端点调用(2026-08-06 引入)。

        迭代 :meth:`set_project` 收集全部 yield,不回传聊天框。每条消息
        经 :class:`ProgressList` 镜像到进度存储(若端点已 begin)。

        reason 判定约定(与 set_project 的 yield 文案耦合):
          - 首条消息以 ❌ 开头 → 路径校验失败(``path_invalid``)
          - 后续消息出现 ❌ → MCP 重启失败(``mcp_restart_failed``)
          - 无 ❌ → 成功
        若 set_project 的错误文案前缀变化,此处需同步。

        Returns:
            ``{ok, directory, substep_messages, reason, mcp_restarted}``
        """
        umo = event.unified_msg_origin
        messages = ProgressList(umo)
        async for msg in self.set_project(event, directory):
            messages.append(str(msg))
        first = messages[0] if messages else ""
        if first.startswith("❌"):
            reason: str | None = "path_invalid"
        elif any(m.startswith("❌") for m in messages):
            reason = "mcp_restart_failed"
        else:
            reason = None
        ok = reason is None
        _progress_finish(umo, ok=ok, reason=reason)
        return {
            "ok": ok,
            "directory": directory,
            "substep_messages": list(messages),
            "reason": reason,
            "mcp_restarted": any(
                m.startswith("✅ codegraph 已切换") for m in messages
            ),
        }

    async def init_silent(self, event: AstrMessageEvent, directory: str) -> dict:
        """``/codegraph init`` 的静默变体,供 webapi 端点调用(2026-09-08 引入)。

        迭代 :meth:`init` 收集全部 yield,不回传聊天框。每条消息经
        :class:`ProgressList` 镜像到进度存储(若端点已 begin),因此
        dashboard 的 ``⏳ 正在 初始化 codegraph 项目 ...`` 会出现在
        ``current_step`` 里。

        reason 判定约定(与 init 的 yield 文案耦合):
          - 出现"已有 codegraph 操作在跑" → ``busy``(per-dir lock 占用)
          - 出现"找不到 codegraph CLI" → ``cli_missing``
          - 首条消息以 ❌ 开头 → ``path_invalid``(路径校验先于 CLI 检测)
          - 其他消息出现 ❌ → ``codegraph_error``
          - 无 ❌ → 成功

        mode 判定(见 :func:`_detect_mode`):
          - 目录已有索引 → ``sync``(增量更新,不重建)
          - 目录无索引 → ``init``(新建索引)
          - 失败 → ``None``

        Returns:
            ``{ok, directory, substep_messages, reason, initialized, mode}``
            ``initialized`` 表示"索引已就绪",增量更新同样为 True;
            新建还是更新看 ``mode``。
        """
        umo = event.unified_msg_origin
        messages = ProgressList(umo)
        async for msg in self.init(event, directory):
            messages.append(str(msg))
        joined = "\n".join(messages)
        if "已有 codegraph 操作在跑" in joined:
            reason: str | None = "busy"
        elif "找不到 codegraph CLI" in joined:
            reason = "cli_missing"
        elif messages and messages[0].startswith("❌"):
            reason = "path_invalid"
        elif any(m.startswith("❌") for m in messages):
            reason = "codegraph_error"
        else:
            reason = None
        ok = reason is None
        _progress_finish(umo, ok=ok, reason=reason)
        return {
            "ok": ok,
            "directory": directory,
            "substep_messages": list(messages),
            "reason": reason,
            "initialized": any(m.startswith("✅") for m in messages),
            "mode": _detect_mode(messages),
        }

    async def _init_or_uninit(
        self,
        event: AstrMessageEvent,
        directory: str,
        *,
        init: bool,
    ):
        """init/uninit 共享实现(从 main.py:1015-1165 复制)。

        行为:
        1. 路径校验(init 要求目录下有代码文件,uninit 不要求)
        2. 找 codegraph CLI 启动器
        3. per-dir lock(防并发 init/uninit 写坏 .codegraph/)
        4. 异步执行 codegraph {init|sync|uninit} 命令
           —— init 且目录已有索引时改跑 sync(增量更新),见 has_codegraph_index
        5. 退出码处理 + 错误消息分类
        """
        # 1. 路径校验
        #    v2.9: init 时要求目录下至少存在一个代码文件(对齐 /agentsmd init);
        #    uninit 故意跳过此检查(允许对空目录 uninit,语义上无害)。
        target = resolve_project_path(
            directory,
            init=init,
            user_blacklist=self._plugin._config.get("file_remove_blacklist") or [],
            require_code_files=init,
        )
        if isinstance(target, str):  # 错误消息
            yield event.plain_result(target)
            return

        # 2. 找 codegraph CLI 启动器
        # WHY: CLI 与 MCP 启动共用安装目录优先级,避免操作不同的 codegraph 安装。
        install_dir = (
            self._plugin._config.get("codegraph_install_dir") or ""
        ).strip() or None
        mcp_cfg = detect_codegraph_launcher(install_dir=install_dir)
        cli_launcher = build_cli_launcher(mcp_cfg)
        if not cli_launcher:
            yield event.plain_result(
                "❌ 找不到 codegraph CLI,请配置 codegraph_install_dir,"
                "或在 tc_memory standalone / AstrBot external_tools 中部署 codegraph"
            )
            return

        # 3. 并发锁(防止同目录并发 init/uninit 把 .codegraph/ 写坏)
        target_str = str(target)
        lock = _state.get_dir_lock(target_str)
        if lock.locked():
            yield event.plain_result(
                f"⏳ 目录 {target_str} 已有 codegraph 操作在跑,请等待完成"
            )
            return
        async with lock:
            # 4. 选子命令并立即回应
            #    WHY: 已有索引时 `init` 是空操作(见 has_codegraph_index),
            #    要"更新"就必须走 sync;只有建库才用 init。
            existing_index = init and has_codegraph_index(target)
            sub = "sync" if existing_index else ("init" if init else "uninit")
            if existing_index:
                yield event.plain_result(
                    f"⏳ 正在 增量更新 codegraph 索引 {target_str}...\n"
                    f"   (仅同步变更文件;需全量重建请执行 codegraph index)"
                )
            else:
                action = "初始化" if init else "反初始化"
                yield event.plain_result(
                    f"⏳ 正在 {action} codegraph 项目 {target_str}...\n"
                    f"   (大型项目可能耗时数分钟,期间请勿重复执行)"
                )

            # 5. 异步执行
            cmd_args = cli_launcher["args"] + [sub, target_str]
            if not init:
                cmd_args.append("--force")

            try:
                returncode, err = await _run_codegraph_cli(
                    cli_launcher, cmd_args, 300
                )
            except FileNotFoundError as e:
                yield event.plain_result(f"❌ 启动 codegraph 失败: {e}")
                return
            except _CliTimeout:
                yield event.plain_result(f"❌ codegraph {sub} 超时(300s),已终止")
                return

            if returncode == 0:
                if existing_index:
                    yield event.plain_result(
                        f"{_SYNC_DONE_PREFIX}(增量): {target_str}\n"
                        f"   下一步:在对话中调用 codegraph_explore 使用索引"
                    )
                elif init:
                    yield event.plain_result(
                        f"{_INIT_DONE_PREFIX}: {target_str}\n"
                        f"   下一步:在对话中调用 codegraph_explore 使用索引"
                        f"(codegraph >= 1.5 默认仅暴露该工具)"
                    )
                else:
                    yield event.plain_result(
                        f"✅ codegraph 反初始化完成: {target_str}\n"
                        f"   (.codegraph/ 目录已删除)"
                    )
                return

            err_lower = err.lower()
            if init and not existing_index and (
                "already initialized" in err_lower or "exists" in err_lower
            ):
                # WHY 兜底到 sync 而非 --force: 预检与子进程之间可能有竞态
                # (别的进程刚建完索引),或 CLI 版本不同把"已初始化"当错误;
                # 无论哪种,`--force` 都不会重建索引,而 sync 才是增量入口。
                yield event.plain_result(
                    "⚠️ 目标目录已有 codegraph 索引,改用 sync 增量更新..."
                )
                try:
                    rc2, err2 = await _run_codegraph_cli(
                        cli_launcher,
                        cli_launcher["args"] + ["sync", target_str],
                        180,
                    )
                except FileNotFoundError as e:
                    yield event.plain_result(f"❌ 启动 codegraph sync 失败: {e}")
                    return
                except _CliTimeout:
                    yield event.plain_result("❌ codegraph sync 超时(180s),已终止")
                    return
                if rc2 == 0:
                    yield event.plain_result(
                        f"{_SYNC_DONE_PREFIX}(增量, sync 兜底): {target_str}"
                    )
                else:
                    yield event.plain_result(
                        f"❌ codegraph sync 失败(退出码 {rc2}):\n{err2[:1500]}"
                    )
            elif init and ("not found" in err_lower or "no such file" in err_lower):
                yield event.plain_result(
                    f"❌ 目录不存在: {target_str}\n   请先创建或检查路径"
                )
            elif (not init) and (
                "not initialized" in err_lower or "no .codegraph" in err_lower
            ):
                yield event.plain_result(
                    "ℹ️ 目标目录未初始化 codegraph(没有 .codegraph/),无需 uninit"
                )
            else:
                yield event.plain_result(
                    f"❌ codegraph {sub} 失败(退出码 {returncode}):\n{err[:1500]}"
                )
