# 场景 10｜个性化阅读推荐的执行流程与源码导读

在 `example/` 目录运行以下命令。第一条看执行过程，第二条看结构化结果。两次运行会分别请求模型，结果可能不同。

```bash
bash run_demo.sh 10 --tool-mode mcp --uid 810026943
bash run_demo.sh 10 --tool-mode mcp --uid 810026943 --json
```

**这条命令把三份数据合成一组阅读建议。** 原始问题和候选文章来自本地文件，授权画像来自 MCP。问题生成 Agent 一次请求生成五条候选，客户端边接收边校验，把通过校验的推荐展示出来。执行到下发预览为止。

想快速读懂主线，先看 [Run.workflow](../agent/runtime.py) 中的 `if guide_input`，再看 [generate_guide](../agent/guide.py) 怎样组织输入和结果，最后看 [recommend](../question_agent/agent.py) 怎样消费模型输出。

## 1. 从上到下看执行流程

![场景 10 执行流程，包含画像读取分支、模型生成、文章导读和画像探索](guide-flow.svg)

图中 03～06 对应 LangGraph 的 `read_profile` 与 `guide_node`。完整节点顺序为 `prepare → read_profile → guide_node`。普通问答的 Context Agent 规划、Answer Agent 回答和联网搜索均不参与这条路径。

| 图中步骤 | 从哪里读 | 追踪什么 |
| --- | --- | --- |
| 01 启动 | [run_demo.sh](../run_demo.sh) → [run_example.sh](../../scripts/run_example.sh) → [__main__.py](../__main__.py) → [cli.py](../cli.py) | 脚本选择解释器并执行 `python -m example`。在 `remote_execute` 中，`10` 和 `questions` 都构造 `guide_input = (path, timeout)`，作用域固定为 `site`。 |
| 02 建立会话 | [remote.py](../remote.py) 的 `connect_tools`、`RemoteContext.verify` | UID 通过请求头 `X-Persona-UID` 传到 `/mcp`。先调用 `get_agent_state` 确认用户，再保存本轮状态。UID 不作为 `get_profile` 的参数。 |
| 03 取画像 | [runtime.py](../agent/runtime.py) 的 `Run.call`、`read_profile` 和 [guide.py](../agent/guide.py) 的 `guide_profile` | 观察 `result["items"]` 如何变成 `context["user_profile_context"]`。 |
| 04 生成 | [guide.py](../agent/guide.py) 的 `generate_guide` → [agent.py](../question_agent/agent.py) 的 `articles_from`、`recommend`、`stream_model` | 读取文章，创建不含 URL 的模型输入，选择提示词，发送一次流式请求。 |
| 05 校验 | [agent.py](../question_agent/agent.py) 的 `candidates`、`parse_candidate`、`build_card` | 查看模型原始候选、校验失败原因、文章编号和绑定后的链接。 |
| 06 输出 | [guide.py](../agent/guide.py) 的 `display` 和 [runtime.py](../agent/runtime.py) 的 `guide_node` | 每通过一条就调用一次展示回调。整批结束后汇总卡片、上下文、耗时和调用统计。 |

## 2. 数据如何进入模型

### 2.1 画像从哪里来

默认等级是 L3。若服务端关闭个性化，`Run.__init__` 将有效等级设为 L0。等级决定读取范围，模型只能看到程序交给它的正文。

| 有效等级 | 业务工具 | 模型可用的画像 |
| --- | --- | --- |
| L3 | `get_profile({})` | 全部已发布且有正文的画像字段 |
| L2 | `query_user_data` | 仅查询有效的 `preferences`，最多一条 |
| L0、L1 | 无 | 空对象 |

沿服务端继续追踪 L3，可从 [工具注册表](../../personainsight-api/src/personainsight/tools/registry.py) 进入 [get_profile](../../personainsight-api/src/personainsight/tools/profile.py)，再到 [Site.profiles](../../personainsight-api/src/personainsight/services/site.py)。服务端读取当前发布清单和有效画像记录，结合可见来源调用 [verified_claims 与 profile_fields](../../personainsight-api/src/personainsight/engine/knowledge.py)，返回前检查发布状态是否仍然有效。

下面用示意数据追踪一个字段。服务端返回的 `refs` 用于说明证据来源。

```json
{"interests":{"text":"关注智能体系统。","refs":["e1","e2"]}}
```

`Run.call` 将字段名展开为一行的 `field`，调用 `agent_evidence` 遮蔽正文中的当前工号。`guide_profile` 去除空白正文，只保留字段名和文本。`read_profile` 把结果写入图状态。

