# 工作树接口迁移

AstrBot 和 SPCode 需要同步升级。工作树的创建、删除、锁定、解锁及会话激活均由本体提供。旧插件端点已移除。

| 原插件接口 | 本体接口 |
| --- | --- |
| GET /spcode/git-worktrees | GET /api/v1/chat/worktrees |
| POST /spcode/git-worktree-add、remove、lock、unlock | POST /api/v1/chat/worktrees/manage，action 分别为 add、remove、lock、unlock |
| POST /spcode/worktree-activate | POST /api/v1/chat/worktrees/activate，path 为空值时切回项目目录 |
| GET /spcode/project-status | GET /api/v1/chat/workspace |
| POST /spcode/project-load、project-unload | POST /api/v1/chat/workspace，directory 为空值时退出项目 |

每次请求都传入当前会话的 umo，字段定义见本体 OpenAPI。Git 侧边栏查询其他工作树时传入 worktree 根目录，AstrBot 校验仓库归属并映射项目子目录。本次查看不改变会话激活记录。未指定 worktree 时使用当前工作目录。失效目录不会回退到其他会话。
