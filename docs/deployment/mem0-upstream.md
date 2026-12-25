# Mem0 上游源码与部署边界

固定版本取自 [mem0ai/mem0 的 server 目录](https://github.com/mem0ai/mem0/tree/01e71093f862b7a76d83384433f7be3a955da06e/server)，遵循 [Apache 2.0 许可证](../../licenses/LICENSE.mem0)。项目内保留完整 Dashboard，服务端按需加载依赖。

| 路径 | 维护方式 |
|---|---|
| [上游模块加载器](../../personainsight-api/src/personainsight/providers/memory/mem0/upstream.py) | 首次启动从 raw.githubusercontent.com 获取固定提交中的 12 个 Python 模块，逐个核对 SHA-256 后打包缓存。 |
| [dashboard/](../../personainsight-console) | 上游 149 项文件按清单核对，环境模板合并至根目录。项目可改动前端，新增来源、观察、画像和证据页面。原有锁定的云端预览页保留源码，不代表已经接入云服务。 |
| [personainsight-api/src/personainsight/api](../../personainsight-api/src/personainsight/api) | 项目负责 API 组合、受管记录保护、批量发布、时间检索、精确分页、openGauss 适配。 |

## 本机如何运行

用项目根目录的 `./scripts/run_example.sh ui` 启动。浏览器访问 28999，Next.js 将同源请求转给 28888 上的[项目 FastAPI 应用](../../personainsight-api/src/personainsight/api/application.py)。应用复用上游登录、令牌、API Key、请求日志读取和部分记忆接口。项目中间件补充请求追踪，详见[控制台说明](../development/dashboard.md)，按白名单公开路由，未挂载上游的全库重置接口。此部署没有单独运行官方原版容器。请使用项目启动脚本。

[启动入口](../../personainsight-api/src/personainsight/api/http_api.py) 通过 Python 模块查找顺序为上游的绝对导入提供两个本地依赖。执行 `import db` 和 `import server_state` 时分别使用 [openGauss 会话](../../personainsight-api/src/personainsight/providers/memory/mem0/adapters/db.py) 与 [本地配置和 SDK 实例](../../personainsight-api/src/personainsight/providers/memory/mem0/adapters/server_state.py)。其他上游模块从用户缓存 `$XDG_CACHE_HOME/mem0-demo/handlers-<commit>.zip` 加载。未设置 XDG_CACHE_HOME 时使用 `~/.cache/mem0-demo/`。缓存完整时可离线重启，缓存缺失或校验失败会重新下载。离线部署可事先复制已验证的 ZIP 到运行账号的缓存目录。请在独立进程中启动，避免和已有同名模块冲突。

SDK 使用 personainsight-api/pyproject.toml 固定的 mem0ai 2.2.1。[DataVec 适配器](../../personainsight-api/src/personainsight/providers/vector_store.py) 在进程内注册 Provider。[历史适配器](../../personainsight-api/src/personainsight/providers/memory/mem0/history.py) 在专用服务进程中替换 SDK 的 `mem0.memory.main.SQLiteManager` 引用，接管历史与最近消息。配置中的 `opengauss://mem0/history` 是适配器标识。上游 Server 和 SDK 源文件均保持原样。注册、批量写入和历史清理仍依赖 SDK 内部接口，升级时要检查这些调用以及上游导入方式、鉴权依赖与路由签名。

## 核验与升级

在项目根目录运行 `.venv/bin/python -m tests.integration.test_upstream`。脚本按[上游文件清单](../../personainsight-api/src/personainsight/providers/memory/mem0/mem0-upstream.json)检查模块哈希和 Dashboard 路径完整性。Dashboard 允许改动与新增。依赖、构建产物和本机凭据不属于上游清单。

升级时从同一新提交取得两部分源码及 Git 树清单，先复核上游变化，在 dashboard 合并前端定制，再更新清单。用 python -m tests.integration.test_upstream、python -m tests.integration.test_opengauss、python -m tests.e2e.test_stack 和 python -m tests.e2e.test_stack --user yi 验证。python -m tests.evaluation.test_temporal 会调用真实嵌入服务。另需验证 Dashboard 构建、登录、刷新令牌和配置保护。