```json
{
  "question": "结合我的技术背景和当前工作，给出五条阅读推荐。…",
  "user_profile_context": {"interests":"关注智能体系统。"}
}
```

**数据边界**　遮蔽当前工号后，正文中仍可能包含姓名、团队等个人信息。画像正文会传给配置的导读模型，也会出现在结果的 `context` 中。分享调试输出前应检查这些字段。空画像可以继续生成文章导读，远程授权或版本校验失败则中止本轮。

### 2.2 原始问题和候选文章怎样合并

- 原始问题取自 [menu.json](../datasets/fixtures/menu.json) 的最后一项 `MENU[-1]`。修改场景 10 的用户请求时先看这里。
- 默认文章来自 [question_articles.json](../datasets/fixtures/question_articles.json)。也可执行 `bash run_demo.sh questions /绝对路径/articles.json --tool-mode mcp --uid 810026943`。
- `articles_from` 要求至少一篇文章，每篇提供非空 `title`、`summary` 和有效 HTTP(S) `url`。可选 `short_title` 最多 30 字。规范化并去除完全相同的记录后，标题与摘要总计最多 12000 字。
- `recommend` 按处理后的顺序从 1 编号。模型收到 `id`、标题、摘要和可选短标题。本地保留 URL，稍后用 `articles[id - 1]` 找回原文。程序不抓取网页全文。

在 `stream_model` 中查看 `payload["messages"]`。系统消息由 `SYSTEM` 加 `PERSONALIZED` 或 `ARTICLE_ONLY` 组成。用户消息是下列结构的 JSON 字符串，示例省略了部分文章和正文。

```json
{
  "question": "结合我的技术背景和当前工作，给出五条阅读推荐。…",
  "profile": {"interests":"关注智能体系统。"},
  "articles": [
    {"id":3,"title":"Sticky Until Saturated: Token-Aware Routing in llm-d","short_title":"更聪明的推理请求路由","summary":"文章研究多副本推理服务中缓存复用与负载均衡的矛盾。"},
    {"id":5,"title":"Seeing Through the Stack: End-to-End and Fine-Grained Tracing in llm-d","short_title":"看透大模型推理链路","summary":"文章介绍如何追踪一次请求在不同组件中的耗时。"}
  ]
}
```

## 3. 模型如何选择推荐方式

**模型判断内容关联，程序检查数据结构。** 画像非空时，提示词要求优先找出有事实依据的联系。仅有共同术语时，可以改为探索用户明确关注的主题。若只有表达偏好，提示词要求回到文章本身。程序不会用关键词判断用户是否真的对某项技术感兴趣。

| 模型输出的 `type` | `article_ids` | 用户看到的内容 | `dispatch_prompt` |
| --- | --- | --- | --- |
| `single_article` | 一个编号 | 推荐语引用一个《短标题》 | 问题和一条原文链接 |
| `multi_article` | 两或三个不同编号 | 共同问题和所有文章名 | 问题和每篇原文链接 |
| `profile_discovery` | 空数组，必须有画像 | 基于兴趣提出的探索建议 | 仅发送检索请求 |

三类可以混排。若文章都不相关，五条均可使用画像探索，但入口仍要求提供有效文章文件。只有画像提供时间依据时，才应写“最近关注”。“本周发布”可以作为下游检索条件，生成推荐时没有执行这次检索。

### 3.1 跟踪一条联读推荐

下面是模型返回的 `recommendations` 数组中的一个示例元素，可直接对照 `build_card` 的第一个参数。

```json
{
  "type": "multi_article",
  "article_ids": [3, 5],
  "recommendation": "结合你对智能体系统的关注，想知道一次请求到底慢在哪里吗？",
  "reason": "把请求分配策略和跨组件追踪结合起来，可以区分路由决策和排队等待。",
  "question": "智能体响应变慢时，怎样判断问题出在请求分配还是排队等待？"
}
```

1. `parse_candidate` 解析类型、编号和三个文本字段。`build_card` 按编号选中本地数组的第 3 和第 5 篇，检查编号、原文 URL、句长和重复项。
2. `bind_titles` 检查已引用的篇名，并在推荐语后补上缺失的“联读：《更聪明的推理请求路由》、《看透大模型推理链路》”。用户点击前即可确认范围。
3. `dispatch_prompt` 将短问题与本地链接组合。推荐理由只用于展示。此例实际生成的下发文本如下。

```text
智能体响应变慢时，怎样判断问题出在请求分配还是排队等待？

[《更聪明的推理请求路由》](https://llm-d.ai/blog/sticky-until-saturated-token-aware-routing)
[《看透大模型推理链路》](https://llm-d.ai/blog/end-to-end-and-fine-grained-tracing-in-llm-d)
```

