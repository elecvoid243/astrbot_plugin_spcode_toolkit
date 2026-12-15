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
    btw,  # v2.20 (2026-07-17) - 一次性独立 LLM 请求(顺便问问)
    code_check,  # 2026-08-12 — POST code-check
    code_format,  # 2026-08-12 — POST code-format
    codegraph_init,  # 2026-09-08 静默初始化/更新 codegraph 索引 (POST /spcode/codegraph-init)
    codegraph_set,  # 2026-08-06 静默切换 codegraph 项目 (POST /spcode/codegraph-set)
    codegraph_status,  # v2.14.x (2026-06-28)
    docs_crud,  # spec B (2026-07-11): POST/PATCH/DELETE /spcode/docs
    file_binary,  # 2026-07-22: GET /spcode/file-binary(原始字节,供 BinaryPreview)
    file_browser,
    file_discard_hunk,  # v2.16.0 (2026-07-06)
    file_name_search,  # v2.15.0 (2026-07-02)
    file_remove,  # 2026-07-18: POST /spcode/file-remove(删除文件)
    file_remove_restore,  # 2026-09-14: POST /spcode/file-remove/restore(回收站恢复)
    file_rename,  # 2026-07-18: POST /spcode/file-rename(同目录重命名)
    file_restore,
    file_search,  # v2.15.0 (2026-07-02)
    file_write,  # 2026-07-17: POST /spcode/file-write(通用文本覆写)
    git_branch_create,  # v2.17.0 (2026-07-16) — PR-D POST endpoint
    git_branch_delete,  # v2.17.0 (2026-07-16) — PR-E POST endpoint
    git_branch_switch,  # v2.17.0 (2026-07-16) — PR-F POST endpoint
    git_branches,  # v2.17.0 (2026-07-16) — PR-C GET endpoint
    git_cherry_pick,  # v2.22.0 (2026-07-28)
    git_commit,
    git_commit_amend,  # 2026-08-13 — POST git-commit-amend
    git_conflict_abort,  # v2.22.0 (2026-07-28)
    git_conflict_continue,  # v2.22.0 (2026-07-28)
    git_conflict_resolve,  # v2.22.0 (2026-07-28)
    git_conflict_status,  # v2.22.0 (2026-07-28)
    git_diff,
    git_file,  # spec B (2026-07-11): GET /spcode/git-file
    git_file_diff,  # v2.30.0 (2026-10-06): GET /spcode/git-file-diff
    git_file_export,  # v2.31.0 (2026-10-06): POST /spcode/git-file-export
    git_init,  # v2.17.0 (2026-07-16) - PR-B POST endpoint
    git_log,
    git_merge,  # v2.22.0 (2026-07-28)
    git_pull,  # 2026-08-12 — POST git-pull
    git_push,  # 2026-08-12 — POST git-push
    git_remote_remove,  # 2026-08-16 — POST git-remote-remove
    git_remote_set_url,  # 2026-08-12 — POST git-remote-set-url
    git_remotes,  # 2026-08-16 — GET git-remotes
    git_repo_check,  # v2.18.0 (2026-07-16) - GET git 仓库探测
    git_reset,  # v2.27.0 (2026-09-09) — POST git-reset (SourceTree 式重置)
    git_revert,  # v2.17.0 (2026-07-16) - PR-G POST endpoint
    git_show,
    git_squash,  # 2026-08-03 - POST git-squash (HEAD 锚定连续压缩)
    git_stage,
    git_stash,  # 2026-08-21 — GET/POST git-stash (stash 列表 + stash push -u)
    git_stats,
    git_status,
    git_tag_create,  # 2026-09-12 — POST git-tag-create(提交对话框打 tag)
    git_unstage,
    host_file_write,
    host_file_manage,
    operation_progress,  # 2026-08-06 静默操作实时进度 (GET /spcode/operation-progress)
    terminal,  # 2026-09-01: 终端子页面 (POST/GET /spcode/terminal/*)
    vivado_status,  # PR-4 2026-07-23
)

logger = logging.getLogger(__name__)

