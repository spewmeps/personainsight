# PersonaInsight 双服务部署

[Compose 文件](../compose.yaml) 仅定义两个应用服务。各自有独立镜像、健康检查、只读根文件系统、非特权用户和日志轮转。模型、openGauss 及可选监控系统由现有环境提供。

| 服务 | 容器端口 | 默认宿主端口 | 职责 |
|---|---:|---:|---|
| backend | 8000 | 28888 | 认证、管理 API、全部 Mem0 操作、画像定时调度和执行、MCP、Agent |
| dashboard | 3000 | 28999 | Next.js 控制台、登录和同源代理。通过容器网络中的 backend:8000 访问后端，无数据库及模型凭据 |

## 本机启动

先停止使用相同端口或租户的旧实例。不要在同一租户上并行运行旧 Worker、旧 Compose 和新后端。已有的本机 openGauss 可复用，保留原有管理员密码。新建库会在首次启动时初始化管理员。所有模型输入都可能被发送到配置的服务，启动前请核对租户和数据来源。

1. 在项目根目录编辑 `.env`。缺失时运行 `install -m 600 .env.example .env`。填写 LLM_BASE_URL、LLM_API_KEY，核对模型、嵌入维度及服务地址。容器中的 127.0.0.1 指向容器自身。联网回答另需 Tavily 配置。
2. 若只处理演示数据，可将 MEM0_SOURCE_TENANT 设为与 MEM0_TENANT 不同的值，关闭当前租户的 Spark 扫描。MEM0_AUTO_WORKER=0 可仅启动接口及控制台。
3. 在本机使用以下命令。启动器读取根目录配置，启动或复用宿主 openGauss，并只挂载指定套接字和应用密码。需要 Linux、postgres 系统账号和已安装项目依赖的 .venv。初始化本地库的系统要求见[开发指南](development.md#opengauss-本地实例)。

```bash
./compose.sh up -d --wait
./compose.sh ps
./compose.sh logs --tail 80 backend
./compose.sh exec -T backend python -m backend.demo sync --dataset extended
./compose.sh down
```

上面的 sync 会调用真实模型。控制台地址默认是 http://127.0.0.1:28999 ，API 文档是 http://127.0.0.1:28888/docs 。初始账号为 admin@example.com。首次由 Compose 建立的密码在 `.runtime/compose/state/dashboard.password`，复用原本地库时看 `.runtime/dashboard.password`。已改密则以改后的密码为准。命令行同步请在后端容器内执行，以便使用同一组凭据。

若数据库重新启动，套接字文件会被替换，需要执行 `./compose.sh up -d --force-recreate --wait`。停止本地数据库用 `./scripts/run_opengauss.sh stop`。本机模式以 postgres 的数字 UID 访问 Unix 套接字，数据库管理账号需密码认证，容器只获得应用账号密码。不要将本机模式直接开放给公网。

## 独立数据库和构建

在外部 openGauss 上准备业务库、业务账号及同名 Schema，启用 DataVec 和 BM25。启用 Spark 时预先准备 [来源表](../backend/storage/spark.sql) 并按实际角色授予权限。设置 MEM0_DB_DSN 后可直接使用以下命令，不要求宿主 Python。首次启动会在目标库创建表，升级前请先备份。

```bash
docker compose config --quiet
docker compose up -d --build --wait
docker compose exec -T backend cat .runtime/dashboard.password
docker compose exec -T backend python -m backend.demo sync --dataset extended
docker compose down
```

`docker compose config` 完整输出可能包含密钥，请用 --quiet 或 --services。两个镜像按 PERSONA_VERSION 选取版本。标准构建需要下载基础镜像、锁定依赖和通过摘要校验的 Mem0 上游模块。本机已有镜像时可加 --no-build。网络受限时，已有本机 Python 3.13 虚拟环境、Node 22、前端依赖及兼容的本地 Linux CPython 镜像，可执行 `OFFLINE_BASE=profile-python:cp313 ./scripts/build_offline.sh`。该脚本仅供同平台可信构建机使用，需保证本机依赖和镜像来源可信。

Compose 的端口映射采用根目录 MEM0_API_HOST、MEM0_API_PORT、MEM0_DASHBOARD_HOST、MEM0_DASHBOARD_PORT。服务间使用固定容器地址。两个应用默认共同启动，单独启动后端可执行 `./compose.sh up -d --wait backend`。MEM0_AUTO_API、MEM0_AUTO_DASHBOARD、MEM0_AUTO_DB 用于旧的本机脚本。切换本机库与外部库前先 down，分别保管对应状态目录或卷。不要使用 down -v 删除持久卷。

## 外部 MCP 和问答

提供 Streamable HTTP 端点 `POST /mcp`。配置客户端的服务 URL 和 `Authorization: Bearer <令牌>`。默认只允许回环及容器内部主机名。远程部署时在已有 TLS 入口只转发需要的路径，将请求 Host（必要时含端口）加入 MCP_ALLOWED_HOSTS，有浏览器 Origin 时将完整来源加入 MCP_ALLOWED_ORIGINS。多个值用空格分隔。反向代理须支持流式响应并关闭缓冲。

MCP_CLIENTS 留空时自动生成仅对应 zhang / extended 的令牌，使用 `./compose.sh exec -T backend cat .runtime/mcp.key` 在本机读取。配置为 [] 时拒绝所有外部 MCP 和问答请求。自定义映射使用 JSON 数组，示例见 [.env.example](../.env.example)。通过 `openssl rand -hex 32` 为每个调用方独立生成令牌。用户可为 zhang、yi 或 extended 下的数字业务 ID。授权前先核对该 ID 所属的业务主体。轮换后重建后端。MCP 令牌不能管理控制台或写入 Mem0。

| 调用 | 说明 |
|---|---|
| search_memories | 对已发布记忆执行语义检索，可设置时间、筛选条件、排序和证据展开 |
| query_user_data | 按元数据查询、统计或分页，详见[检索协议](retrieval.md) |
| POST /v1/ask | 用相同令牌问答。请求体示例为 `{"question":"我最近关注什么？","scope":"site","level":3}`。响应是 SSE，事件为 delta、done 或 error。默认仅访问站内，auto 或 web 可联网 |

未发布或失效的画像需要先同步。问答可能先返回 HTTP 200 再发送 error 事件，调用方应读取完整事件流。不要把管理员密钥或指标凭据交给 MCP 客户端。

## 调度、扩容和故障恢复

后端单容器内由 [进程管理入口](../backend/__main__.py) 启动 API、一个候选调度器和 MEM0_EXECUTORS 个执行进程。MEM0_PROFILE_SCHEDULER=1 启用分离模式。设为 0 兼容旧串行调度器。只有一个调度器持有租户会话锁。调度器处理扫描和定时核对，执行器竞争领取 openGauss 队列任务。执行器按进程使用 MEM0_SYNC_SUBJECTS 的主体上限，跨进程遵守调度策略中的并发上限和画像摘要小时额度。此额度不涵盖交互问答、嵌入或手动同步。

任务由执行 ID 和租约约束，默认 120 秒，每 3 秒续期。过期任务重新排队，旧执行器不能确认新租约或发布过期结果。写入采用已有的主体互斥、版本校验和重复执行对账。失败和重试记录可在控制台查看。执行进程异常退出时后端整体退出，由 Compose 重启。关闭时停止领取、等待在途任务，再停 API。默认终止宽限期为 10 分钟。

同机扩容优先增加 MEM0_EXECUTORS，每进程有独立连接池，调高前核对业务连接、SQLAlchemy 管理池、长连接和数据库连接上限。跨机部署须使用共享外部库、相同租户和策略、显式共享 MEM0_SERVER_KEY、MEM0_JWT_SECRET 及客户端映射。需在环境侧提供负载均衡、TLS、数据库主备、故障切换与备份。固定宿主端口不能直接用 --scale backend 增加同机副本。不要在各副本上并行初始化空库管理员。

## 监控、备份和发布

- /health 检查 API 进程，/ready 检查数据库版本及后端启动状态。Dashboard 通过 /api/health 探活。容器健康状态无法证明真实模型额度或外部数据库高可用。
- /metrics 要求独立 Bearer 凭据 METRICS_TOKEN，留空则自动生成 .runtime/metrics.key。可接入已有 [Prometheus](../deploy/prometheus.yml) 和 [Grafana](../deploy/grafana.json)。指标按状态码、队列状态汇总。HTTP 日志含路由、请求 ID 和延迟。填写 OTEL_EXPORTER_OTLP_TRACES_ENDPOINT 后导出 OTLP HTTP 追踪。管理端审计记录可能包含用户内容，请限制访问及保留时间。
- API 启动时通过数据库锁和 persona_migrations 顺序执行结构升级。可在部署前单独运行 `./compose.sh run --rm --no-deps backend python -c 'from backend.storage.database import initialize; initialize()'`。版本 1 建立业务基线，版本 2 新增任务租约。Mem0 管理表和模型向量表仍由适配器按需初始化。
- 本机备份使用 `./scripts/run_opengauss.sh backup`，归档位于 .runtime/backups，自动检验归档目录并输出 SHA-256。另行安全备份 .env、运行密钥和配置。恢复时使用同版本 gs_restore 在隔离空库中还原，先准备角色与扩展，再核对表、画像、索引和鉴权后切换 DSN。外部库使用其自身的备份工具。
- [CI](../.github/workflows/ci.yml) 运行测试并构建两个镜像。发布时为两张镜像使用相同不可变标签，执行 `PERSONA_VERSION=v1 ./compose.sh build` 和 `./scripts/release.sh v1`。健康检查失败时回到上次由脚本记录的成功标签。该脚本只回退应用镜像。数据库降级需要另行恢复已验证的备份。发布成功后在 .env 中同步 PERSONA_VERSION。
