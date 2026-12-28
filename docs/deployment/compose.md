# PersonaInsight 双服务部署

首次部署请先看[安装指南](install.md)，其中列出了建表文件、数据库准备步骤和登录验收方法。

[Compose 文件](../../docker/compose.yaml) 仅定义两个应用服务。各自有独立镜像、健康检查、只读根文件系统、非特权用户和日志轮转。模型、openGauss 及可选监控系统由现有环境提供。

| 服务 | 容器端口 | 默认宿主端口 | 职责 |
|---|---:|---:|---|
| backend | 8000 | 28888 | 认证、管理 API、全部 Mem0 操作、画像定时调度和执行、MCP 和 HTTP 工具 |
| dashboard | 3000 | 28999 | Next.js 控制台、登录和同源代理。通过容器网络中的 backend:8000 访问后端，无数据库及模型凭据 |

## 配置加载

从仓库根目录执行命令。启动脚本用 `--env-file .env` 为镜像标签、端口映射、日志和健康检查等提供变量。后端通过 `env_file: ../.env` 在创建容器时加载整份配置，新增业务变量无需逐个写进 YAML。控制台只接收服务地址，不接收模型或数据库凭据。请勿将 `.env` 打包进镜像。

`MEM0_API_HOST/PORT` 和 `MEM0_DASHBOARD_HOST/PORT` 控制宿主机端口。容器内 API 固定监听 0.0.0.0:8000，控制台使用 backend:8000。后端通过回环访问自身，数据卷位于 /app/.demo-data。宿主脚本的 MEM0_SERVER_URL、MEM0_DATA_DIR 不覆盖这些容器内路径。显式 DASHBOARD_URL 优先，否则根据宿主端口计算。

修改配置后执行 `make up` 或 `make dev`。Compose 会重新创建配置有变化的容器，单独执行 `docker compose restart` 不会重新加载环境变量。

## 开发模式

[开发覆盖文件](../../docker/compose.dev.yaml) 可以和本机数据库覆盖文件叠加，不新增服务。两种模式共用同一 Compose 项目和数据，切换模式会短暂重启后端，建议开发时使用独立测试库或租户。

```bash
make dev                  # 等价于 ./compose.sh --dev up -d --wait
make dev-restart          # 强制重建开发后端容器，保留控制台
make up                   # 切回镜像内的源码
```

使用外部数据库时，也可直接执行以下命令。

```bash
docker compose --env-file .env -f docker/compose.yaml -f docker/compose.dev.yaml up -d --wait
```

开发模式只读挂载 personainsight-api/src，容器运行账号需要读取源码的权限。保存、新建或删除 Python 文件会触发后端整体重载，等待在途任务退出后再启动。设置 `PERSONA_DEV_RELOAD=0` 可关闭自动重载并保留挂载。依赖和控制台改动需要重建对应镜像。该模式不启用本地 Agent。

## 本机启动

先停止使用相同端口或租户的旧实例。不要在同一租户上并行运行旧 Worker、旧 Compose 和新后端。已有的本机 openGauss 可复用，保留原有管理员密码。新建库会在首次启动时初始化管理员。所有模型输入都可能被发送到配置的服务，启动前请核对租户和数据来源。