# (route, methods, handler, desc) — registration order is stable
ROUTES: list[tuple[str, list[str], Callable, str]] = [
    (
        "/spcode/host-file-manage",
        ["POST"],
        host_file_manage.handle,
        "Manage a single host file",
    ),
    (
        "/spcode/host-file-write",
        ["POST"],
        host_file_write.handle,
        "Save a host text file against its revision",
    ),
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
        "/spcode/git-diff",
        ["GET"],
        git_diff.handle,
        "获取已加载项目的 git 变更元数据(分页,含状态/增减行数,不含 patch)",
    ),
    (
        "/spcode/git-diff/file",  # v2.32.0 (2026-10-25) 渐进式加载
        ["GET"],
        git_diff.handle_file,
        "按需获取单个变更文件的 git diff patch(≤256KB,scope 感知)",
    ),
    (
        "/spcode/git-diff/full",  # v2.32.0 (2026-10-25) 提交对话框用
        ["GET"],
        git_diff.handle_full,
        "获取完整 git diff patch(1MB 上限,提交对话框 AI commit message 用)",
    ),
    (
        "/spcode/git-status",  # v2.13 (2026-06-24)
        ["GET"],
        git_status.handle,
        "获取已加载项目的 git 工作区状态(branch/upstream/staged/unstaged/untracked)",
    ),
    (
        "/spcode/git-log",
        ["GET"],
        git_log.handle,
        "获取已加载项目的 git 历史(8 字段标准粒度)",
    ),
    (
        "/spcode/git-branches",  # v2.17.0 (2026-07-16) — PR-C
        ["GET"],
        git_branches.handle,
        "列出已加载项目的本地和远程分支",
    ),
    (
        "/spcode/git-branch-create",  # v2.17.0 (2026-07-16) — PR-D
        ["POST"],
        git_branch_create.handle,
        "git branch <name> (从当前 HEAD 拉新分支)",
    ),
    (
        "/spcode/git-branch-delete",  # v2.17.0 (2026-07-16) — PR-E
        ["POST"],
        git_branch_delete.handle,
        "git branch -d/-D (硬禁 current branch)",
    ),
    (
        "/spcode/git-branch-switch",  # v2.17.0 (2026-07-16) — PR-F
        ["POST"],
        git_branch_switch.handle,
        "git switch <name> (支持 create/detach/force 跨字段)",
    ),
    (
        "/spcode/git-revert",  # v2.17.0 (2026-07-16) — PR-G
        ["POST"],
        git_revert.handle,
        "git revert <ref> --no-edit (自动生成回滚 commit)",
    ),
    (
        "/spcode/git-reset",  # v2.27.0 (2026-09-09)
        ["POST"],
        git_reset.handle,
        "git reset --soft/--mixed/--hard <ref>(重置当前分支到指定 commit)",
    ),
    (
        "/spcode/git-squash",  # 2026-08-03
        ["POST"],
        git_squash.handle,
        "git reset --soft <oldest>^ + commit (压缩 HEAD 起连续 N 条提交)",
    ),
    (
        "/spcode/git-repo-check",  # v2.18.0 (2026-07-16)
        ["GET"],
        git_repo_check.handle,
        "判断已加载项目是否为 git 仓库(解耦自 git-branches preflight 第 5 步)",
    ),
    (
        "/spcode/git-show",  # v3.8 (2026-06-25)
        ["GET"],
        git_show.handle,
        "查看给定 ref 修改的文件列表 (name-status + numstat)",
    ),
    (
        "/spcode/git-stats",  # v2.21 (2026-07-18)
        ["GET"],
        git_stats.handle,
        "获取已加载项目的变更统计(按日聚合 + 热点文件,供 stats 面板调用)",
    ),
    (
        "/spcode/git-init",  # v2.17.0 (2026-07-15)
        ["POST"],
        git_init.handle,
        "在已存在空目录上 git init(独立 preflight,无 umo 解析)",
    ),
    (
        "/spcode/git-stage",
        ["POST"],
        git_stage.handle,
        "git add(指定文件 or all,互斥)",
    ),
    (
        "/spcode/git-unstage",
        ["POST"],
        git_unstage.handle,
        "git reset HEAD(指定文件 or all,互斥)",
    ),
    (
        "/spcode/git-commit",
        ["POST"],
        git_commit.handle,
        "git commit(严格最小,仅 message)",
    ),
    (
        "/spcode/git-commit-amend",  # 2026-08-13
        ["POST"],
        git_commit_amend.handle,
        "修改当前 HEAD 提交信息（拒绝 staged / merge commit / 冲突中）",
    ),
    (
        "/spcode/git-tag-create",  # 2026-09-12
        ["POST"],
        git_tag_create.handle,
        "创建轻量 tag（提交对话框顺带打 tag,rev 默认 HEAD）",
    ),
    (
        "/spcode/file-browser",
        ["GET"],
        file_browser.handle,
        "读取文件内容或列出单层目录",
    ),
    (
        "/spcode/file-binary",  # 2026-07-22: 原始字节流(供 BinaryPreview)
        ["GET"],
        file_binary.handle,
        "读取白名单文件(PDF/DOCX/XLSX/CSV/MD)的原始字节,支持 ?ref= 历史版本",
    ),
    (
        "/spcode/file-search",  # v2.15.0 (2026-07-02)
        ["POST"],
        file_search.handle,
        "在已加载项目(指定 worktree)内按内容搜索文件",
    ),
    (
        "/spcode/file-name-search",  # v2.15.0 (2026-07-02)
        ["POST"],
        file_name_search.handle,
        "在已加载项目(指定 worktree)内按文件名(basename)匹配文件",
    ),
    (
        "/spcode/file-restore",
        ["POST"],
        file_restore.handle,
        "恢复工作区中某一文件相对 index 的改动",
    ),
    (
        "/spcode/file-remove/restore",  # 2026-09-14
        ["POST"],
        file_remove_restore.handle,
        "从系统回收站恢复被 astrbot_file_remove 删除的文件",
    ),
    (
        "/spcode/file-discard-hunk",  # v2.16.0 (2026-07-06)
        ["POST"],
        file_discard_hunk.handle,
        "按 hunk 丢弃工作区改动(unified diff 文本入参,git apply --reverse)",
    ),
    (
        "/spcode/codegraph-status",  # v2.14.x (2026-06-28)
        ["GET"],
        codegraph_status.handle,
        "获取 codegraph MCP 运行状态(供 dashboard 显示)",
    ),
    (
        "/spcode/btw",  # v2.20 (2026-07-17)
        ["POST"],
        btw.handle,
        "一次性独立 LLM 请求(顺便问问): 复用当前会话历史(命中 prefix cache),不回写历史,无工具,纯文本输出",
    ),
    (
        "/spcode/git-file",  # spec B (2026-07-11)
        ["GET"],
        git_file.handle,
        "获取 ref 下某文件的完整内容(blob),供 dashboard 文档管理子页面",
    ),
    (
        "/spcode/git-file-diff",  # v2.30.0 (2026-10-06) — 任意两版本单文件比较
        ["GET"],
        git_file_diff.handle,
        "单文件任意两版本比较(from→to patch + from 侧全文,供历史面板叠加视图)",
    ),
    (
        "/spcode/git-file-export",  # v2.31.0 (2026-10-06) — 历史版本导出到临时文件
        ["POST"],
        git_file_export.handle,
        "把 <ref>:<path> 的 blob 导出到 data/temp/git-history/<sha7>/,返回绝对路径供打开",
    ),
    (
        "/spcode/docs",  # spec B (2026-07-11) — create / upsert
        ["POST"],
        docs_crud.handle_post_docs,
        "创建或覆盖 docs 文件(写到工作区,后续走 Git Diff 提交)",
    ),
    (
        "/spcode/docs",  # spec B (2026-07-11) — rename
        ["PATCH"],
        docs_crud.handle_patch_docs,
        "重命名 docs 文件(纯文件系统 mv,git 后续识别 rename)",
    ),
    (
        "/spcode/docs",  # spec B (2026-07-11) — delete
        ["DELETE"],
        docs_crud.handle_delete_docs,
        "从工作区删除 docs 文件(unlink,不调 git rm)",
    ),
    (
        "/spcode/file-write",  # 2026-07-17 — workspace file editor
        ["POST"],
        file_write.handle,
        "保存 repo 文本文件(不限扩展名,upsert: 不存在则新建,响应带 created)",
    ),
    (
        "/spcode/file-rename",  # 2026-07-18 — workspace file editor
        ["POST"],
        file_rename.handle,
        "同目录重命名 repo 文件(不限扩展名,new_name 为纯文件名)",
    ),
    (
        "/spcode/file-remove",  # 2026-07-18 — workspace file editor
        ["POST"],
        file_remove.handle,
        "删除 repo 文件(不限扩展名,仅文件,目录拒绝)",
    ),
    (
        "/spcode/vivado-status",  # PR-4 2026-07-23
        ["GET"],
        vivado_status.handle,
        "获取 vivado MCP 运行状态快照(供 dashboard 显示)",
    ),
    (
        "/spcode/git-merge",  # v2.22.0 (2026-07-28)
        ["POST"],
        git_merge.handle,
        "git merge <source>（合并分支/tag/SHA 到当前 HEAD）",
    ),
    (
        "/spcode/git-cherry-pick",  # v2.22.0 (2026-07-28)
        ["POST"],
        git_cherry_pick.handle,
        "git cherry-pick <ref>（拣选单 commit 到当前 HEAD）",
    ),
    (
        "/spcode/git-conflict-status",  # v2.22.0 (2026-07-28)
        ["GET"],
        git_conflict_status.handle,
        "查询当前冲突状态（操作类型 + 冲突文件 + hunk 详情 + 三路原文）",
    ),
    (
        "/spcode/git-conflict-resolve",  # v2.22.0 (2026-07-28)
        ["POST"],
        git_conflict_resolve.handle,
        "解决冲突文件（按 hunk 选择 / 整文件 ours/theirs / custom content）",
    ),
    (
        "/spcode/git-conflict-continue",  # v2.22.0 (2026-07-28)
        ["POST"],
        git_conflict_continue.handle,
        "冲突全部解决后继续完成 merge/cherry-pick/revert",
    ),
    (
        "/spcode/git-conflict-abort",  # v2.22.0 (2026-07-28)
        ["POST"],
        git_conflict_abort.handle,
        "中止当前 merge/cherry-pick/revert 操作",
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
        "/spcode/git-remotes",  # 2026-08-16
        ["GET"],
        git_remotes.handle,
        "列出已配置 git remote（name + url）",
    ),
    (
        "/spcode/git-remote-remove",  # 2026-08-16
        ["POST"],
        git_remote_remove.handle,
        "删除已配置 git remote",
    ),
    (
        "/spcode/git-stash",  # 2026-08-21
        ["GET"],
        git_stash.handle_list,
        "列出 git stash 及每个 stash 的文件明细(numstat,含 -u 贮藏的 untracked)",
    ),
    (
        "/spcode/git-stash",  # 2026-08-21
        ["POST"],
        git_stash.handle_push,
        "git stash push -u(含未跟踪文件,可选 message)",
    ),
    (
        "/spcode/git-stash-pop",  # 2026-08-21
        ["POST"],
        git_stash.handle_pop,
        "git stash pop stash@{index}(应用回工作区并删除该条;冲突时条目保留)",
    ),
    (
        "/spcode/git-stash-drop",  # 2026-08-21
        ["POST"],
        git_stash.handle_drop,
        "git stash drop stash@{index}(删除该条,不触碰工作区)",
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
    (
        "/spcode/terminal/start",
        ["POST"],
        terminal.handle_start,
        "启动/替换当前会话的终端 shell 会话(供 dashboard 调用)",
    ),
    (
        "/spcode/terminal/stream",
        ["GET"],
        terminal.handle_stream,
        "终端输出 SSE 流(供 dashboard 调用)",
    ),
    (
        "/spcode/terminal/input",
        ["POST"],
        terminal.handle_input,
        "向终端写入输入(供 dashboard 调用)",
    ),
    (
        "/spcode/terminal/interrupt",
        ["POST"],
        terminal.handle_interrupt,
        "向终端发送中断信号 Ctrl+C(供 dashboard 调用)",
    ),
    (
        "/spcode/terminal/stop",
        ["POST"],
        terminal.handle_stop,
        "终止终端会话(供 dashboard 调用)",
    ),
    (
        "/spcode/terminal/status",
        ["GET"],
        terminal.handle_status,
        "终端会话状态与输出快照(供 dashboard 调用)",
    ),
]

