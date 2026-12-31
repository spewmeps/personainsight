# PersonaInsight

[23 类来源、2 类记忆、4 组 8 个方向与画像映射](docs/design/memory-profile-design.md)

[安装指南](docs/deployment/install.md) · [GaussDB 驱动验证](docs/deployment/gaussdb-driver.md) · [首次建表 SQL](db/init.sql) · [统一配置模板](.env.example) · [双服务部署](docs/deployment/compose.md) · [用户洞察 API](docs/api/insights.md) · [工具清单](docs/api/tools.md) · [本地 Agent 调试](example/README.md)

PersonaInsight 把用户行为和站内内容整理成可追溯的记忆与画像。外部应用通过 MCP 或 HTTP 调用工具。Docker Compose 只启动两个应用服务。

| 服务 | 默认地址 | 职责 |
|---|---|---|
| [backend](personainsight-api/README.md) | [接口文档](http://127.0.0.1:28888/docs) | Mem0、定时调度、画像加工、MCP 和 HTTP 工具 |
| [dashboard](personainsight-console/README.md) | [控制台](http://127.0.0.1:28999/) | 管理、展示、审计与工具调试 |

## 首次安装与建表

数据库文件集中在根目录 [db/](db/README.md)。**一次创建全部 33 张表用 [db/init_all.sql](db/init_all.sql)**，DBA 可单独复制执行。仅安装 31 张应用表时使用 [db/init.sql](db/init.sql)。通过 Compose 安装时，后端第一次启动会按 `.env` 配置自动建表，通常只需 `make build` 和 `make up`。

| 用途 | 入口 |
|---|---|
| 提前在空的应用模式建表 | 构建镜像后执行 `make init-db`。手工安装默认模型可执行 [init.sql](db/init.sql)，详见[建表步骤](db/README.md) |
| 查各模块建表语句 | [db/core/](db/core) 和 [db/console/](db/console) 中的站点、记忆、画像、调度、管理和向量表 SQL |
| 创建两张 Spark 来源表 | [db/external/spark.sql](db/external/spark.sql)，本机脚本自动准备，已有来源表按[同步约定](docs/api/spark-source.md)核对 |
| 查字段、历史结构和外部库能力 | [数据字典](db/gaussdb-dictionary.md) · [历史快照](db/snapshots/gaussdb-schema.sql) · [兼容性检查](db/checks/gaussdb_8_218_check.sql) |

Compose 管理两个应用服务，数据库独立运行。应用表按 `spark_persona_子系统_模块_对象` 命名。已有库请看[版本 5 升级说明](docs/deployment/install.md#旧库升级到版本-5)，不要重复执行首次建表脚本。

## 配置环境变量和数据库

在仓库根目录执行 `make init`，仅在缺少 `.env` 时从 [.env.example](.env.example) 复制。用 `ls -la .env*` 查看隐藏文件。编辑根目录 `.env`，不要提交密钥。

| 配置项 | 填写方式 |
|---|---|
| 模型 | 填写 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`。嵌入服务默认复用地址和密钥，核对 `EMBEDDING_MODEL` 与 `VECTOR_DIMENSION` |
| 本机测试库 | 留空 `MEM0_DB_DSN=`，保留 `MEM0_AUTO_DB=1`、`MEM0_DB_PORT=25432`。启动脚本自动准备数据库、角色和来源表 |
| 外部数据库 | 设置 `MEM0_DB_DSN="host=db.example.internal port=15432 dbname=mem0 user=mem0app password=replace_me"`。提前准备库、同名应用模式和权限，详见[外部库配置](docs/deployment/install.md#外部数据库) |
| 端口和任务 | `MEM0_API_PORT=28888`、`MEM0_DASHBOARD_PORT=28999`。`MEM0_AUTO_WORKER=0` 可暂停后台任务。核对 `MEM0_TENANT` 和 `MEM0_SOURCE_TENANT`，相同会启用当前租户的 Spark 来源 |
| 外部工具 | 在 `MCP_CLIENTS` 绑定调用方令牌和已同步的数字用户 ID，留空或 `[]` 时生产工具拒绝访问。详见[授权配置](docs/deployment/compose.md#外部-mcp-和-http-工具) |

## 单独打包和部署后端

在 Linux amd64 构建机导入项目定制的 `python:3.12.10-slim-bookworm`。此标签与上游同名，导入前可给原镜像留一个备用标签。导入后不要执行 `docker pull`。脚本使用原后端 Dockerfile 和镜像内的 Python 依赖断网构建。保留默认构建参数 `WITH_GAUSSDB=0`，自定义基础层已内置客户端，传 1 会触发在线 apt 安装。可用 `BACKEND_OUTPUT_DIR` 修改输出目录。

```bash
docker load -i /tmp/images/python-3.12.10-slim-bookworm-linux-amd64.tar.gz
./deploy_backend_docker.sh --package
```

仅在需要重做基础层时运行 [build_python_base.sh](scripts/release/build_python_base.sh)。准备原始 CPython 3.12.10 镜像（默认 `profile-python:cp312`，可用 `OFFLINE_BASE` 指定）、项目 Linux `.venv`、uv、Make 及 Docker。将 505.2.1.SPC1000 的 `Centralized.tar.gz`、`Distributed.tar.gz` 和 `gaussdb-1.0.4-py3-none-any.whl` 放在 `.runtime/gaussdb-check/` 或 `GAUSSDB_KIT_DIR` 目录。脚本校验三个文件的 SHA256 并导出基础镜像。

将 `/tmp/images/` 下的 `personainsight-backend-standalone.tar.gz`、同名的 `.sha256` 校验文件、`deploy_backend_docker.sh` 和 `backend.env.example` 复制到同架构的后端主机。部署机只需 Docker 和常规 Shell 工具。无需项目源码、前端、Compose 或宿主机 Python。

```bash
sha256sum -c personainsight-backend-standalone.tar.gz.sha256
docker load -i personainsight-backend-standalone.tar.gz
test -e .env || install -m 600 backend.env.example .env
```

编辑 `.env`，填写从容器可访问的外部数据库 `MEM0_DB_DSN`、`MEM0_DB_SCHEMA` 及模型配置。默认驱动为 psycopg2。使用内置的华为驱动时设置 `MEM0_DB_DRIVER=gaussdb` 和 `MEM0_GAUSSDB_MODE=Centralized`（分布式用 `Distributed`）。容器自动选择库路径，不用配置宿主机的 `MEM0_GAUSSDB_LIB_DIR` 或 `MEM0_GAUSSDB_DRIVER_DIR`。启动会检查数据库模式并按应用逻辑初始化表，不创建数据库服务。宿主机默认监听 `127.0.0.1:28888`，跨主机访问时将 `MEM0_API_HOST` 设为后端主机的内网 IP，并在控制台设置对应的 `API_INTERNAL_URL`。两端的 `DASHBOARD_URL` 使用浏览器访问控制台的地址。

```bash
./deploy_backend_docker.sh --start
./deploy_backend_docker.sh --status
./deploy_backend_docker.sh --logs
./deploy_backend_docker.sh --stop
```

`--start` 使用本地镜像，配置和数据库连接检查通过后替换脚本管理的同名容器。`--stop` 保留状态和数据卷。可用 `BACKEND_ENV_FILE` 指定配置，`BACKEND_NAME` 指定容器及卷名前缀。自定义 `BACKEND_VERSION` 时，构建和启动都要传入同一版本。在构建机上也可以用 `--deploy` 直接构建并启动。

## 一键构建 Docker 镜像并部署 Console

在控制台主机安装 Docker，准备好可访问的后端。在仓库根目录的 `.env` 中配置以下四项即可。示例中后端内网地址为 `192.168.1.101:8000`，控制台主机为 `192.168.1.102`。

```dotenv
API_INTERNAL_URL=http://192.168.1.101:8000
MEM0_DASHBOARD_HOST=0.0.0.0
MEM0_DASHBOARD_PORT=28999
DASHBOARD_URL=http://192.168.1.102:28999
```

在后端配置相同的 `DASHBOARD_URL`。如果通过 HTTPS 反向代理访问，两端都填写浏览器使用的 HTTPS 来源。后端与控制台分开部署时，`API_INTERNAL_URL` 应使用控制台容器能访问的地址，不能用指向容器自身的 `127.0.0.1`。

```bash
./deploy_console_docker.sh           # 构建镜像，后台启动并等待控制台就绪
./deploy_console_docker.sh --status
./deploy_console_docker.sh --logs
./deploy_console_docker.sh --stop    # 停止并删除脚本管理的容器
```

每次执行 [deploy_console_docker.sh](deploy_console_docker.sh) 都用 [Console Dockerfile](personainsight-console/Dockerfile) 构建镜像，构建和地址校验通过后替换本脚本管理的同名容器。无需 Compose、Node.js 或 Python。脚本只向容器传入 `API_INTERNAL_URL` 和 `DASHBOARD_URL`。可用 `CONSOLE_ENV_FILE` 指定独立配置文件，同名环境变量优先。控制台健康检查只检查前端，另用 `curl -fsS http://192.168.1.102:28999/mem0-api/ready` 验证后端连通性。

## 仅安装 Python 依赖

项目默认使用 Python 3.12.10，同时兼容 3.13。在项目根目录执行以下命令，安装后端包和本地 Agent 示例依赖。已有对应版本的虚拟环境时，激活后直接运行 `python -m pip install -r requirements.txt`。

```bash
uv venv --python 3.12.10 --seed .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
```

[requirements.txt](requirements.txt) 以可编辑模式安装本地包，依赖版本范围由 [pyproject.toml](personainsight-api/pyproject.toml) 管理。已有 uv 虚拟环境或需要按锁定版本安装时，在根目录运行 `UV_PROJECT_ENVIRONMENT="$PWD/.venv" uv sync --python 3.12.10 --project personainsight-api --locked --extra demo`。

## 如何启动

本机开发需要 Python 3.12.10、uv、Node 22、pnpm 10 和 Docker Compose。自建测试库另需满足[本机数据库条件](docs/deployment/install.md#本机数据库)。首次执行 `make install` 和 `make build`，再按用途选择一种启动方式。

| 场景 | 启动命令 |
|---|---|
| 标准双服务，运行镜像内代码 | `make up` |
| Docker 开发，只读挂载 [Python 源码](personainsight-api/src)，保存后自动重启后端 | `make dev`，手动重启用 `make dev-restart`，切回镜像用 `make up` |
| 仅启动 API、MCP 和后台任务 | 在未启动控制台时执行 `./compose.sh up -d --wait backend` |
| 外部库，宿主机只安装 Docker Compose | `docker compose --env-file .env -f docker/compose.yaml up -d --build --wait`，可跳过本机依赖安装 |
| 生产环境 | 按[生产部署](docs/deployment/install.md#生产部署)设置固定密钥，叠加 `docker/compose.prod.yaml` |
| 宿主机 Agent 联调 | 停止同端口的容器后执行 `./scripts/run_example.sh ui`，详见 [示例手册](example/README.md) |

用 `make status` 检查两个服务是否健康，`make logs` 查看日志，`make down` 停容器并保留数据。在根目录 `.env` 中配置首次登录邮箱 `ADMIN_EMAIL`（默认 `admin@example.com`）和 `ADMIN_PASSWORD`，留空时自动生成密码。已有账号保持不变。详情见[启动验收](docs/deployment/install.md#启动验收)。

修改 `.env` 后重新执行对应的启动命令。普通版与开发版共用数据库和端口。定时任务、画像生成和语义检索可能产生模型费用。

## 接入与本地测试

- MCP 地址为 `http://127.0.0.1:28888/mcp`。运行 `.venv/bin/python example/clients/mcp_client.py`，按提示输入令牌并列出工具。
- HTTP 通过 `GET /api/v1/tools` 获取工具定义，使用 `POST /api/v1/tools/{name}` 调用。参见 [HTTP 示例](example/clients/tools.http)。
- 进入 `example/` 后可沿用原项目的 `./run_demo.sh`，详见[原命令对照表](example/README.md#沿用-mem0_demo-命令)。在项目根目录运行 `make example` 列出原有 10 个场景，`make example ARGS=preview` 预览导读。问答、联网、逐步工具输出和本地 SSE 入口见 [示例手册](example/README.md)。
- `make test` 运行无需模型的测试，`make integration` 启动本机 openGauss 并执行数据库用例。真实服务联调另行执行，会消耗模型额度。

## 目录

| 目录 | 内容 |
|---|---|
| [personainsight-api](personainsight-api/src/personainsight) | Python 包、工具、业务引擎、适配器、任务与迁移 |
| [personainsight-console](personainsight-console) | Next.js 控制台 |
| [example](example/README.md) | 本地 Agent 调试、[MCP 和 HTTP 调用示例](example/clients/README.md)、[演示数据](example/datasets)和推理实验 |
| [db](db/README.md) | 首次建表 SQL、来源表、数据字典、历史快照和检查脚本 |
| [config](config) | 观察规则、画像模型和调度策略 |
| [docker](docker) | 基础、本机数据库、开发和生产 Compose 配置 |
| [scripts](scripts) | 开发、数据库及发布脚本 |
| [tests](tests) | 单元、集成、端到端、效果评估和性能测试 |
| [monitoring](monitoring) | Prometheus 和 Grafana 模板 |
| [docs](docs) | [架构](docs/architecture/architecture.md)、[调度](docs/deployment/profile-scheduling.md)、[检索](docs/api/retrieval.md)与设计资料 |

根目录 `.env` 保存本机配置，`.runtime/` 存放数据库、日志和凭据，`.demo-data/` 存放运行数据。不要提交这些文件或移动已初始化的数据库目录。

Mem0 的 Apache 2.0 许可随[后端](licenses/LICENSE.mem0)和[控制台](personainsight-console/LICENSE)分别分发。详见[记忆服务部署与升级](docs/deployment/mem0-upstream.md)。
