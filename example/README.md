# 本地调试与接口示例

| 需求 | 入口 |
|---|---|
| 调用已运行的服务，无需启动本地 Agent | [MCP 和 HTTP 客户端示例](clients/README.md) |
| 调试 Agent、追问和流式问答 | [Agent](agent)、[追问生成](question_agent)及下方命令 |
| 查看场景菜单、文章和事件输入 | [fixtures](datasets/fixtures) |
| 查看测试用户或导入 Spark 样本 | [用户样本](datasets/user_data/README.md) · [导入说明](../docs/api/spark-source.md) |

生产镜像不包含本目录。客户端示例直接调用已部署的接口，样本导入和 Agent 联调仅用于测试环境。

## 验证 LangChain Agent 和 Langfuse 上报

[验证脚本](verify_langchain_agent.py) 使用 [Langfuse 官方 LangChain 集成](https://langfuse.com/integrations/frameworks/langchain) 的 `CallbackHandler`。从仓库根目录运行 `uv pip install -r requirements.txt` 安装包含 Langfuse 的 demo 依赖。将以下配置填入根目录 `.env`，已有进程环境变量优先。

```dotenv
LLM_BASE_URL=https://your-model-host/v1
LLM_API_KEY=your-model-key
LLM_MODEL=Qwen3.8-27B
LLM_TIMEOUT=180
LANGFUSE_BASE_URL=http://localhost:3000
LANGFUSE_PUBLIC_KEY=your-project-public-key
LANGFUSE_SECRET_KEY=your-project-secret-key
LANGFUSE_TRACING_ENABLED=true
LANGFUSE_TRACING_ENVIRONMENT=development
LANGFUSE_DEBUG=false
```

填写脚本可访问的 Langfuse 服务根地址及同一项目的两项密钥。自托管服务的反向代理需要允许 SDK 访问 `/api/public/projects`、`/api/public/otel/v1/traces` 和回查路径 `/api/public/traces/{trace_id}`。请使用测试数据，脚本会上报完整对话和响应元数据。

```bash
.venv/bin/python example/verify_langchain_agent.py --verify
```

默认使用流式请求和 `stream_options.include_usage=true`。可追加 `--body request.json` 指定 curl 的 JSON 请求体，模型名始终来自环境配置。脚本先鉴权，再通过 Agent 的 `config.callbacks` 注册回调，结束时调用 `flush()`。加上 `--verify` 会等待并回查 Generation，单独打印 Trace ID 不代表服务端已接收。

按 Trace ID 查询，选择根节点 `verify-langchain-agent` 查看 Metadata 中的请求参数、`response_metadata` 和 `usage_metadata`。在 `ChatOpenAI` Generation 查看模型输入、输出和原生 Token 用量。若控制台显示 `usage_metadata None`，请检查模型服务是否返回了用量。排查导出失败时可临时开启 `LANGFUSE_DEBUG=true`，请勿分享含敏感数据的日志。

## 独立上下文检索 Agent

[context_agent.py](context_agent.py) 使用 LangChain `create_agent` 判断是否需要个人数据。需要时，模型根据站点时间调用只读工具，按需补查并选择证据编号。程序按编号返回已发布的事实、记忆、观察和画像，不生成业务回答。刚发生的行为要等同步和发布后才能查到。

在根目录 `.env` 配置支持工具调用的模型（`LLM_MODEL`、`LLM_BASE_URL`、`LLM_API_KEY`），从项目根目录运行以下命令。

```bash
python -m example.context_agent '什么是向量数据库？'
python -m example.context_agent --uid 100001 '我上周每天浏览了多少篇文章？'
python -m example.context_agent --uid 100001 '结合最近的阅读行为和当前工作，推荐学习方向'
```

在异步函数中也可以直接调用。

```python
from example.context_agent import run_context_agent

result = await run_context_agent(uid="100001", question="我最近关注哪些技术？")
for level in result["knowledge_levels"]:
    print(level, result["context"][level])
```

- `needs_context=false` 时跳过 MCP。需要查询但个性化关闭时返回 `status="disabled"`。
- `context` 固定包含 `fact`、`memory`、`observation`、`profile` 四个列表。`knowledge_levels` 列出选中证据所属的层。画像从 `context.profile` 读取。
- 精确查询事实时，`fact_pages` 保留各页查询条件、总数、分组和分页信息。只查统计时 `context.fact` 可以为空。
- `missing` 记录模型报告的资料缺口。`stats` 中的 `retrieval_rounds` 和 `tool_calls` 统计检索轮次和查询次数，不计身份和版本校验。

固定使用 MCP，读取 [mcp.toml](mcp.toml) 的服务、鉴权和 `[context_agent]` 配置。默认首轮最多并行 4 项、补查 2 项、合计 6 项。请将示例工号替换为可信调用方绑定的数字工号。令牌模式需设置 `require_uid=false` 和 `PERSONA_TOKEN`，调用时传 `uid=None`。服务需允许 `get_agent_state`、`query_user_data` 和 `search_memories`。模型会收到检索结果用于选取证据，请使用获准处理用户数据的模型服务。

## 后台启动本机 MCP

在项目根目录执行以下命令。需先配置好本地 Demo 的 Python 环境和数据库，或已有运行中的 Compose 后端。

```bash
./example/start_mcp.sh         # 后台启动或复用已有后端，检查 MCP
./example/start_mcp.sh restart # 重启本项目的本机 API，重新读取配置
./example/start_mcp.sh status  # 仅检查，不启动
```

启动时读取项目根目录的 `.env`，已有环境变量优先。修改配置后请用 `restart`，普通启动会复用已有后端。重启会短暂中断该 API 的其他请求。未运行时直接启动，Docker 等外部服务请通过原部署方式重启。仅在可信隔离环境需要工号访问时设置 `MCP_UID_ENABLED=1`，如已设置 `PERSONA_TOKEN`，可用 `PERSONA_TOKEN= ./example/start_mcp.sh status` 临时忽略令牌，确认输出显示“鉴权检查：工号模式”。

MCP 由后端提供，默认地址为 `http://127.0.0.1:28888/mcp`，可用 `MEM0_API_PORT` 修改端口。脚本只连接本机，检查 `/health`、`/ready`、MCP 初始化和工具列表，不查询用户数据。成功返回 0，失败返回非零。新启动的后端日志在 `.runtime/mem0.log`。

检查优先使用 `PERSONA_TOKEN`。未设置时先尝试工号模式，若被拒绝且未配置 `MCP_CLIENTS`，再使用本机 Demo 的 `.runtime/mcp.key`。自定义令牌模式请设置具有只读工具权限的 `PERSONA_TOKEN`。

## 本地与远程工具切换

默认按原有方式在本地运行，无需远程工具令牌。要长期使用远程 MCP，把 [mcp.toml](mcp.toml) 中的 `tool_mode = "local"` 改为 `tool_mode = "mcp"`，并填写服务根地址 `base_url`。仅设置地址和令牌不会改变调用模式。单次切换可用 `--tool-mode` 覆盖配置。

### 机机调用按工号查询

本地 Compose 默认开启。远程部署在后端环境设置 `MCP_UID_ENABLED=1`，并将后端收到的主机名和端口加入 `MCP_ALLOWED_HOSTS`。进入 `example/` 执行以下命令。

```bash
# 远程服务可设置 export PERSONA_URL=https://persona.example.com
./run_demo.sh profile --tool-mode mcp --uid 815741061
./run_demo.sh memories --tool-mode direct --uid 815741061 --top-k 3
./run_demo.sh ask '我最近关注什么？' --tool-mode mcp --uid 815741061 --debug
```

每次请求携带 `X-Persona-UID`，仅支持已接入的数字工号和 extended 数据集。MCP 的工号和令牌模式都只提供 get_agent_state、get_profile、query_user_data、search_memories，令牌只能进一步缩小范围。Agent 和 CLI 只读。业务服务可通过 HTTP 工具接口按工号读写，详见[部署说明](../docs/deployment/compose.md)。工号不证明身份，任何能访问后端的服务都能指定任意工号，请仅在隔离的可信环境开启。

单次问答结束时显示总耗时、启动至首段回答、检索与整理、回答生成。总耗时从 Python 入口开始计时，包含模块加载、连接和最终校验。首段回答时间从同一起点算起，与其他阶段重叠。检索与整理包含意图识别和证据选择，回答生成包含等待首段。使用 `--json` 时查看 `timing_ms` 中的 `total`、`first_output`、`retrieval` 和 `generation`，单位为毫秒。

### 单函数阅读推荐 Agent

使用 [DeepSeek 推荐场景用例](datasets/deepseek/README.md) 可对比 10 篇文章、5 个模拟用户和 30 个用例。在 `example/` 下执行 `python run_recommend_cases.py --list` 查看目录，执行 `python run_recommend_cases.py H01 H00` 对照同一批文章有画像和无画像时的结果。

[question_recommend_agent.py](question_recommend_agent.py) 仅暴露一个异步函数 `run_question_recommend_agent`。输入准备、画像读取和推荐生成均为函数内部的 LangGraph 节点。[run_question_recommend.py](run_question_recommend.py) 负责解析参数、读取文章和打印 JSON。安装项目 demo 依赖后，在 `example/` 目录执行以下命令。

```bash
# 默认使用五篇示例文章，不读取画像
python run_question_recommend.py

# 首页，使用 MCP 画像和默认文章
python run_question_recommend.py --uid 810026943 --scene home --count 5

# 栏目，使用文章、画像及文章所属部门
python run_question_recommend.py --uid 810026943 --scene column --column-name 推理引擎 --count 5

# 详情页，只输入当前文章
python run_recommend_cases.py D06
```

- 读取仓库根目录的 `.env`，同名环境变量优先。`QUESTION_MODEL`、`QUESTION_BASE_URL`、`QUESTION_API_KEY` 分别回退到对应的 `LLM_*` 配置，超时使用 `LLM_TIMEOUT`。模型接口需支持 OpenAI 兼容的 Chat Completions JSON 模式。
- `--uid` 使用 `PERSONA_URL` 或 [mcp.toml](mcp.toml) 中的 `base_url` 连接 MCP，要求服务端允许 UID 访问。画像正文会在遮蔽当前工号后发送给配置的模型。省略 UID 或指定 `--no-profile` 跳过 MCP。授权失败会报错。
- `--content` 接受 JSON 数组或文件路径，默认读取 [question_content.json](datasets/fixtures/question_content.json)。函数的 `content` 参数直接接收列表。标题、摘要和 HTTPS 原文地址必填。未知作者、部门填空字符串，技术要素填字符串列表。文章 URL 不发送给模型。模型选择文章并写出推荐语和下发问题，程序按完整书名绑定输入地址。空列表仅在有可用画像时生成探索建议。
- 首轮生成整批结果，格式、标题、字数或数量不符合要求时，最多再请求模型两次，仅重写未通过的条目。函数和命令行均直接返回列表，每项只有推荐语 `recommend` 和点击后发送的 `question`。命令行将条数不足的提示写入标准错误。可传入 `emit(number, card)` 逐条回调。

| 场景 | 提示词建议分布 | 五条时的参考数量 |
| --- | --- | --- |
| 首页 home | 文章结合画像 80%，仅画像探索 20% | 4 + 1 |
| 栏目 column | 文章结合画像 60%，仅画像探索 20%，部门 20% | 3 + 1 + 1 |
| 详情 detail | 总结与精读 40%，作者追踪、相似阅读和技术追踪合计 60% | 2 + 3 |

按 `count` 换算各类建议条数，模型可根据内容调整。无画像时，推荐语从文章里选一个容易理解的阅读理由，交替使用邀请、直接推荐和趣味发现等不同写法。具体技术问题留给点击后的下发问题。示例数据未提供部门，栏目场景会将部门份额转给文章。详情页每条都关联当前文章。

有文章时，栏目固定预留一条本周探索。传入 `column_name` 指定栏目名，默认显示“本栏目”。模型选取文章和技术要素并把完整书名写入下发问题，请求先概括该文，再查找本周新增的相关案例。输入文章本身不受发布时间限制。实际检索由点击后的下游 AI 执行。

首页单次最多生成 10 条。推荐语用提问或阅读邀请引出一个值得继续探索的问题，把答案留给点击后的分析。下发问题沿用同一对象、指标和范围。有画像时，推荐语直接联系读者手头的任务、取舍或关注的作者。首页按当前任务与标题、摘要的词语重合度和关注作者匹配情况调整候选顺序。文章与任务关联弱时，首页可改为仅画像探索，不把文章的测试条件当成用户需求。

推荐语含书名以 20～40 字为目标。用邀请、经验分享或主动服务的语气，说明点击后可以获得什么帮助。汉字逐字计数，英文单词和数字各计一项，空格和标点不计。模型在推荐语中把超过 5 项的书名缩写为前 5 项加 `...`，在下发问题中保留完整书名。推荐语使用无链接的《短书名...》，给出阅读建议。下发问题使用 `[《完整书名》](原文 HTTPS 地址)` 的 Markdown 格式。程序向模型提供原题分组作为计数参考，校验后保留推荐语原文。若重写后仍有字数偏差，保留格式合格且最接近目标区间的版本。纯画像探索无需引用文章。

```json
[
  {
    "recommend": "如果你在优化推理效率，推荐阅读《动态推测解...》，了解如何减少无效预测。",
    "question": "请结合[《动态推测解码》](https://huggingface.co/blog/dynamic_speculation_lookahead)分析草稿模型如何判断何时停止预测。"
  }
]
```

在 Python 异步函数内可以直接调用以下示例。作者和部门为示意数据。

```python
from question_recommend_agent import run_question_recommend_agent

content = [{
    "title": "动态推测解码",
    "url": "https://huggingface.co/blog/dynamic_speculation_lookahead",
    "summary": "根据草稿模型的置信度动态调整推测长度，减少无效预测。",
    "author": "示例作者",
    "department": "示例推理团队",
    "technical_elements": ["推测解码", "草稿模型"]
}]
result = await run_question_recommend_agent(uid="810026943", content=content, count=1)
```

### 文章导读（场景 10 和 questions）

[个性化阅读推荐的 LangGraph 流程与 Agent 源码](doc/个性化阅读推荐.md)

执行 `bash run_demo.sh 10 --tool-mode mcp --uid 810026943` 预览推荐，追加 `--json` 获取结构化结果。一次模型请求生成五条，逐条流式展示，不补查或重试。模型接口需支持流式 JSON 模式（`response_format: {"type":"json_object"}`），返回 `recommendations` 数组。旧四列文本和 Markdown 表格仍可用于文章导读。不足五条时保留有效条目并报告原因。

默认 `--json` 只返回 `recommendations`，不足五条时附加 `stop_reason`。每条包含展示用的 `recommendation` 和可直接下发的 `question`。设置 `QUESTION_INCLUDE_REASON=1` 后提示词和结果才会增加 `reason`，也支持 `true`、`yes`、`on`。例如在 `example/` 目录执行以下命令。

```bash
bash run_demo.sh 10 --json
QUESTION_INCLUDE_REASON=1 bash run_demo.sh 10 --json
bash run_demo.sh 10 --json --details
```

单篇示例（仅展示一条）：

```json
{
  "recommendations": [
    {
      "recommendation": "根据你对智能体系统的关注，推荐你阅读[动态推测解码](https://huggingface.co/blog/dynamic_speculation_lookahead)。",
      "question": "请阅读[动态推测解码](https://huggingface.co/blog/dynamic_speculation_lookahead)，动态推测解码能否有效提升智能体的响应速度？"
    }
  ]
}
```

模型在推荐语里引用编号，程序在推荐语和问题中填入相同的 Markdown 链接，联读时列全两三篇。画像有明确兴趣而文章关联弱时，模型可改为探索建议，问题仅包含独立检索请求。命令行只预览，点击后由调用方直接发送 `question`。

自定义文章须提供 `title`、`summary` 和有效的 HTTP(S) `url`。建议同时提供 `short_title`（不带书名号，最多 30 字），默认链接文本使用短标题，缺省时使用原题。

默认 L3 先调用一次 `get_profile`，再把已发布的全部画像正文、原始问题和文章标题及摘要交给问题生成 Agent。工号继续脱敏，不发送证据编号。不经过普通问答的 Context Agent 规划，也不按文章关键词裁剪画像。请确认所配置的导读模型可以接收这些个人信息。

L2 仅查询个人偏好，L0/L1 或关闭个性化时不读画像。身份和版本校验单独执行。在 `--json --details` 的 `call_stats` 中查看 `guide_model_calls` 和 `tool_calls`，有效推荐数见 `model_count`。

### 普通问答的检索轮数和耗时

`mcp.toml` 中的 `[context_agent]` 同时适用于 local、direct 和 mcp。默认每个问题最多规划两次，首轮最多并行 4 项，第二轮只针对缺少的证据、无效参数或分页补查，最多 2 项。两轮合计最多 6 次业务查询。将 `max_rounds` 改为 1 可禁用补查。身份和版本校验独立执行，不占检索次数。达到上限后会用现有证据回答并标明缺口。

终端显示每次规划耗时、每轮并行查询耗时、调用次数和检索分解。JSON 中 `timing_ms.planning_rounds`、`timing_ms.retrieval_rounds` 为每次规划和每轮并行查询的实际耗时数组，`assembly` 为检索阶段剩余的校验与整理时间。并行查询耗时按整轮经过的时间计算。计数见 `call_stats`，其中 `context_model_calls` 是规划模型调用次数，`retrieval_rounds` 是执行查询的批次，`tool_calls` 是站内查询次数。

### 令牌模式

将客户端 `require_uid` 设为 false，省略 `--uid` 时使用令牌。服务端设 `MCP_UID_ENABLED=0` 可关闭工号模式。

以下示例假设已切换至远程 MCP，从项目根目录执行。客户端自动拼接路径。令牌仅从环境变量读取。可以在项目根目录的本地 `.env` 配置 `PERSONA_URL` 和 `PERSONA_TOKEN`，也可以在当前终端设置。

```bash
export PERSONA_URL=https://persona.example.com
read -rsp '工具令牌: ' PERSONA_TOKEN; echo
export PERSONA_TOKEN

bash example/run_demo.sh profile
bash example/run_demo.sh memories --knowledge-level fact --top-k 5
bash example/run_demo.sh memories '近期兴趣' --top-k 3
bash example/run_demo.sh tool query_user_data --args '{"filters":{"knowledge_level":"profile"},"limit":4}'
bash example/run_demo.sh profile --tool-mode direct
bash example/run_demo.sh 01 --tool-mode mcp --debug
bash example/run_demo.sh ask '我昨天看过哪些文章？' --scope site
```

| 参数 | 查询方式 |
|---|---|
| `--tool-mode mcp` | 远程 Streamable HTTP，连接 `/mcp`，初始化会话后调用工具 |
| `--tool-mode direct` | 同一服务、同一工号或令牌，通过 `POST /api/v1/tools/{name}` 直接调用 |
| `--tool-mode local`（默认） | 原本地演示。画像和记忆在本地查询，Agent 用 stdio MCP 子进程 |

已知记忆编号时可运行 `./run_demo.sh memories --tool-mode mcp --uid 815741061 --memory-id <ID>`，只返回当前工号已发布的匹配记录。

远程模式下，`profile` 调用 `get_profile`。无查询词的 `memories` 调用 `query_user_data`，带查询词时调用 `search_memories`。这些远程查询无需本机数据库或模型密钥。`tool` 可指定[只读工具](../docs/api/tools.md)，仅 HTTP 提供的查询需选 `--tool-mode direct`。`--mcp-config /path/to/mcp.toml` 可切换配置，`PERSONA_URL` 优先于文件地址。跨主机推荐 HTTPS，工号模式也允许内网 HTTP。失败时不会回退到本地。

`ask`、`demo`、编号场景和 `questions` 在客户端编排 Agent，站内查询走所选远程接口。客户端需配置 `LLM_MODEL`、`LLM_BASE_URL`、`LLM_API_KEY`，联网场景还需 `TAVILY_API_KEY`。远程模式读取已发布数据，不自动同步样本，普通终端实时显示执行进度并逐段输出回答。首次输出回答前、持续生成期间和结束时会核对发布版本和个性化开关。若校验失败会中止，已显示的内容无法撤回。需要完整校验后再读取结果时使用 `--json`。远程文章引用使用工具返回的标题，不读取本地文章库。`sync`、导入、删除、`document`、Worker 等本地管理命令不受工具模式配置影响。

### 服务端配置

在服务端用 `openssl rand -hex 32` 生成随机令牌，将下面的占位符和用户 ID 换成真实值，写入服务端根目录的 `.env`。示例只授权问答和检索所需的四个工具。每个令牌只绑定一个已同步用户和数据集。

```dotenv
MCP_CLIENTS='[{"token":"替换为随机令牌","user":"100001","dataset":"extended","tools":["get_profile","query_user_data","search_memories","get_agent_state"]}]'
MCP_ALLOWED_HOSTS=persona.example.com
```

`MCP_ALLOWED_HOSTS` 填后端收到的 Host，非默认端口请包含端口。部署本版后端并按[部署说明](../docs/deployment/compose.md#外部-mcp-和-http-工具)重建服务，客户端设置同一令牌。不要把服务端密钥或令牌提交到 Git。已有服务只查询画像和记忆时可沿用相应工具权限。Agent 和显式传入 `--user` 或 `--dataset` 的命令需要新增的 `get_agent_state` 工具。令牌模式下 --user 只校验身份，切换用户需更换令牌。

## 定时写入 Spark 来源数据

在项目根目录激活已安装依赖的 Python 环境，确认 `.env` 中的 `MEM0_DB_DSN` 指向测试库。模拟器和 Worker 共用 `MEM0_DB_SCHEMA` 和 `MEM0_SPARK_SCHEMA`。可用 `python -m example check-db --debug` 核对连接和模式。以下示例使用默认来源模式，账号需要对 `spark.spark_ai_assistant_user_portrait` 和 `spark.spark_ai_assistant_user_portrait_feed` 有查询、插入及画像更新权限。脚本不建表，不依赖 API、模型或前端。

在 Linux 或 WSL2 中，从项目根目录运行 `example/` 下的管理脚本。如果已进入 `example/` 目录，可省略命令中的 `example/` 前缀。启动后立即写入一批，终端关闭后继续运行。

```bash
bash example/start_spark_simulator.sh dry-run  # 离线预览，不写库
bash example/start_spark_simulator.sh once     # 仅写一批
bash example/start_spark_simulator.sh start    # 后台启动，默认每 120 秒抽取 5 人
bash example/start_spark_simulator.sh status   # 查看进程、当前参数和最近日志
bash example/start_spark_simulator.sh logs     # 持续查看日志，Ctrl+C 退出查看
bash example/start_spark_simulator.sh stop     # 停止写入
```

修改配置时可只指定一个参数。配置保存在本机 `.runtime/spark-writer.conf`，数据库连接仍从项目 `.env` 读取。运行中修改后需重启，重启会立即写入一批。

```bash
bash example/start_spark_simulator.sh config --interval 60 --batch-size 10
bash example/start_spark_simulator.sh config   # 查看下次启动配置
bash example/start_spark_simulator.sh restart
```

`status` 显示运行中仅表示进程存活。请在 `.runtime/spark-writer.log` 查看“已提交”或具体错误。重复启动会复用已有进程，定时运行期间禁止执行 `once`。也可直接运行 `python example/spark_simulator.py --help` 查看前台参数。

[数据文件](datasets/spark_llm_users.json)内置 100 人和 24 篇论文。姓名取自公开人物，链接指向论文原文。工号、内部组织、奖项、访问和对话按研究方向生成，仅供联调。每轮默认随机抽取 5 个不同用户，每人的 UID 和工号固定。首次写入 11 类行为，再次抽中时刷新画像并追加 6 类内容互动。画像中的发布评论与行为表中的评论内容分别计入 22 个维度。预览和实际执行各自独立抽样。

每批在一个事务中写入，遇到用户冲突或数据库错误整批回滚，定时模式打印异常并在下一轮重新抽样。写入后 `is_flash=0`，需要另行启动 [Worker](../start_worker.sh) 才会同步到应用。停止脚本会保留已提交的数据。

## 首次运行、注入进度和清理

在项目根目录运行。执行 `bash example/run_demo.sh 01 --tool-mode local --debug` 时，程序先检查目标库当前模式下的应用表，缺表时按项目 DDL 补建，默认直接调用本地记忆服务，准备默认用户 `zhang` 的 `extended` 样本。完整的首次安装包含 27 张应用表，需要建表权限和向量类型，GaussDB 的 floatvector 路径使用应用端 BM25。不会创建数据库、账号或两张 Spark 业务来源表。旧版库请先按安装指南升级。补建表结构不能恢复丢失的历史数据。

前端 `28999` 和 PersonaInsight API `28888` 分开检查。可运行 `bash example/run_demo.sh start-api --debug` 单独启动或复用 API，检查并补建应用表，不注入样本。也可用 `bash start_frontend.sh --with-api --debug` 先检查后端再启动前端。调试模式会显示后端启动阶段，等待期间约每 5 秒报告一次状态。默认留空 `MEM0_SERVER_URL` 时，Demo 01 不启动 API。显式配置该地址才使用 HTTP。参见[记忆服务升级说明](../docs/deployment/mem0-upstream.md)。

服务已就绪时，命令会提示复用。若本机回环地址的配置端口拒绝连接，程序会使用当前 Python 环境在后台启动 `python -m example.api`，显示 PID 和日志路径。默认等待最多 300 秒，可用 `MEM0_START_TIMEOUT` 调整。启动失败时查看 `tail -n 60 .runtime/mem0.log`。远程地址或其他服务占用的端口不会触发自动启动。状态提示写入标准错误，不影响 `--json`。

自动启动的 API 在 Demo 结束后继续运行。需要停止本项目管理的本地服务（包括 Worker、Dashboard 和 API）时，在项目根目录运行 `bash scripts/dev/stop_stack.sh`。

也可以先单独准备数据。以下命令不调用模型或 HTTP 服务，使用与场景相同的数据库配置。

```bash
# 检查连接，执行 SELECT 1，不建表
bash example/run_demo.sh check-db --debug

# 补建缺表并导入样本，默认与 01 使用同一用户和数据集
bash example/run_demo.sh seed-demo --debug

# 仅预览匹配数量，不会创建新表或注入数据
bash example/run_demo.sh delete-demo --user zhang --dataset extended

# 核对数据库、模式、租户、用户和数量后再确认删除
bash example/run_demo.sh delete-demo --user zhang --dataset extended --yes
```

- 两个管理命令均支持 `--user zhang|yi` 和 `--dataset extended|baseline`，默认值为 `zhang` 和 `extended`。其他场景如使用了 `--dataset baseline`，清理时也要指定相同的数据集和租户。
- 每批最多处理 100 条。标准错误输出显示新增、跳过和提交状态。表结构先单独提交，示例记录在一个事务中导入，中途失败时回滚该批次及之前尚未提交的所有批次。可安全重试。普通重复运行不会重复导入。
- 删除按用户、数据集和租户隔离，只删除与注入清单中版本及内容一致的源记录。旧版 Demo 没有清单时，仅匹配原始样本中未修改的第一版记录。保留额外新增和已修改的数据，拒绝清理 Spark 管理的用户。
- 删除会保留版本、撤回和审计信息，并将变更加入同步队列。已生成的向量和画像需由 Worker 或对应数据集的 `sync` 处理。普通场景不会自动恢复已删除的样本，确需恢复时再运行 `seed-demo`。手动撤回或已修改的记录不会被覆盖。

## 本地 Agent 调试

从项目根目录运行。先执行 `make install` 安装包含 demo 可选依赖的 Python 环境和控制台依赖。沿用根目录 `.env`，无需另建配置。终端入口 `./scripts/run_example.sh`、`.venv/bin/python -m example` 和 `make example ARGS="..."` 使用同一套命令。

启动脚本优先使用 `PYTHON` 指定的解释器，其次依次查找项目 `.venv`（默认 Python 3.12.10）、已激活的 venv、非 base 的 Conda 环境、PATH 中的 `python` 或 `python3`。使用自己的环境时，可设置 `PYTHON=$(command -v python)` 并导出该变量。请确保已安装 Python 3.12 或 3.13 和 demo 依赖。可在项目根目录执行 `python -m pip install -e './personainsight-api[demo]'`，再运行 `./scripts/run_example.sh list` 验证。

脚本会将本仓库的 `personainsight-api/src` 加入当前进程及 MCP 子进程的 `PYTHONPATH`。切换 Conda 环境后，第三方依赖仍需在新环境中安装。在 `example/` 下可执行以下命令。

```bash
python -V  # 需要 Python 3.12 或 3.13
python -m pip install -e '../personainsight-api[demo]'
bash run_demo.sh list
bash run_demo.sh 01 --tool-mode local
```

### 排查数据库连接

华为 GaussDB 用户请先按[驱动指南](../docs/deployment/gaussdb-driver.md)配置应用驱动。

在 `example/` 下先执行 `bash run_demo.sh check-db --debug`。这条命令使用与场景相同的连接函数，仅执行 `SELECT 1`，不初始化用户数据，也不调用 HTTP API、MCP 或模型。通过后再执行 `bash run_demo.sh 01 --tool-mode local --debug`。

调试日志写入标准错误，包含解释器、项目配置文件、数据库配置来源、连接目标、驱动版本、耗时和失败调用位置。日志不输出完整 DSN 或密码。分享前请检查主机、库名、账号和本地路径。可在根目录 `.env` 设置 `MEM0_DEMO_DEBUG=1`，单次关闭用 `--no-debug`。

- 进程环境变量优先于根目录 `.env`。非空 `MEM0_DB_DSN` 使用外部数据库地址和端口，`MEM0_DB_PORT` 用于本地套接字。HTTP 服务地址由 `MEM0_SERVER_URL` 单独配置。
- 若提示 SASL 认证协商失败，先确认数据库端口、产品版本、账号认证策略以及该环境中 psycopg2 加载的 libpq 版本。可用厂商客户端在同一台机器、同一地址和账号下对照验证。不要将密码写入调试命令或发到聊天中。

### 沿用 mem0_demo 命令

完成根目录的 [安装配置](../docs/deployment/install.md) 后，可进入本目录继续使用原来的 `./run_demo.sh`。根目录下的 `make demo` 和 `./scripts/run_demo.sh` 也继续可用。所有入口都运行同一份 `example` 代码。

以下命令使用本地样本，假设已在测试机停止占用相同端口的 Compose 服务。请在同一终端执行，让 API 和命令行使用相同的测试租户。示例关闭自动 Worker，避免在手动测试时并发同步。若连接真实业务库，请先切换到独立测试库。

```bash
cd example
./run_demo.sh list
./run_demo.sh preview
export MEM0_TENANT=example_local MEM0_SOURCE_TENANT=disabled MEM0_AUTO_WORKER=0
./run_demo.sh ui
./run_demo.sh sync
./run_demo.sh sync --dataset extended
./run_demo.sh 02 --tool-mode local --details
./run_demo.sh 10 --tool-mode local --timeout 90 --json
./run_demo.sh ask '我昨天收藏了哪些文章？' --scope site --tool-mode local
./run_demo.sh questions fixtures/question_articles.json --tool-mode local --timeout 90
../scripts/dev/stop_stack.sh
cd ..
unset MEM0_TENANT MEM0_SOURCE_TENANT MEM0_AUTO_WORKER
```

| 任务 | 在 `example/` 中执行 |
|---|---|
| 默认五问 | `./run_demo.sh`，也可以执行 `./run_demo.sh demo --json` |
| 站内问答、历史查询、计划、提纲和周报 | `./run_demo.sh 01` 至 `./run_demo.sh 06` |
| 联网案例、技术选型、文章推荐 | `./run_demo.sh 07` 至 `./run_demo.sh 09`，需要 `TAVILY_API_KEY` |
| 文章导读和追问 | `./run_demo.sh 10 --timeout 90` |
| 画像、语义检索、原文 | `./run_demo.sh profile`、`./run_demo.sh memories '记忆系统选型'`、`./run_demo.sh document chat:S01:C01` |
| 事件和消息写入 | `./run_demo.sh events fixtures/events.json`、`./run_demo.sh message fixtures/message.json`，再执行 `./run_demo.sh sync` |
| 纠正、撤销、删除、个性化开关 | `correct`、`revoke`、`withdraw`、`personalization on/off`，详见[原演示用例](../docs/development/demo-cases.md) |
| 增量任务、后台消费、原生推理 | `changes`、`status`、`worker`、`worker-all`、`infer`，详见[开发指南](../docs/development/development.md) |

原命令中的 `fixtures/文件名` 和 `user_data/文件名` 会从 [datasets](datasets) 读取。写入或撤回会改变测试用户的后续结果。查看 JSON 时，`complete=false` 表示本轮证据未覆盖全部需求，请结合 `selection.missing` 和实际返回的来源判断。

### 直接连接运行中的本机 Compose

使用本机 openGauss 且后端已启动时，可直接在 `example/` 运行 `./run_demo.sh 01 --tool-mode local`。无需再启动 `ui`。命令会同步扩展集样本到当前租户，请仅在测试环境运行。若要隔离测试用户，可先在当前终端设置 `export MEM0_TENANT=example_local MEM0_SOURCE_TENANT=disabled`。

显式设置的 `MEM0_SERVER_KEY` 优先。留空时，命令行会核对本机回环端口和当前项目挂载的状态目录，匹配后使用 `.runtime/compose/state/server.key`。独立启动的宿主机 API 使用 `.runtime/server.key`。两个文件可以不同，无需手工复制或修改权限。

若 `/site/index/page` 返回 401，先在项目根目录运行 `./compose.sh port backend 8000`，核对地址、Docker 查询权限及密钥文件读取权限。使用外部数据库或远程 API 时需要显式配置与后端一致的服务密钥。此处使用服务密钥，MCP 客户端令牌只用于外部工具接口。

### 与现有 Compose 并行调试

如果 Compose 正在使用本机测试库，可保留容器运行，在独立终端里执行下面的命令。该方式复用本机测试库的 Unix 套接字，另起一个回环 API，不启动第二个控制台和 Worker。不要用于生产数据库。结束后退出该终端即可清除临时变量。

```bash
cd example
export MEM0_TENANT=example_local MEM0_SOURCE_TENANT=disabled
export MEM0_API_PORT=38888 MEM0_SERVER_URL= MEM0_AUTO_DB=0
export MEM0_AUTO_DASHBOARD=0 MEM0_AUTO_WORKER=0 MEM0_BOOTSTRAP_ADMIN=0
./run_demo.sh ui
./run_demo.sh sync
./run_demo.sh 01 --tool-mode local --json
../scripts/dev/stop_stack.sh
```

### 无需模型和数据库

```bash
./scripts/run_example.sh list
./scripts/run_example.sh preview
./scripts/run_example.sh --help
.venv/bin/python -m unittest tests.evaluation.test_context
```

### 联调

使用专用测试库或隔离租户。勿与 Compose 同时占用相同端口或消费同一租户。先填写根目录模型和嵌入配置，联网场景还需 Tavily。样本位于 [datasets](datasets)，命令会写入数据库并可能产生模型费用。

```bash
./scripts/run_example.sh ui
./scripts/run_example.sh sync --user zhang --dataset extended
./scripts/run_example.sh 01 --tool-mode local --details --color always
./scripts/run_example.sh ask '我最近关注什么？' --dataset extended --level 3 --scope site --tool-mode local
./scripts/run_example.sh 10 --tool-mode local --json
./scripts/run_example.sh questions --tool-mode local --dataset extended --timeout 45
./scripts/run_example.sh memories --tool-mode local --dataset extended --knowledge-level fact --stats-only
./scripts/dev/stop_stack.sh --db
```

在 `--tool-mode local` 下，编号场景默认使用 extended 并先同步。自定义 ask 默认使用 baseline，切换数据集时先同步对应数据。可选用户为 zhang、yi。保留 `--level 0–3`、`--scope auto/site/web`、`--details`、`--json`、`--color` 和 `infer` 原生推理实验。完整参数见 [开发指南](../docs/development/development.md)。

本地 UI 启动 [example.api](api.py)，要求 MEM0_API_HOST 为 127.0.0.1。它在同一后端额外注册 `POST /v1/ask`，以 SSE 返回 delta、done 或 error。MCP_CLIENTS 留空时生成本机只读令牌 `.runtime/mcp.key`，绑定 zhang / extended。若已自行配置，则使用有 search_memories 和 query_user_data 权限的测试令牌。CLI 指定 `--tool-mode local` 时通过独立 stdio MCP 子进程调试。

```bash
curl -N http://127.0.0.1:28888/v1/ask \
  -H "Authorization: Bearer $(cat .runtime/mcp.key)" \
  -H 'Content-Type: application/json' \
  -d '{"question":"我最近关注什么？","scope":"site","level":3}'
```

本地调试服务启动后可运行 `./scripts/dev/run_tests.sh` 做真实模型联调，或执行 `.venv/bin/python -m tests.evaluation.test_retrieval` 评估检索。生产镜像中没有 Agent 和示例数据。

## 手动同步 Spark 画像与行为

从项目根目录运行，使用根目录 `.env` 的数据库、模型和租户配置。确认 `MEM0_TENANT` 与 `MEM0_SOURCE_TENANT` 一致。默认来源为 `spark.spark_ai_assistant_user_portrait` 和 `spark.spark_ai_assistant_user_portrait_feed`。命令会实际写入、调用模型并在发布成功后回写 `is_flash`，不会注入示例数据。建议先验证单个业务 UID。

```bash
# 按 W3ID 批量同步，按输入顺序逐个执行后退出
bash example/run_demo.sh spark-sync --w3id A001 B002 C003 --debug

# 也可用逗号分隔，--force 对每个指定用户生效
bash example/run_demo.sh spark-sync --w3ids A001,B002,C003 --force --debug

# 只同步指定用户，首次读取快照，后续处理增量
bash example/run_demo.sh spark-sync 100001 --debug

# 重新读取该用户的完整快照，包括已同步数据
bash example/run_demo.sh spark-sync 100001 --force --debug

# 扫描一次全部待同步用户，保留终端输出和真实退出码
mkdir -p .runtime
set -o pipefail
bash example/run_demo.sh spark-sync --debug 2>&1 | tee .runtime/spark-sync.log
```

W3ID 从 Spark 画像表按大小写精确匹配，去除首尾空格并按输入顺序去重。只处理指定的用户，不要求已有本地画像。找不到或匹配多个 UID 的 W3ID 会跳过并报告，其余用户继续执行。若有匹配异常、用户忙碌或同步未成功，批量命令返回非零。W3ID 列表不能与位置参数 UID 同用。命令无需启动 Worker。

普通同步会根据来源变化选择需要更新的观察方向和画像模型。终端分别输出用户记忆、行为观察、用户画像的已发布数量，显示“无需重算”表示沿用已核验的结果。指定 `--force` 会重新暂存完整来源、计算观察和画像，对有相应证据的摘要重新调用模型，可能产生额外调用费用。恢复中断的同版本发布时会复用已保存的计算计划。缺少有效证据的方向或模型不会生成内容。

控制台四张卡片的“最近同步”是该用户当前版本完成发布或核验的时间，“内容更新”按各模块现有记录分别统计。重复同步后内容相同时，原内容时间保持不变。页面每 15 秒检查一次，也可点击“刷新”。

包含此功能的新版后端容器可执行 `bash compose.sh exec -T backend python -m personainsight.cli.spark_sync 100001 --debug`。手动执行无需启动控制台。不要同时对同一用户重复执行。

- 终端显示用户进度、阶段、表、UID、异常行为 ID、错误原因和代码位置。异常明细不输出原始 SQL、凭据或正文。日志含业务标识，请限制访问。
- 一行画像或行为解析失败时保留旧版本，不确认坏行，继续处理其他有效行。画像 JSON 按一行处理。发布或数据库事务失败时保留待处理状态，继续下一个用户。修正数据后确保源行 `is_flash=0`，再按 UID 重跑。
- 退出码 0 表示本轮正常结束（包括无待处理用户）。部分成功、失败或未完成返回非零。数据库无法连接或整个来源表不可读时先排查连接、schema 和权限。
- 登录控制台，打开「同步任务 → 执行记录」，按 UID、部分成功或失败筛选，展开「查看原因」。每次最多展示前 10 条异常来源，完整逐条信息见手动执行输出。「定时任务执行」可展开最近一次定时任务错误。旧记录无法补回当时未保存的错误内容。