# 旧方法名 -> 新模块级 handler (for back-compat / introspection)
HANDLERS: dict[str, Callable] = {
    "handle_get_git_diff": git_diff.handle,
    "handle_get_git_diff_file": git_diff.handle_file,  # v2.32.0 渐进式加载
    "handle_get_git_diff_full": git_diff.handle_full,  # v2.32.0 渐进式加载
    "handle_get_git_status": git_status.handle,  # v2.13 (2026-06-24)
    "handle_get_git_branches": git_branches.handle,  # v2.17.0 (2026-07-16)
    "handle_post_git_branch_create": git_branch_create.handle,  # v2.17.0 (2026-07-16)
    "handle_post_git_branch_delete": git_branch_delete.handle,  # v2.17.0 (2026-07-16)
    "handle_post_git_branch_switch": git_branch_switch.handle,  # v2.17.0 (2026-07-16)
    "handle_post_git_revert": git_revert.handle,  # v2.17.0 (2026-07-16)
    "handle_post_git_reset": git_reset.handle,  # v2.27.0 (2026-09-09)
    "handle_post_git_squash": git_squash.handle,  # 2026-08-03
    "handle_get_git_repo_check": git_repo_check.handle,  # v2.18.0 (2026-07-16)
    "handle_get_git_log": git_log.handle,
    "handle_get_git_show": git_show.handle,  # v3.8 (2026-06-25)
    "handle_get_file_browser": file_browser.handle,
    "handle_post_file_discard_hunk": file_discard_hunk.handle,
    "handle_post_file_search": file_search.handle,  # v2.15.0 (2026-07-02)
    "handle_post_file_name_search": file_name_search.handle,  # v2.15.0 (2026-07-02)
    "handle_post_file_restore": file_restore.handle,
    "handle_post_git_stage": git_stage.handle,
    "handle_post_git_unstage": git_unstage.handle,
    "handle_post_git_commit": git_commit.handle,
    "handle_post_git_commit_amend": git_commit_amend.handle,  # 2026-08-13
    "handle_post_git_tag_create": git_tag_create.handle,  # 2026-09-12
    "handle_post_git_init": git_init.handle,  # v2.17.0 (2026-07-15)
    "handle_get_codegraph_status": codegraph_status.handle,  # v2.14.x (2026-06-28)
    "handle_post_btw": btw.handle,  # v2.20 (2026-07-17)
    "handle_get_git_file": git_file.handle,  # spec B (2026-07-11)
    "handle_get_git_file_diff": git_file_diff.handle,  # v2.30.0 (2026-10-06)
    "handle_post_git_file_export": git_file_export.handle,  # v2.31.0 (2026-10-06)
    "handle_post_docs": docs_crud.handle_post_docs,  # spec B (2026-07-11)
    "handle_patch_docs": docs_crud.handle_patch_docs,  # spec B (2026-07-11)
    "handle_delete_docs": docs_crud.handle_delete_docs,  # spec B (2026-07-11)
    "handle_post_host_file_manage": host_file_manage.handle,
    "handle_post_host_file_write": host_file_write.handle,
    "handle_post_file_write": file_write.handle,  # 2026-07-17
    "handle_post_file_rename": file_rename.handle,  # 2026-07-18
    "handle_post_file_remove": file_remove.handle,  # 2026-07-18
    "handle_get_vivado_status": vivado_status.handle,  # PR-4 2026-07-23
    "handle_post_git_merge": git_merge.handle,  # v2.22.0 (2026-07-28)
    "handle_post_git_cherry_pick": git_cherry_pick.handle,  # v2.22.0 (2026-07-28)
    "handle_get_git_conflict_status": git_conflict_status.handle,  # v2.22.0 (2026-07-28)
    "handle_post_git_conflict_resolve": git_conflict_resolve.handle,  # v2.22.0 (2026-07-28)
    "handle_post_git_conflict_continue": git_conflict_continue.handle,  # v2.22.0 (2026-07-28)
    "handle_post_git_conflict_abort": git_conflict_abort.handle,  # v2.22.0 (2026-07-28)
    "handle_post_git_pull": git_pull.handle,  # 2026-08-12
    "handle_post_git_push": git_push.handle,  # 2026-08-12
    "handle_post_git_remote_set_url": git_remote_set_url.handle,  # 2026-08-12
    "handle_get_git_remotes": git_remotes.handle,  # 2026-08-16
    "handle_post_git_remote_remove": git_remote_remove.handle,  # 2026-08-16
    "handle_get_git_stash": git_stash.handle_list,  # 2026-08-21
    "handle_post_git_stash": git_stash.handle_push,  # 2026-08-21
    "handle_post_git_stash_pop": git_stash.handle_pop,  # 2026-08-21
    "handle_post_git_stash_drop": git_stash.handle_drop,  # 2026-08-21
    "handle_post_code_check": code_check.handle,  # 2026-08-12
    "handle_post_code_format": code_format.handle,  # 2026-08-12
    "handle_post_terminal_start": terminal.handle_start,  # 2026-09-01
    "handle_get_terminal_stream": terminal.handle_stream,  # 2026-09-01
    "handle_post_terminal_input": terminal.handle_input,  # 2026-09-01
    "handle_post_terminal_interrupt": terminal.handle_interrupt,  # 2026-09-01
    "handle_post_terminal_stop": terminal.handle_stop,  # 2026-09-01
    "handle_get_terminal_status": terminal.handle_status,  # 2026-09-01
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
    "btw",  # v2.20 (2026-07-17)
    "code_check",  # 2026-08-12
    "code_format",  # 2026-08-12
    "codegraph_init",  # 2026-09-08
    "codegraph_status",  # v2.14.x (2026-06-28)
    "docs_crud",  # spec B (2026-07-11)
    "file_browser",
    "file_binary",  # 2026-07-22: 原始字节流(供 BinaryPreview)
    "file_discard_hunk",  # v2.16.0 (2026-07-06)
    "file_name_search",  # v2.15.0 (2026-07-02)
    "file_remove",  # 2026-07-18
    "file_rename",  # 2026-07-18
    "file_restore",
    "file_search",  # v2.15.0 (2026-07-02)
    "file_write",  # 2026-07-17
    "git_branch_create",  # v2.17.0
    "git_branch_delete",  # v2.17.0
    "git_branch_switch",  # v2.17.0
    "git_branches",  # v2.17.0
    "git_commit",
    "git_commit_amend",  # 2026-08-13
    "git_diff",
    "git_file",  # spec B (2026-07-11)
    "git_file_diff",  # v2.30.0 (2026-10-06)
    "git_file_export",  # v2.31.0 (2026-10-06)
    "git_init",  # v2.17.0
    "git_log",
    "git_pull",  # 2026-08-12
    "git_push",  # 2026-08-12
    "git_remote_remove",  # 2026-08-16
    "git_remote_set_url",  # 2026-08-12
    "git_remotes",  # 2026-08-16
    "git_repo_check",  # v2.18.0
    "git_reset",  # v2.27.0
    "git_revert",  # v2.17.0
    "git_show",
    "git_squash",  # 2026-08-03
    "git_stage",
    "git_stash",  # 2026-08-21
    "git_stats",
    "git_status",
    "git_tag_create",  # 2026-09-12
    "git_unstage",
    "terminal",  # 2026-09-01
    "vivado_status",  # PR-4 2026-07-23
]
