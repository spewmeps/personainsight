# PersonaInsight 安装指南

从仓库根目录执行下文命令。先选数据库，再选启动方式。Docker Compose 管理 `backend` 和 `dashboard` 两个服务，数据库独立运行。

| 使用场景 | 准备环境 | 启动方式 |
|---|---|---|
| 单机体验 | [本机数据库](#本机数据库)和开发工具 | [标准双服务](#标准双服务) |
| 已有 openGauss | [外部数据库](#外部数据库)和 Docker Compose | [直接使用 Compose](#直接使用-compose) |
| 修改 Python 代码 | 任一测试库和开发工具 | [开发模式](#开发模式) |
| 正式部署 | 外部库、固定密钥和 Docker Compose | [生产部署](#生产部署) |
| 调试 Agent 和 SSE | 隔离测试库和开发工具 | [宿主机调试](#宿主机调试) |

## 准备环境变量

容器部署使用 Docker Engine 和 Compose v2，先执行 `docker compose version`。开发工具包括 Make、Python 3.12.10、uv、Node.js 22 和 pnpm 10。使用 `make` 或 `./compose.sh` 启动需要根目录的 `.venv`，直接使用 Compose 可以跳过宿主机语言环境。

运行 `make init`，或在没有 Make 的机器上执行以下命令。已有配置会保留。升级时对照 [.env.example](../../.env.example) 补充新变量。

```bash
test -f .env || install -m 600 .env.example .env
chmod 600 .env
```

编辑根目录 `.env` 中的对应行。以下模型名称仅作示例，须换成服务商实际提供的模型。嵌入地址和密钥留空时复用 LLM 配置。

```dotenv
LLM_BASE_URL=https://model.example.com/v1
LLM_API_KEY=replace_me
LLM_MODEL=qwen3.5-122b-a10b
EMBEDDING_BASE_URL=
EMBEDDING_API_KEY=
EMBEDDING_MODEL=text-embedding-v4
VECTOR_DIMENSION=1024

MEM0_API_HOST=127.0.0.1
MEM0_API_PORT=28888
MEM0_DASHBOARD_HOST=127.0.0.1
MEM0_DASHBOARD_PORT=28999
MEM0_TENANT=demo
MEM0_SOURCE_TENANT=demo
MEM0_AUTO_WORKER=1
MEM0_PROFILE_SCHEDULER=1
MEM0_EXECUTORS=1
MCP_CLIENTS=
```

- `EMBEDDING_SEND_DIMENSIONS` 控制单条与批量请求是否携带 `dimensions`。未设置时，`bge-m3` 和 `BAAI/bge-m3` 自动省略该参数，其余模型沿用原行为。其他固定维度模型或网关别名可设为 `false`。支持指定维度时可设为 `true`。修改后重启常驻 API 和 Worker。仅切换此开关不会改变向量表名或列维度。
- `VECTOR_DIMENSION` 要与嵌入服务输出一致。更换嵌入模型或维度会切换向量表，需重新同步并验证检索。
- 两个租户值相同会启用该租户的 Spark 扫描。暂不接入来源表时，将 `MEM0_SOURCE_TENANT` 设为其他租户。只验收接口和页面时可设 `MEM0_AUTO_WORKER=0`。启用前确认数据允许发送到模型服务。
- `MEM0_EXECUTORS` 控制执行进程数。`MEM0_AUTO_API`、`MEM0_AUTO_DASHBOARD` 用于宿主机脚本。Compose 按服务名选择启动范围。
- Compose 使用 `--env-file .env` 解析端口和镜像等变量，创建后端时加载整份配置。前端只接收访问服务所需的地址。容器内部端口固定为 8000 和 3000。避免在当前 shell 导出冲突的同名变量，避免打印包含密钥的完整 `config` 输出。
- 外部 MCP 和 HTTP 工具默认关闭。接入数据后用 `openssl rand -hex 32` 为每个调用方生成独立令牌，按模板填写 `MCP_CLIENTS`，绑定已同步的数字用户 ID。详见[工具授权](compose.md#外部-mcp-和-http-工具)。

## 本机数据库

适合 Ubuntu 22.04 x86_64 单机测试。使用 root 运行初始化脚本，数据库进程以系统账号 `postgres` 运行。先确定项目最终位置，初始化后不要移动目录。默认保留 25432、25433 两个端口。

```bash
apt-get update
apt-get install -y libedit2 liblapack3 libgfortran5 curl openssl
id postgres || useradd --system --create-home --shell /bin/bash postgres
make install
```

在 `.env` 保留以下配置。

```dotenv
MEM0_DB_DSN=
MEM0_DB_NAME=mem0
MEM0_DB_USER=mem0app
MEM0_DB_SCHEMA=mem0app
MEM0_SPARK_SCHEMA=spark
MEM0_DB_PORT=25432
MEM0_AUTO_DB=1
```

进程环境变量优先于根目录 `.env`，缺少的库名、用户名、模式、端口和超时使用 `.env.example` 默认值。外部连接的库名和账号由 DSN 决定。两种连接都使用 `MEM0_DB_SCHEMA` 指定应用模式，使用 `MEM0_SPARK_SCHEMA` 指定来源模式。名称限 1 至 63 位小写英文字母、数字和下划线，首位不能是数字。已有库按实际名称填写，配置变更不会迁移数据或修改已有账号。变更后重启 API、Worker 和模拟器，容器需重新创建。

运行 `make up` 或 `make dev` 时，[启动器](../../compose.sh) 自动调用[本机数据库脚本](../../scripts/database/run_opengauss.sh)，首次下载并校验 openGauss Lite 8.0.0-RC1 B012，创建 `mem0` 库、`mem0app` 用户和同名模式，并准备 `spark` 角色及两张空来源表。这个候选版本用于单机测试。数据在 `.runtime/og8/db/data`，应用密码在 `.runtime/og.password`。容器通过[本机覆盖文件](../../docker/compose.local.yaml)挂载 Unix 套接字和应用密码。

需要提前检查数据库时可单独执行 `./scripts/database/run_opengauss.sh`。设置 `MEM0_AUTO_DB=0` 后须自行启动本机实例。直接使用基础 Compose 文件会缺少本机套接字挂载。

**可选，仅限空白测试环境。** 如需示例账号，确认 `MEM0_DB_DSN` 为空且目标是隔离测试库，在启动应用前执行以下命令。导入器写入来源表并跳过已有 UID，后续同步可能产生模型费用。接入真实业务数据时跳过此步。

```bash
./scripts/database/run_opengauss.sh
.venv/bin/python -m personainsight.migrations.migrate_spark
```

## 外部数据库

使用华为 GaussDB 8.x 时，可先按 [GaussDB 驱动下载与验证指南](gaussdb-driver.md) 独立检查客户端加载、认证和查询，再按第 5 步为应用启用驱动。

选用支持 PG 兼容模式、DataVec 向量、BM25 和 PL/pgSQL 的 openGauss 实例。可先参考 [GaussDB 8.218 只读检查](../../db/checks/gaussdb_8_218_check.sql)筛查能力，再在测试库验证建索引和检索。容器必须能访问数据库地址，容器里的 `127.0.0.1` 指向容器自己。

1. 由 DBA 准备数据库和应用账号。以下 SQL 仅用于全新实例，按环境替换密码。用管理账号连接维护库，逐条执行，建库语句单独提交。已有库先备份并核对属主和权限。

   ```sql
   CREATE USER mem0app PASSWORD '<替换为应用强密码>';
   CREATE DATABASE mem0 OWNER mem0app DBCOMPATIBILITY 'PG';
   ```

2. 切换到 `mem0` 库，用管理账号创建应用模式。确保应用账号能在该模式创建和修改表、序列、索引等对象。

   ```sql
   CREATE SCHEMA IF NOT EXISTS mem0app AUTHORIZATION mem0app;
   ```

3. 启用 Spark 时，在同一库准备 `spark` 模式。全新环境先创建 `spark` 角色，再由有权限的 DBA 运行 [spark.sql](../../db/external/spark.sql)。未启用时可跳过这一步。

   ```sql
   CREATE ROLE spark NOLOGIN PASSWORD '<替换为独立强密码>';
   ```

   ```bash
   gsql -h db.example.internal -p 15432 -U db_admin -d mem0 -v ON_ERROR_STOP=1 -f db/external/spark.sql
   ```

   已有来源表请按[字段和写入约定](../api/spark-source.md)核对。脚本会调整属主、重建触发器并授权，不要直接在已有业务表上重放。同步账号需能访问模式、读取两表并更新 `is_flash`。业务方变更数据时维护 `update_time` 并置 `is_flash=0`，删除时使用 `del_flag=1`。

4. 编辑根目录 `.env`。非空 DSN 选用外部数据库，端口以 DSN 为准。连接值中的特殊字符须按 libpq 和 dotenv 各自规则转义。

   ```dotenv
   MEM0_DB_DSN="host=db.example.internal port=15432 dbname=mem0 user=mem0app password=replace_me"
   MEM0_DB_TIMEOUT=5
   ```

5. 以应用账号连接目标库，执行 `SELECT current_database(), current_user, current_schema();`。示例配置应返回 `mem0 / mem0app / mem0app`。应用连接会显式设置 `search_path`，请确认账号对 `MEM0_DB_SCHEMA` 有访问权限。自定义名称的建表脚本见 [数据库说明](../../db/README.md)。

## 首次安装建表

所有 SQL 都在 [db/](../../db/README.md)。先按上文准备本机或外部数据库，选择以下一种方式创建应用表。

- **自动建表**　按下文启动后端，空库会自动初始化。
- **提前建表**　已执行 `make install`、`make build` 时，执行 `make init-db`，按根目录 `.env` 的模型和维度创建应用表。完成后正常启动即可。
- **DBA 单文件建表**　使用 [db/init_all.sql](../../db/init_all.sql) 一次创建 29 张应用表和 2 张来源表。预先准备数据库及 `mem0app`、`spark` 角色，按[执行说明](../../db/README.md)整体运行，已有的两张来源表会完整跳过。
- **DBA 手动建表**　默认嵌入模型和维度可用 gsql 执行 [db/init.sql](../../db/init.sql)。保留同级 `core/` 和 `console/` 目录，按[执行说明](../../db/README.md)使用应用账号运行。手工执行不会创建登录账号或导入样本。

### 建表文件

| 文件 | 执行时机与用途 |
|---|---|
| [spark.sql](../../db/external/spark.sql) | 来源系统准备用户画像表 `spark_ai_assistant_user_portrait` 和行为表 `spark_ai_assistant_user_portrait_feed`。本机脚本自动处理 |
| [核心服务](../../db/core/) | 来源、同步、记忆、向量、画像、调度、审计、接口认证和系统配置 |
| [控制台](../../db/console/) | 控制台账号与刷新令牌 |
| [建表顺序及索引](../../db/README.md) | 首次安装和性能排查 |
| [历史 SQL 快照](../../db/snapshots/gaussdb-schema.sql) · [字段字典](../../db/gaussdb-dictionary.md) | 查阅旧库结构或在隔离库复现历史版本。快照包含旧归档表，表数不作为安装验收条件 |

后端启动时由 [initialize()](../../personainsight-api/src/personainsight/repositories/database.py) 加锁，检查 `spark_persona_core_schema_version`，按版本执行缺失的迁移、字段补丁和回填。通常无需逐个执行 SQL。已有库可用 `make migrate` 提前执行应用升级。外部库仍须提前建库、授权和准备所需来源表。[旧 SQLite 和 OpenSearch 迁移](../development/development.md)仅供旧系统升级。

### 旧库升级到版本 5

开发环境执行 `bash start_frontend.sh --with-api` 或 `bash example/run_demo.sh start-api` 时，版本 4 会在初始化锁和同一事务内补建用户总览统计表、检查所需字段并记录版本 5。失败时事务回滚，可修复后重试。需要应用模式建表权限和来源版本表的外键引用权限。此步骤不修改外部 Spark 表。更早版本仍需先按下文迁移。正式部署请按以下流程备份和升级。

**本机 Conda 服务 + 远端数据库**：使用原服务的系统账号，在项目根目录激活原 Conda 环境，保留原 `.env` 及 `MEM0_DB_DSN`。不需要 Docker、项目根目录的 `.venv` 或 `make install`。先检查版本，再由 DBA 确认备份并停止其他写入进程：

```bash
./deploy.sh --conda --check
./deploy.sh --conda --backup-confirmed
```

第一条命令只检查依赖、配置和远端库版本。第二条会停止本项目管理的 Worker、API 和前端，执行版本 4 → 5 迁移或校验现有版本 5，再依次运行 `bash example/run_demo.sh start-api`、`bash start_worker.sh` 和 `bash start_frontend.sh`。如需停服后自动备份，将 `--backup-confirmed` 换为 `--backup-hook /绝对路径/备份脚本`。备份或迁移失败时本地服务保持停止，请修复后重试。非 base Conda 环境且根目录没有可用 `.venv` 时自动选择此模式；可显式指定 `--compose`。

已有标准 Compose 部署可在项目根目录运行 `./deploy.sh --check` 做本机配置检查，然后在维护窗口选择一种方式：

- 本机 openGauss（数据库已运行，使用 root）：`./deploy.sh`。自动备份到 `.runtime/backups/`。
- 外部库：请 DBA 先完成备份并保证备份后没有新写入，再执行 `./deploy.sh --backup-confirmed`。也可用 `./deploy.sh --backup-hook /绝对路径/备份脚本`，脚本将在停服后从项目根目录无参数运行，必须在完成备份和校验后才返回 0。
- 已加载新版镜像的离线环境：在对应命令后加 `--no-build`。请先在 `.env` 配置匹配的 `PERSONA_VERSION`，构建时不要复用需要保留的旧镜像标签。

先停止其他机器上的写入进程和独立 Worker。脚本只管理当前 Compose 项目，先构建和核对版本，再停服、备份、迁移、校验统计表并等待服务健康。备份失败时尝试恢复原容器；迁移或启动失败时不会自动降级，请检查 `./compose.sh ps`、`./compose.sh logs --tail 100` 和数据库版本，再决定重试或恢复备份。预检不连接数据库，也不能代替备份。

版本 5 新增 `spark_persona_core_source_overview`。已有版本 4 的环境应先停止旧进程并备份，使用新版后端执行 `make migrate`，再启动 API 和 Worker。非 Compose 环境可在已配置数据库连接的新版后端 Python 环境执行 `python -c 'from personainsight.repositories.database import initialize; initialize()'`。不要在已有库执行首次建表脚本。

API 启动后按租户分批构建用户总览，每批最多 16 位用户，原始记录每次最多读取 512 条。摘要仅保存展示字段、近 30 天活跃日期和版本信息，不保存原始记录正文。构建过程中页面每 3 秒获取进度，只展示已完成的用户。正常空闲时后台每 5 秒检查变更，遇到异常记录会跳过该用户并在 10 分钟后重试；版本变化可提前触发更新。多实例共享同一张表，同一租户应使用相同的模型及时间配置。

### 旧库升级到版本 4

版本 4 将应用表按业务归属分为 `spark_persona_core_*` 和 `spark_persona_console_*`。控制台通过后端访问数据，调度策略和任务记录归核心服务。外部 `spark` 画像和行为表保持原名、字段及索引。向量表保留模型与维度摘要。

先构建新版镜像，安排维护窗口并停止旧版后端和所有写入进程。本机可用 `./compose.sh stop`、`make backup`、`make migrate`、`make up` 依次完成。外部库由 DBA 备份。升级需要应用对象的所有权和建表权限，索引构建耗时随数据量变化。[升级代码](../../personainsight-api/src/personainsight/migrations/spark_tables.py) 在同一事务中重命名表、字段、索引、约束和序列，目标名称冲突时回滚。发布后检查 `SELECT max(version) FROM spark_persona_core_schema_version` 返回 5（包含版本 4 的迁移）。直接查询旧表的外部报表需要同步调整，HTTP 和 MCP 接口字段保持兼容。回退旧镜像时需要同时恢复升级前备份。

## 标准双服务

本机数据库按上文准备。使用外部库且希望通过 Make 启动时，先执行 `make install`。首次构建需要联网下载镜像和依赖，网络受限时参考[离线构建说明](compose.md#独立数据库和构建)。

```bash
make build
make up
make status
```

只要后端时，从停止状态执行 `./compose.sh up -d --wait backend`。之后用 `make up` 补齐控制台。

## 直接使用 Compose

适用于外部库。宿主机无需安装 Python 或 Node.js。

```bash
docker compose --env-file .env -f docker/compose.yaml config --quiet
docker compose --env-file .env -f docker/compose.yaml up -d --build --wait
docker compose --env-file .env -f docker/compose.yaml ps
```

## 开发模式

完成 `make install` 和 `make build` 后执行 `make dev`。[开发编排](../../docker/compose.dev.yaml)只读挂载 `personainsight-api/src`，保存 Python 文件后重启整个后端，控制台继续运行。设置 `PERSONA_DEV_RELOAD=0` 可保留挂载并手动执行 `make dev-restart`。修改依赖或控制台代码后重新构建镜像。`make up` 切回标准模式，两种模式共用数据。

## 生产部署

使用外部数据库。在 `.env` 设置 `MEM0_DB_DSN`，分别运行两次 `openssl rand -hex 32`，将不同的结果保存为 `MEM0_SERVER_KEY` 和 `MEM0_JWT_SECRET`，妥善保管并跨重启复用。指定已构建的 `PERSONA_VERSION` 镜像标签，或先通过基础文件执行构建。

```bash
docker compose --env-file .env -f docker/compose.yaml -f docker/compose.prod.yaml config --quiet
docker compose --env-file .env -f docker/compose.yaml -f docker/compose.prod.yaml up -d --wait
```

[生产覆盖文件](../../docker/compose.prod.yaml)关闭管理员自动初始化。首次部署保留回环绑定，通过受控访问打开 [管理员设置页](http://127.0.0.1:28999/setup) 完成注册，确认登录后再开放入口。对外接入需配置 TLS、`DASHBOARD_URL`、MCP 允许的主机和来源。详见[部署和运维](compose.md)。

## 宿主机调试

安装开发依赖后，`make example` 列出场景，`make example ARGS=preview` 可离线预览。启动本地 Agent 页面前先停掉占用同一端口或处理同一租户的容器。执行 `./scripts/run_example.sh ui` 启动，结束时执行 `./scripts/dev/stop_stack.sh --db` 停止本地服务和测试库。详见 [示例手册](../../example/README.md)。

## 启动验收

以下命令使用默认端口。先确认两个容器均为 `healthy`，再检查后端和页面。

```bash
curl -fsS http://127.0.0.1:28888/ready
curl -fsS http://127.0.0.1:28999/api/health
```

### 首次管理员配置

在首次启动前编辑项目根目录 `.env`。不要把真实密码写入 `.env.example` 或提交到 Git。

```dotenv
MEM0_BOOTSTRAP_ADMIN=1
ADMIN_USERNAME=admin
ADMIN_EMAIL=admin@example.com
ADMIN_PASSWORD=
```

`ADMIN_EMAIL` 是登录账号，`ADMIN_USERNAME` 是显示名。自定义密码至少 8 个字符，最多 72 个 UTF-8 字节。留空时使用后端的 `.runtime/dashboard.password`，文件不存在时随机生成。显式配置的密码不会复制到该文件。

本机开发环境更新代码后运行 `bash start_frontend.sh --with-api`。脚本比较后端 Python 源码、YAML 配置和应用 SQL 的内容摘要。旧版托管 API 没有版本标识时会重启一次，内容相同则复用。外部 API 和容器由原部署方式管理。Worker 独立运行，更新配置后请按原方式重启 Worker。

- `bash start_frontend.sh --check` 只读检查前端健康、API 版本和就绪状态，显示本地 Git、配置摘要、方向数量和 Worker 状态。服务异常、API 版本不同或无法核实时返回非零。
- `bash start_frontend.sh --with-api --restart` 强制重启本项目托管的前端和本机 API，适用于修改环境变量或依赖后。单独使用 `--restart` 只重启前端。

运行 `bash start_frontend.sh --with-api --debug` 或 `bash example/run_demo.sh start-api --debug`，本地 API 就绪后会检查管理员，即使复用进程也会检查。单独启动前端或运行 Demo 01 不触发注册。远程 API 需在后端配置，客户端不会向远程地址发送初始密码。设为 `MEM0_BOOTSTRAP_ADMIN=0` 后通过控制台 `/setup` 首次注册。生产编排默认关闭自动注册。

若库中已有账号，修改这些配置不会重置密码或新增管理员。请用已有账号登录后改密。可用 `curl -fsS http://127.0.0.1:28888/auth/setup-status` 查看初始化状态，`needsSetup=false` 表示已有账号。

- 打开[控制台登录页](http://127.0.0.1:28999/login)和 [API 文档](http://127.0.0.1:28888/docs)。默认自动初始化账号为 `admin@example.com`。密码留空时，本机 Compose 首次生成的密码保存在 `.runtime/compose/state/dashboard.password`，复用宿主机旧库时查看 `.runtime/dashboard.password`。已改密则使用新密码。
- 外部库使用基础编排且已自动初始化管理员时，可在私密终端运行 `docker compose --env-file .env -f docker/compose.yaml exec -T backend cat .runtime/dashboard.password`。生产模式使用自行注册的管理员。
- 用应用账号执行 `SELECT max(version) FROM spark_persona_core_schema_version;`，当前代码应返回 `3`。启用 Spark 时还可检查下列查询是否返回两行。

```sql
SELECT tablename FROM pg_tables
WHERE schemaname = 'spark'
  AND tablename IN ('spark_ai_assistant_user_portrait', 'spark_ai_assistant_user_portrait_feed');
```

健康检查只覆盖服务和数据库就绪状态。新库没有业务数据时，控制台可能显示零用户。接入来源数据后检查任务执行记录，再用已授权用户验证检索。MCP 地址为 `http://127.0.0.1:28888/mcp`，客户端示例见 [client.py](../../example/clients/mcp_client.py)。

## 更新、停机和排查

- **配置修改未生效**　重新执行所选模式的 `up -d --wait`、`make up` 或 `make dev`。单独执行 `docker compose restart` 不会重新加载环境变量。
- **本机数据库重启后连接失败**　确认数据库已经运行，再用 `make restart` 重建标准模式容器，开发模式用 `make dev-restart` 重新挂载套接字。
- **启动失败**　使用 `make logs` 或在原 Compose 命令中把 `up -d --wait` 换成 `logs --tail 100 backend`。检查端口、DSN、应用模式权限、来源表和向量能力。分享日志前移除凭据和用户内容。
- **升级或换库**　先备份。本机使用 `make backup`，归档在 `.runtime/backups`。外部库使用数据库自身的备份工具。另行保管 `.env` 和运行密钥。切换 DSN 前先停旧容器。
- **停止服务**　使用 `make down`，或沿用启动时的 `--env-file` 和所有 `-f` 参数执行 `down`。保留持久卷，避免 `down -v`。本机数据库单独用 `./scripts/database/run_opengauss.sh stop` 停止。