1. 在项目根目录编辑 `.env`。缺失时运行 `install -m 600 .env.example .env`。填写 LLM_BASE_URL、LLM_API_KEY，核对模型、嵌入维度及服务地址。容器中的 127.0.0.1 指向容器自身。
2. 不需要扫描 Spark 时，将 MEM0_SOURCE_TENANT 设为与 MEM0_TENANT 不同的值，关闭当前租户的 Spark 扫描。MEM0_AUTO_WORKER=0 可仅启动接口及控制台。
3. 在本机使用以下命令。启动器读取根目录配置，启动或复用宿主 openGauss，并只挂载指定套接字和应用密码。需要 Linux、postgres 系统账号和已安装项目依赖的 .venv。初始化本地库的系统要求见[开发指南](../development/development.md#opengauss-本地实例)。

```bash
./compose.sh up -d --wait
./compose.sh ps
./compose.sh logs --tail 80 backend
./compose.sh down
```

定时同步可能调用真实模型。控制台地址默认是 http://127.0.0.1:28999 ，API 文档是 http://127.0.0.1:28888/docs 。初始账号为 admin@example.com。首次由 Compose 建立的密码在 `.runtime/compose/state/dashboard.password`，复用原本地库时看 `.runtime/dashboard.password`。已改密则以改后的密码为准。本地 Agent 使用独立的[调试入口](../../example/README.md)。

若数据库重新启动，套接字文件会被替换，需要执行 `./compose.sh up -d --force-recreate --wait`。停止本地数据库用 `./scripts/database/run_opengauss.sh stop`。本机模式以 postgres 的数字 UID 访问 Unix 套接字，数据库管理账号需密码认证，容器只获得应用账号密码。不要将本机模式直接开放给公网。

## 独立数据库和构建

在外部 openGauss 上准备业务库、业务账号及同名 Schema，启用 DataVec 和 BM25。启用 Spark 时预先准备 [来源表](../../db/external/spark.sql) 并按实际角色授予权限。设置 MEM0_DB_DSN 后可直接使用以下命令，不要求宿主 Python。首次启动会在目标库创建表，升级前请先备份。

```bash
docker compose --env-file .env -f docker/compose.yaml config --quiet
docker compose --env-file .env -f docker/compose.yaml up -d --build --wait
docker compose --env-file .env -f docker/compose.yaml exec -T backend cat .runtime/dashboard.password
docker compose --env-file .env -f docker/compose.yaml down
```

`docker compose --env-file .env -f docker/compose.yaml config` 完整输出可能包含密钥，请用 --quiet 或 --services。两个镜像按 PERSONA_VERSION 选取版本。后端基于 `python:3.12.10-slim-bookworm` 构建，标准构建需要下载基础镜像和锁定依赖。本机已有镜像时可加 --no-build。网络受限时，已有本机 Python 3.12.10 虚拟环境、Node 22、前端依赖及同版本的本地 Linux CPython 镜像，可执行 `OFFLINE_BASE=profile-python:cp312 ./scripts/release/build_offline.sh`。该脚本仅供同平台可信构建机使用，需保证本机依赖和镜像来源可信。

Compose 的端口映射采用根目录 MEM0_API_HOST、MEM0_API_PORT、MEM0_DASHBOARD_HOST、MEM0_DASHBOARD_PORT。服务间使用固定容器地址。两个应用默认共同启动，单独启动后端可执行 `./compose.sh up -d --wait backend`。MEM0_AUTO_API、MEM0_AUTO_DASHBOARD 用于本机 Demo 脚本。MEM0_AUTO_DB=0 会跳过本机数据库自动启动，需已有可用套接字。切换本机库与外部库前先 down，分别保管对应状态目录或卷。不要使用 down -v 删除持久卷。

生产环境可在基础编排之后追加 `-f docker/compose.prod.yaml`，要求外部 DSN 和固定的服务密钥、JWT 密钥，且关闭管理员自动初始化。首次部署请先完成管理员设置。使用 `./compose.sh` 时可通过 `PERSONA_OVERRIDE=docker/compose.prod.yaml` 指定覆盖文件。

## 外部 MCP 和 HTTP 工具

保留 `/mcp` 的 Streamable HTTP 协议。HTTP 通过 `GET /api/v1/tools` 获取工具定义，`POST /api/v1/tools/{name}` 直接提交 JSON 参数。两种方式均支持工号或 Bearer 令牌。公网入口应开启 TLS，配置 MCP_ALLOWED_HOSTS 和 MCP_ALLOWED_ORIGINS，按空格分隔。不要向外部调用方分发管理密钥或指标凭据。

内网机机调用在后端设置 `MCP_UID_ENABLED=1` 并重建容器。本地 Compose 默认开启。无需设置来源网段。MCP_ALLOWED_HOSTS 是 MCP 协议的目标 Host 校验，远程访问按实际请求填写，例如 `persona.internal:28888`。每次请求传 `X-Persona-UID: 815741061`，不要同时传 Authorization。仅支持 1 至 19 位数字和 extended 数据集。带 Origin 的浏览器请求不可使用工号模式。

**工号仅用于选择数据。任何能访问该入口的服务均可读取和修改任意已接入用户的数据。** 请在部署层隔离后端及控制台代理。MCP 始终仅提供四个只读工具。工号模式下 HTTP 工具允许全部读写操作，包括 add_memory、update_memory、delete_memory 和 submit_feedback。原有消息同意标记与版本校验仍生效。控制台、管理 API 和其他路由不接受工号代替登录。设置 `MCP_UID_ENABLED=0` 可关闭。

```bash
curl -H 'X-Persona-UID: 815741061' -H 'Content-Type: application/json' \
  -d '{}' http://127.0.0.1:28888/api/v1/tools/get_profile
```

使用令牌时，在根目录 `.env` 的 MCP_CLIENTS 中配置 JSON 数组。使用 `openssl rand -hex 32` 独立生成每个令牌，绑定当前租户内已同步的数字用户 ID 和 extended 数据集。留空或 [] 会禁用生产令牌调用。省略 tools 时只允许查询，显式指定时仅允许名单内的工具。令牌轮换后重建后端。详见[工具清单](../api/tools.md)和[检索协议](../api/retrieval.md)。

## 调度、扩容和故障恢复

后端单容器内由 [进程管理入口](../../personainsight-api/src/personainsight/main.py) 启动 API、一个候选调度器和 MEM0_EXECUTORS 个执行进程。MEM0_PROFILE_SCHEDULER=1 启用分离模式。设为 0 兼容旧串行调度器。只有一个调度器持有租户会话锁。调度器处理扫描和定时核对，执行器竞争领取 openGauss 队列任务。执行器按进程使用 MEM0_SYNC_SUBJECTS 的主体上限，跨进程遵守调度策略中的并发上限和画像摘要小时额度。此额度不涵盖交互问答、嵌入或手动同步。

任务由执行 ID 和租约约束，默认 120 秒，每 3 秒续期。过期任务重新排队，旧执行器不能确认新租约或发布过期结果。写入采用已有的主体互斥、版本校验和重复执行对账。失败和重试记录可在控制台查看。执行进程异常退出时后端整体退出，由 Compose 重启。关闭时停止领取、等待在途任务，再停 API。默认终止宽限期为 10 分钟。

同机扩容优先增加 MEM0_EXECUTORS，每进程有独立连接池，调高前核对业务连接、SQLAlchemy 管理池、长连接和数据库连接上限。跨机部署须使用共享外部库、相同租户和策略、显式共享 MEM0_SERVER_KEY、MEM0_JWT_SECRET 及客户端映射。需在环境侧提供负载均衡、TLS、数据库主备、故障切换与备份。固定宿主端口不能直接用 --scale backend 增加同机副本。不要在各副本上并行初始化空库管理员。

## 监控、备份和发布

- /health 检查 API 进程，/ready 检查数据库版本及后端启动状态。Dashboard 通过 /api/health 探活。容器健康状态无法证明真实模型额度或外部数据库高可用。
- /metrics 要求独立 Bearer 凭据 METRICS_TOKEN，留空则自动生成 .runtime/metrics.key。可接入已有 [Prometheus](../../monitoring/prometheus/prometheus.yml) 和 [Grafana](../../monitoring/grafana/grafana.json)。指标按状态码、队列状态汇总。填写 OTEL_EXPORTER_OTLP_TRACES_ENDPOINT 后导出 OTLP HTTP 追踪。
- API 启动时通过数据库锁和 spark_persona_core_schema_version 顺序执行结构升级。可在部署前单独运行 `./compose.sh run --rm --no-deps backend python -c 'from personainsight.repositories.database import initialize; initialize()'`。版本 1 建立业务基线，版本 2 新增任务租约，版本 3 引入 spark 前缀，版本 4 [统一表名](install.md#旧库升级到版本-4)。首次建表使用 [db/core/](../../db/core) 和 [db/console/](../../db/console) 下的 SQL，管理表和当前模型向量表一并创建。新增模型的向量表按需创建。
- 本机备份使用 `./scripts/database/run_opengauss.sh backup`，归档位于 .runtime/backups，自动检验归档目录并输出 SHA-256。另行安全备份 .env、运行密钥和配置。恢复时使用同版本 gs_restore 在隔离空库中还原，先准备角色与扩展，再核对表、画像、索引和鉴权后切换 DSN。外部库使用其自身的备份工具。
- [CI](../../.github/workflows/ci.yml) 运行测试并构建两个镜像。发布时为两张镜像使用相同不可变标签，执行 `PERSONA_VERSION=v1 ./compose.sh build` 和 `./scripts/release/release.sh v1`。健康检查失败时回到上次由脚本记录的成功标签。该脚本只回退应用镜像。数据库降级需要另行恢复已验证的备份。发布成功后在 .env 中同步 PERSONA_VERSION。
