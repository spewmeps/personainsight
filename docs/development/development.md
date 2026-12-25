# PersonaInsight 开发指南

所有命令均从项目根目录执行。容器部署见[部署指南](../deployment/compose.md)。

## 本地 Demo 功能概览

真实调用 Mem0 Server、openGauss、阿里云 MaaS、MCP 和 Tavily。用户、行为和站内文章沿用本项目的演示输入，存入 openGauss。没有连接实际 2012 网站的生产账号、鉴权或业务数据库。回答、向量、搜索结果和导读均在运行时产生，服务不可用时不生成替代答案。

[用户记忆与画像概念设计](../design/concept.html) · [证据追溯示例](../design/concept.html#trace) · [实现评估与验证](../design/concept.html#review)

## 从网站记录到用户画像

[用户总览](http://127.0.0.1:28999/dashboard/overview) · [请求日志](http://127.0.0.1:28999/dashboard/requests) · [原始数据](http://127.0.0.1:28999/dashboard/sources) · [用户画像](http://127.0.0.1:28999/dashboard/profiles) · [同步任务](http://127.0.0.1:28999/dashboard/jobs) · [操作说明](dashboard.md)

使用业务 ID 100001 或 100002 选择用户，Dashboard 统一展示扩展集，无需选择数据集。总览整合基本资料、数据统计、用户档案和已发布画像。档案按专业能力、技术关注、参与项目、荣誉与成果展示客观记录。点击画像卡片可追溯到原始记录，再反查关联记忆。来源、观察和画像页保留分类分析入口。未发布的版本可查原始数据及同步状态。

## 代码目录

本地 [命令行入口](../../example/__main__.py) 和 [MCP 入口](../../personainsight-api/src/personainsight/mcp/__main__.py) 分别启动命令行和 MCP 服务。Mem0 HTTP 服务由 [HTTP 入口](../../personainsight-api/src/personainsight/api/http_api.py) 启动，首次启动从固定的上游提交下载 12 个原版 Python 模块，校验后缓存到用户目录，后续可离线加载。[站点 API](../../personainsight-api/src/personainsight/api/application.py) 与 [Dashboard 完整源码](../../personainsight-console) 独立维护。详见[部署边界与上游校验](../deployment/mem0-upstream.md)。

| 目录 | 职责 |
| --- | --- |
| [example/](../../example) | 命令解析与分发、演示流程、原生推理实验 |
| [agent/](../../example/agent) | 对话编排、上下文选择、联网搜索和文章导读 |
| [question_agent/](../../example/question_agent) | 解析文章输入，生成追问和推荐理由 |
| [api/](../../personainsight-api/src/personainsight/api) | 站点 API 与版本化工具接口 |
| [retrieval/](../../personainsight-api/src/personainsight/engine/retrieval) | 记忆查询、过滤、时间范围和排序 |
| [workers/](../../personainsight-api/src/personainsight/workers) | 站点同步、记忆加工与发布、任务重试 |
| [repositories/](../../personainsight-api/src/personainsight/repositories) | openGauss 存储、行为记录、知识分层和观察规则 |
| [lifecycle/](../../personainsight-api/src/personainsight/engine/lifecycle) | 演示时钟、有效期和状态策略 |
| [core/](../../personainsight-api/src/personainsight/core) | 共享配置、凭据和业务日期分组 |

## 本机开发运行（不使用容器）

本项目可独立运行。首次安装请在项目根目录执行以下命令。

```bash
cd /opt/src/personainsight
make install
[ -f .env ] || install -m 600 .env.example .env
./scripts/run_example.sh list
```

编辑根目录 `.env`，填写 `LLM_BASE_URL` 和 `LLM_API_KEY`，核对 `LLM_MODEL`、`EMBEDDING_MODEL` 和 `VECTOR_DIMENSION`。若嵌入服务独立部署，请另填 `EMBEDDING_BASE_URL` 和 `EMBEDDING_API_KEY`。联网检索需要 `TAVILY_API_KEY`。详见 [.env.example](../../.env.example)。

优先使用进程环境变量，其次读取项目根目录 `.env`。可显式设置 `MEM0_ENV_FILE` 补充缺失的模型和搜索配置。默认不会读取其他项目。只填写已获许可的服务地址和密钥。模型会收到本次任务需要的输入及证据，联网搜索仅发送公开词表中的词。运行和测试会消耗真实服务额度。

本机使用 Linux x86_64、Node.js 22、pnpm 10 和 Python 3.12 或 3.13。启动命令在后台运行 openGauss Lite 8.0.0-RC1、[站点 API 与独立 Dashboard](../deployment/mem0-upstream.md)。已有健康服务会复用。首次需要下载并校验 openGauss、安装前端依赖和构建页面。

### 统一配置与启停

运行资源集中在根目录 [配置模板](../../.env.example)。不要用 shell 的 `source` 加载该文件。修改后重启相应进程。开关仅控制本次启动，不会停止已运行的服务。业务规则继续保存在 `config/memory/`，画像调度策略默认使用 `config/schedule.yaml` 和控制台中的版本。

| 资源 | 配置与行为 |
|---|---|
| 模型 | `LLM_*`、`QUESTION_MODEL`、`EMBEDDING_*`、`VECTOR_DIMENSION`、`TAVILY_*`。默认忽略数据库中保存的模型覆盖项。设 `MEM0_ALLOW_MODEL_OVERRIDES=1` 可恢复 Mem0 控制台对模型配置的覆盖。更换嵌入模型或维度后需要重新同步 |
| openGauss | 本地用 `MEM0_DB_PORT` 和下一个端口。外部连接填写 `MEM0_DB_DSN`，此时自动跳过本地实例。外部库须支持 DataVec、BM25，提前准备业务账号、权限及需要的 Spark 来源表。API 启动会初始化业务表，请先核对目标库 |
| 监听与访问 | `MEM0_API_HOST/PORT`、`MEM0_DASHBOARD_HOST/PORT` 分别控制监听。浏览器通过同源 `/mem0-api` 访问 API。代理目标变化会触发前端重建。反向代理场景可用 `DASHBOARD_URL` 指定浏览器访问的完整来源地址 |
| 服务选择 | `MEM0_AUTO_DB`、`MEM0_AUTO_API`、`MEM0_AUTO_DASHBOARD`、`MEM0_AUTO_WORKER` 各自可设为 0 或 1。`MEM0_BOOTSTRAP_ADMIN` 控制首次注册。`MEM0_START_TIMEOUT` 控制 HTTP 服务启动等待秒数 |
| 远程调用 | 指定 `MEM0_SERVER_URL` 并设 `MEM0_AUTO_API=0`。Worker 还需提供 `MEM0_SERVER_KEY` 并连接同一业务数据库。服务地址仅支持 HTTP(S) 来源，不含路径、查询参数或凭据 |
| 后台任务 | `MEM0_WORKER_INTERVAL`、`MEM0_AUDIT_INTERVAL`、`MEM0_SOURCE_INTERVAL` 控制普通 Worker 的轮询、对账和来源扫描周期。`MEM0_SYNC_*` 控制并发和优先级。可选画像调度器由 `MEM0_PROFILE_SCHEDULER` 启用 |

```bash
./scripts/run_example.sh ui                   # 根据 .env 启动
./scripts/dev/stop_stack.sh                    # 停止本项目脚本托管的 Worker、Dashboard 和 API
./scripts/dev/stop_stack.sh --db               # 额外停止本项目本地库，切换数据库端口前执行
MEM0_AUTO_WORKER=0 ./scripts/dev/run_stack.sh  # 临时跳过 Worker
```

仅启动数据库时将 API、Dashboard 和 Worker 开关设为 0。仅启动前端可直接运行 `./scripts/dev/run_dashboard.sh`。直接运行的前台进程由调用方管理。服务日志和本地凭据位于 `.runtime/`。请保留默认回环监听，开放到其他机器前先配置访问控制和 TLS。

### 本地验证

无需模型密钥即可运行 `./scripts/run_example.sh list`、`./scripts/run_example.sh preview` 和 `.venv/bin/python -m unittest discover`。首次运行 `.venv/bin/python -m tests.integration.test_upstream` 需要下载并校验 Mem0 模块。数据库启动后可用 `TEST_PROFILE_DB=1 .venv/bin/python -m unittest discover` 包含数据库测试。真实联调需另行配置服务。

本地默认使用独立的 openGauss 端口 25432、25433、API 端口 28888 和 Dashboard 端口 28999。首次启动会创建本项目自己的数据库和凭据。请勿复制其他实例的运行目录。[后端容器](../deployment/compose.md) 也从根目录 `.env` 获取资源参数，容器必须能访问配置的 API 和数据库。

### openGauss 本地实例

[启动脚本](../../scripts/database/run_opengauss.sh) 针对 Ubuntu 22.04 x86_64，使用 root 启动、postgres 系统账号运行数据库。需要 libedit2、liblapack3、libgfortran5、curl、openssl 和可用的 Ubuntu 软件源元数据。脚本从[社区测试仓库](https://download.opengauss.org/archive_test/8.0.0-RC1/openGauss8.0.0-RC1.B012/openEuler22.03/x86/)下载 Lite B012，校验 SHA-256，在 `.runtime/og8` 解包并初始化。该候选版仅供单机验证。数据库使用私有 Unix 套接字，保留本机端口 25432、25433。请勿移动已初始化的目录。

[DataVec 适配器](../../personainsight-api/src/personainsight/providers/vector_store.py) 使用 1024 维向量精确余弦排序和原生 BM25。每个嵌入模型与维度组合使用独立表。业务原文、发布清单、历史和管理数据均存放在同一个 openGauss 数据库中。升级 Mem0 SDK 时须复测自定义 Provider 注册。

**仅从旧 OpenSearch 升级时执行一次。** 请先暂停写入、停止旧 Mem0 API，保留原 OpenSearch 在 19200 运行。依次执行 `./scripts/database/run_opengauss.sh`、`.venv/bin/python -m personainsight.migrations.migrate_opensearch`，核对成功后再启动 UI。迁移脚本仅向空表导入当前模型对应的记忆和可选实体集合，非空表只比对，不覆盖。旧库不接收切换后的写入，回退前需核对增量和撤回。全新部署跳过迁移。

`.venv/bin/python -m tests.integration.test_opengauss` 使用独立临时测试表验证增删改查、中文关键词、过滤与分页，不调用模型。

```bash
./scripts/run_example.sh ui
cat .runtime/dashboard.password
```

打开 [Dashboard](http://127.0.0.1:28999/)，初始账号为 `admin@example.com`，密码在本机随机生成，改密后以新密码为准。[API 文档](http://127.0.0.1:28888/docs) 可查看接口。若 UI 端口被其他程序占用，可执行 `./scripts/run_example.sh ui --port 19000`。日志位于 .runtime 下的 og8/db/log、mem0.log 和 dashboard-28999.log。

首次空库按以下命令同步，使用真实模型和嵌入服务。已有发布数据可直接浏览。发布乙的数据时在同步命令末尾加 `--user yi`，同步两组数据后运行 `.venv/bin/python -m tests.e2e.test_stack --user yi`。

```bash
./scripts/run_example.sh sync
./scripts/run_example.sh sync --dataset extended
.venv/bin/python -m tests.e2e.test_stack
```

[四层记忆与画像治理](../architecture/knowledge-levels.md) 说明生成规则、元数据和版本策略。记忆索引汇总四种已发布知识，非站点记录从「其他 Mem0 记忆」进入。请求日志按业务用户和时间查询，支持从同步任务关联到具体请求。

**仅限可信单机。** 三个服务仅绑定回环地址。openGauss 通过受限 Unix 套接字连接，应用账号仅供本机演示。应用的 API Key 与 JWT 签名密钥分别保存在 .runtime/server.key 和 .runtime/jwt.key。Dashboard 和 API Key 具有管理员权限。请勿分享 .runtime 或 .demo-data。

## 运行流式 Agent

[LangGraph 双 Agent](../architecture/architecture.md#41-langgraph-双-agent-执行流程) 统一处理默认五问、菜单和 `ask`。Context Agent 由模型判断任务、选择工具、补查并选取证据。Answer Agent 只能调用 Tavily，使用 `--scope site` 时没有工具。菜单编号不控制查询路径或联网策略。终端按执行顺序显示问题、工具名与耗时、中文回答和出处。站内问答按模型片段输出，联网回答按行过滤网址，导读逐题核验后显示。默认五问和菜单会先同步，单独 `ask` 只读取已发布数据。加 `--json` 可获取完整结构化结果和证据 ID。管理命令继续输出 JSON。

当用户明确询问本人的当前画像，且模型判定摘要足够时，Context Agent 用一次 `query_user_data` 合并读取所需字段。返回齐全后直接组装证据，缺项则继续检索。其他任务中，同一轮发出的独立工具调用可以并发执行，分页和基于结果的补查需要等待上一轮。

日志中的“第 N 轮推理”在模型调用前打印，“此前已发出”统计已发出的站内查询。按“自动召回”编号计算工具请求次数，服务端的 `tool_call` 是同一请求的执行日志。合并查询直接命中时 `context_rounds=0`，任务识别和回答生成单独计。

Context Agent 只有两个只读 MCP 工具。模型根据问题自行选择工具、知识层级、来源和时间范围。

| 工具 | 用法 |
|---|---|
| `search_memories` | 按主题检索四层记忆。支持最低相关度、时间衰减、行为权重和个人文章热度排序，默认返回 5 条，最多 20 条 |
| `query_user_data` | 精确读取画像或按元数据查询。Fact 支持按日、自然周、主题分组和多个时间段对比，`limit=0` 只取统计，明细每页最多 20 条 |

两个工具均支持 OR、IN、NOT、按需选择明细字段和展开授权证据。详见[检索参数、示例和统计口径](../api/retrieval.md)。

```bash
./scripts/run_example.sh memories --dataset extended --knowledge-level fact --source-type view \
  --start 2026-09-22 --end 2026-12-22 --group-by week --stats-only --include-history
```

openGauss 保留原始记录和治理信息。每条已发生、可见且未被纠正策略排除的记录都有独立的 Fact 向量。历史查询可包含已过期记录，当前画像只依据符合归纳条件的证据。站内文章出处来自行为记录，无法搜索站内未读目录。Dashboard 仍可查看证据。

从旧版升级时先重启本项目的 Mem0 Server 和 Dashboard，再对现有用户、数据集各执行一次同步。首次扩展集同步会真实调用嵌入模型，后续复用未变化的索引。执行 `./scripts/run_example.sh ui` 时已运行的服务不会自动重启。

终端默认分色展示每轮模型调用、工具参数、查询序号、耗时和实际返回正文。【自动召回】表示 Context Agent 选择的站内工具。蓝色显示中间结果，紫色标明送入模型的内容，绿色显示最终回答。多个查询并发时按 #序号对应请求和返回。日志会包含个人画像、用户原话及文章内容，请注意终端录屏和日志文件的访问范围。

```bash
./scripts/run_example.sh 01 --color always    # 强制彩色
./scripts/run_example.sh 01 --details         # 追加工具原始结果与证据 ID
./scripts/run_example.sh 01 --color never     # 保留过程，关闭颜色
```

默认重定向到文件时关闭颜色，支持 NO_COLOR。`--json` 只输出结构化结果，跳过控制台跟踪。

- `01` 从 Mem0 读岗位、技能与当前工作，标明站点资料类别。个人职责以站点资料为准。
- `02` 通过 MCP 查浏览与收藏，站内文章按编号和标题标注，没有原文 URL 的记录不生成链接。
- `07` 至 `09` 由 Context Agent 选择个人证据和公开检索词，Answer Agent 调用 Tavily，按正文中的 [W1] 等编号附上检索返回的标题和 URL。检索摘要不能代替阅读全文。
- `10` 由 Context Agent 选择画像，独立导读节点处理指定文章，逐题列出理由与输入中的原文链接。校验不通过的条目可在时间预算内补查两轮，仍不足时报告实际数量。

```bash
./scripts/run_example.sh
./scripts/run_example.sh list
./scripts/run_example.sh 01
./scripts/run_example.sh 01 --json
./scripts/run_example.sh 02
./scripts/run_example.sh 09
./scripts/run_example.sh 10 --timeout 45
./scripts/run_example.sh ask '我对推荐提了什么要求？'
./scripts/run_example.sh ask '我昨天收藏了哪些文章？' --scope site
./scripts/run_example.sh ask '昨天我浏览了多少次，涉及几篇文章？只统计，不列明细。' --dataset extended --scope site
./scripts/run_example.sh ask '我收藏过哪些与推理优化相关的文章？' --dataset extended --scope site
./scripts/run_example.sh ask '推荐几篇我感兴趣的推理文章。' --scope web
./scripts/run_example.sh profile
./scripts/run_example.sh memories '记忆系统选型'
./scripts/run_example.sh memories --knowledge-level observation
./scripts/run_example.sh memories '推理优化' --profile-type interest
./scripts/run_example.sh document chat:S01:C01
./scripts/run_example.sh preview
./scripts/run_example.sh questions example/datasets/fixtures/question_articles.json --timeout 45
./scripts/run_example.sh ui
```

命令行选择 --user zhang 或 --user yi。编号 01–10 默认 extended，其余默认 baseline，可用 --dataset 另选。--level 取 0–3。

## 时间检索

`ask` 由 Context Agent 选择日期、模式、权重和半衰期。下面两条命令分别演示模型自主选择和直接调用同一条检索链路。直接查询适合固定条件比较排序，默认只看 active，加 `--include-history` 才包含已过期等历史事实。

```bash
./scripts/run_example.sh ask '找出12月1日至21日我浏览过的数据库系统相关文章，兼顾相关性和新近程度，标明日期。' --dataset extended --scope site --details

./scripts/run_example.sh memories '数据库系统' --dataset extended --knowledge-level fact \
  --source-type view --include-history --start 2026-12-01 --end 2026-12-22 \
  --temporal-mode balanced --half-life-days 14 --time-weight 0.3 --top-k 5
```

日期使用北京时间，包含 start，排除 end。默认 semantic 沿用 Mem0 原分，balanced 默认权重 0.3、半衰期 14 天，recent 默认权重 0.7、半衰期 7 天。编号演示和 ask 不接受直接查询的排序选项。演示以数据集业务时钟为准，详见[时间检索设计](../architecture/architecture.md#43-时间范围和排序)。

升级后同步所有使用中的用户和数据集，补齐派生记忆的证据时间。执行 `.venv/bin/python -m tests.evaluation.test_temporal` 可在已同步的张三扩展集上做只读联调，使用真实嵌入接口。

## 更新与验收

[数据库源表与导入说明](../api/spark-source.md) · 统一 Worker 启动后立即扫描 spark2012 的画像和行为表，每 10 分钟再扫描一次。发布成功后按源行版本回写 is_flash=1。

整套服务默认启动一个常驻 Worker，每 3 秒检查当前租户的待办，启动时和每小时核对远端清单。不同主体最多 4 个并行，同一主体串行。整个 Worker 共享 1 个摘要 LLM 请求名额和 3 个索引写入名额。详见[调度、优先级与调参](../architecture/incremental-sync.md#统一-worker-实际执行流程)。日志在 `.runtime/worker.log`。启动前设置 `MEM0_AUTO_WORKER=0` 可以跳过自动启动，已运行的进程不会因此停止。测试租户需在相同的 MEM0_TENANT 下单独运行 Worker 或手动同步。

[记录级同步协议与故障恢复](../architecture/incremental-sync.md) 包含变更 JSON 示例、表结构和一致性边界。同一来源的事实通过 Mem0 原生 update 保留 ID。撤回调用原生 delete，并清除含旧正文的删除历史。数据库接管的记录请直接更新源表。独立演示租户仍可用 events 和 changes 提交事件与变更。

```bash
./scripts/run_example.sh changes changes.json --user zhang --dataset extended
./scripts/run_example.sh status --user zhang --dataset extended
./scripts/run_example.sh sync --user zhang --dataset extended
# 单独运行统一 Worker
./scripts/run_example.sh worker-all --interval 3 --audit-interval 3600
```

下列操作会改变当前命名空间，建议在单独终端设置独立租户。纠正和撤回先使旧快照不可读，再由 sync 或 worker 处理。撤回删除运行库的副本，源样本文件保持不变。

```bash
export MEM0_TENANT=walkthrough
./scripts/run_example.sh sync
./scripts/run_example.sh events example/datasets/fixtures/events.json
./scripts/run_example.sh message example/datasets/fixtures/message.json
./scripts/run_example.sh status
./scripts/run_example.sh sync
./scripts/run_example.sh correct vLLM
./scripts/run_example.sh sync
./scripts/run_example.sh revoke A07
./scripts/run_example.sh withdraw chat:S01:C01
./scripts/run_example.sh sync
./scripts/run_example.sh personalization off
./scripts/run_example.sh personalization on
# 单主体模式和 worker-all 二选一，同一租户同时只能启动一个后台 Worker
./scripts/run_example.sh worker --interval 3
```

- [实时集成测试](../../tests/e2e/test_live.py) 通过 `./scripts/dev/run_tests.sh` 执行，创建独立随机租户，真实写入、查询和删除。测试结束清理该租户的已写向量，保留该租户的业务记录供排查。网络、额度、模型返回或来源校验异常可导致失败。
- `./scripts/run_example.sh infer` 在独立主体对 C01、C02、C04 运行 Mem0 原生 infer=True，展示实际事件和最终检索结果，随后清理实验数据。主流程使用受控 infer=False，画像由规则与真实模型分维度提炼，保留可核验来源。
- [当前实现与限制](../architecture/architecture.md) 和 [验收范围](test-cases.md) 区分单机实际行为与生产设想。

| 阅读目的 | 文档 |
|---|---|
| 查看现场检查与未达项 | [联调记录](联调记录.md) |
| 评审 Hindsight 能力如何迁移、哪些需要应用补齐 | [Demo 设计](../design/demo-design.md) |
| 检查存储、版本、证据链和异常恢复 | [架构与数据流](../architecture/architecture.md) |
| 按原问题走一遍演示 | [五问、纠正与十个菜单场景](demo-cases.md) |
| 核对原 T01–T22 和 Mem0 专项验收 | [测试用例](test-cases.md) |
| 评审生产部署、扩容和分级调度 | [生产目标架构](../architecture/production-architecture.md) |

## 用户数据

静态样本回放到北京时间 2026-12-22 12:00。已接入源表的用户默认使用北京时间实时时钟。两组数据分别建库、发布和计数，不能混用。

- **baseline** 用于五问与 T01–T22。读取[时钟与 12 篇文章](../../example/datasets/fixtures/baseline.json)、[张三的小样本](../../example/datasets/fixtures/100001_baseline.json)及[乙的数据](../../example/datasets/user_data/100002.json)中除 categories 外的顶层字段。乙的 C03 与 A11 用于越权测试。追加的 [E012](../../example/datasets/fixtures/events.json) 和 [C04](../../example/datasets/fixtures/message.json) 只在指定步骤使用。
- **extended** 用于菜单 01–10。默认租户从 spark2012 源表刷新。[两位用户的样本](../../example/datasets/user_data/README.md)各有 1,391 条分类记录，另有每人一条基本信息和 100002 的一条已授权顶层消息。可按[日索引](../../example/datasets/user_data/100001_daily.md)浏览。另附[项目场景素材](../../example/datasets/fixtures/scenarios.txt)，不重复导入。
- **导读输入** 为[五篇文章的标题、摘要及链接](../../example/datasets/fixtures/question_articles.json)，与 A01–A12 分开，禁止当作个人阅读史。

样本源自 hindsight_demo，已随项目提供[静态输入和阅读版](../../example/datasets/user_data)。架构图与用例按 Mem0 方案重新编写。原系统的联调结果不代表本方案已通过验证。程序和运行配置见上文，密钥和运行库不纳入版本管理。


## openGauss 存储与旧版升级

站点、管理后台、历史和向量使用同一实例的 `mem0` 库和 `mem0app` 模式。新部署运行 `./scripts/dev/run_stack.sh` 自动建表。已有旧版 SQLite 数据时，先停止 API、Worker 和其他写入进程，保持原来的 `MEM0_DATA_DIR`，依次运行以下命令。

```bash
./scripts/database/run_opengauss.sh
.venv/bin/python -m personainsight.migrations.migrate_sqlite
./scripts/dev/run_stack.sh
.venv/bin/python -m tests.integration.test_storage
.venv/bin/python -m tests.e2e.test_stack
.venv/bin/python -m tests.e2e.test_stack --user yi
```

迁移脚本对旧文件做快照，在一个事务内导入并逐表比较全部字段。目标表已有数据时拒绝覆盖。成功后旧文件移至 `.runtime/sqlite-backup-*/originals/`，其中含原文、账号和令牌信息，应限制访问并按保留策略清理。早期实验的独立历史存入 `spark_persona_core_archive_history` 和 `spark_persona_core_archive_messages`，不参与在线查询。迁移不重算向量。切换后如需回退，先停写并核对新增数据，旧快照只覆盖切换前的数据。

| 数据 | openGauss 表 |
|---|---|
| 原始记录、策略、发布清单 | `spark_persona_core_source_record`、`spark_persona_core_sync_user_state` |
| 同步任务、待处理标记、并发控制 | `spark_persona_core_sync_task`、`spark_persona_core_sync_pending_user`、`spark_persona_core_source_revision` |
| 记忆历史、每个作用域最近 10 条消息 | `spark_persona_core_memory_history`、`spark_persona_core_memory_message` |
| 管理账号、密钥、刷新令牌、请求日志、配置 | `spark_persona_console_auth_account`、`spark_persona_core_auth_api_key`、`spark_persona_console_auth_refresh_token`、`spark_persona_core_audit_request_log`、`spark_persona_core_system_config` |
| 正文、元数据、向量和全文索引 | `spark_persona_core_memory_vector_<模型与维度摘要>` |

[存储流程图](../assets/storage-flow.svg)展示从导入到发布的过程。站点按租户、数据集、用户锁定对应的版本行。原文与待处理标记一起提交，受管记忆的向量与历史同事务提交，业务清单另行提交，发布前仍需对账。Worker 通过 openGauss 会话锁串行处理同一主体。测试隔离请设置不同的 `MEM0_TENANT`。
