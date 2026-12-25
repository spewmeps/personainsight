# PersonaInsight

PersonaInsight 将用户行为和站内内容整理为可追溯的记忆与画像，通过 MCP 提供查询，并在控制台展示来源、处理任务与发布结果。

| 服务 | 默认地址 | 职责 |
|---|---|---|
| [backend](backend/) | [API 文档](http://127.0.0.1:28888/docs) | Mem0、定时任务、画像加工、MCP 和流式问答 |
| [dashboard](dashboard/) | [控制台](http://127.0.0.1:28999/) | 登录、展示与管理，通过同源代理访问后端 |

## 启动

在根目录用 [配置模板](.env.example) 创建 `.env`。已有配置可直接编辑。

```bash
[ -f .env ] || install -m 600 .env.example .env
```

填写 `LLM_BASE_URL`、`LLM_API_KEY`，核对模型及向量维度。使用外部 openGauss 时填写 `MEM0_DB_DSN`，然后运行 `docker compose up -d --build --wait`。

本机使用已有 openGauss 和已构建镜像时执行以下命令。首次安装、系统依赖与备份步骤见[部署指南](docs/compose.md)。

```bash
./compose.sh up -d --wait
./compose.sh ps
./compose.sh logs --tail 80 backend
```

首次同步会调用真实模型。同步完成后可通过 `http://127.0.0.1:28888/mcp` 查询已发布画像。[MCP 鉴权说明](docs/compose.md#外部-mcp-和问答)介绍了令牌和用户的绑定方式。

```bash
./compose.sh exec -T backend python -m backend.demo sync --dataset extended
```

使用 `./compose.sh down` 停止本机两个容器。直接通过 Docker Compose 启动时使用 `docker compose down`。

## 目录导航

| 目录 | 在这里找什么 |
|---|---|
| [backend/](backend/) | Python 服务、依赖锁、Dockerfile 及[数据迁移](backend/migrations/) |
| [dashboard/](dashboard/) | Next.js 控制台及其 Dockerfile |
| [config/](config/) | 记忆分类、观察规则、画像定义与调度策略 |
| [data/](data/) | [演示输入](data/fixtures/)和[模拟用户数据](data/user_data/) |
| [tests/](tests/) | 单元测试、数据库测试和需要真实服务的联调脚本 |
| [scripts/](scripts/) | 本机开发、数据库管理、离线构建及发布脚本 |
| [deploy/](deploy/) | 本机编排覆盖、监控模板、旧版独立 Worker 配置 |
| [docs/](docs/) | [开发指南](docs/development.md)、[架构](docs/architecture.md)、[控制台](docs/dashboard.md)、[检索协议](docs/retrieval.md)和[调度策略](docs/profile-scheduling.md) |

根目录 `.env` 保存本机配置，`.runtime/` 存放本机数据库、日志与凭据，`.demo-data/` 存放本地运行数据。不要提交这些文件或移动已初始化的数据库目录。

## 本机开发

从项目根目录执行。以下命令无需调用模型。

```bash
uv venv --python 3.13
uv pip install -r backend/requirements.txt -c backend/requirements.lock
./scripts/run_demo.sh list
.venv/bin/python -m unittest discover
```

数据库测试需先准备测试库，再执行 `TEST_PROFILE_DB=1 .venv/bin/python -m unittest discover`。单独运行测试使用 `.venv/bin/python -m tests.test_upstream` 等模块命令。真实服务联调入口为 `./scripts/run_tests.sh`，会消耗模型额度。