### 3.2 同一画像，换成没有相关文章的场景

假设用户关注智能体系统，候选文章都在讲无关主题。模型可以返回以下对象。

```json
{
  "type": "profile_discovery",
  "article_ids": [],
  "recommendation": "根据你对智能体系统的关注，想看看本周有哪些值得读的工程实践吗？",
  "reason": "对比不同团队的实践，了解哪些方法有助于提高任务完成率。",
  "question": "帮我查找本周发布的智能体系统工程实践，精选三篇并附原文链接。"
}
```

此时 `articles = []`，`dispatch_prompt = question`。接入方可以把推荐语和理由显示在卡片上，等用户点击后将 `dispatch_prompt` 发给有检索能力的 AI。命令行只展示预览。

## 4. 为什么只调用一次模型，却能逐条显示

`stream_model` 通过 `endpoint("QUESTION")` 取得模型配置，启用流式响应和 JSON 对象模式。一次请求期望返回一个含五个元素的 `recommendations` 数组。

1. **接收片段**　读取 SSE 的 `data:` 行，提取增量文本。一个网络片段可能只包含半条推荐。
2. **还原对象**　`candidates` 累积文本，用 `JSONDecoder.raw_decode` 逐个取出完整对象。旧四列文本仍可用于文章导读。
3. **逐条处理**　`recommend.accept` 调用 `build_card`。合格时立即调用 `display`，失败时记录原因并继续处理后续对象。下发问题为 20～50 字单句，不包含书名。文章导读以问号结尾，画像探索也可用句号。
4. **结束批次**　收到五条有效推荐就关闭流。提前结束、超时或响应截断时保留已通过的条目，不发第二次请求。默认 `--timeout 30` 限制生成阶段，启动和画像读取另计。

## 5. 对照日志定位问题

| 现象 | 优先检查 |
| --- | --- |
| 只显示一次画像读取，服务端却有多次 MCP 请求 | `call_stats.tool_calls` 统计 `Run.call` 的业务调用。建连后及读取、生成前后还有 `get_agent_state` 校验，不计入该值。 |
| 生成了五条，但没有个性化表达 | 看 `context.user_profile_context` 是否为空、实际生效等级、`PERSONALIZED` 以及文章摘要能否支持关联。 |
| HTTP 200 后仍然没有推荐 | 先看“跳过候选推荐”和 `stop_reason`。在 `candidates` 看响应结构，在 `build_card` 看编号、标题、句长、重复项和链接。零条有效结果时 CLI 退出码为 1。 |
| 生成很慢或提前结束 | 对照 `timing_ms.retrieval`、`timing_ms.generation`、`first_question_ms`。最后一项记录首条有效卡片出现的时间，包含等待对象完整和通过校验的时间。 |
| 需要确认是否重复调用 | 查看 `call_stats.guide_model_calls`，正常为 1。`model_count` 是有效推荐条数。`context_model_calls`、`answer_model_calls` 和 `supplement_calls` 在本流程均为 0。 |

接入界面优先读取 `recommendations[]`。每条包含模型的五个字段以及程序补充的 `articles`、`dispatch_prompt`。兼容字段 `questions`、`reasons`、`sources` 按相同顺序排列。若要保留文章范围，点击时使用 `dispatch_prompt`，单独发送 `questions[i]` 会丢失链接。

## 6. 用离线测试验证理解

在仓库根目录执行以下命令。测试用模拟模型响应验证远程协议和推荐逻辑，无需真实用户或在线模型。

```bash
.venv/bin/python -m unittest tests.unit.test_demo_remote -k guide
```

打开 [test_demo_remote.py](../../tests/unit/test_demo_remote.py)，按想验证的行为查找测试。

| 要验证的行为 | 测试函数 |
| --- | --- |
| 完整画像进入模型，跳过普通问答规划 | `test_guide_passes_whole_profile_without_planning` |
| 同一批中混合导读与画像探索 | `test_guide_mixed_batch_validates_bindings` |
| 全部使用画像探索或画像为空 | `test_guide_discovery_only`、`test_guide_empty_profile_uses_article_only_prompt` |
| 联读篇名与下发链接一一对应 | `test_guide_joint_titles_and_dispatch` |
| 跨片段解析、截断保留、缺条不重试 | `test_guide_json_across_chunks_skips_only_invalid_items`、`test_guide_truncated_json_keeps_complete_cards`、`test_guide_partial_batch_never_retries` |
