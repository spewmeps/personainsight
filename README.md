# PersonaInsight

[统一配置模板](.env.example) · [双服务部署](docs/deployment/compose.md) · [工具清单](docs/api/tools.md) · [本地 Agent 调试](demo/README.md)

PersonaInsight 把用户行为和站内内容整理成可追溯的记忆与画像。外部应用通过 MCP 或 HTTP 调用工具。Docker Compose 只启动两个应用服务。

| 服务 | 默认地址 | 职责 |
|---|---|---|
| [backend](personainsight-api/README.md) | [接口文档](http://127.0.0.1:28888/docs) | Mem0、定时调度、画像加工、MCP 和 HTTP 工具 |
| [dashboard](personainsight-console/README.md) | [控制台](http://127.0.0.1:28999/) | 管理、展示、审计与工具调试 |

## 启动

1. 在根目录运行 `make init`。它仅在缺少 `.env` 时复制隐藏文件 [.env.example](.env.example)。
2. 填写 `LLM_BASE_URL`、`LLM_API_KEY`，核对模型、嵌入维度、租户及来源表。使用外部 openGauss 时配置 `MEM0_DB_DSN`。本机数据库的系统要求见[开发指南](docs/development/development.md)。
3. 为每个外部调用方设置 `MCP_CLIENTS`，绑定已接入的数字用户 ID。生产环境留空或 `[]` 时拒绝外部工具请求。省略单个客户端的 `tools` 字段时只开放查询。
4. 开发机安装 Python 3.13、uv、Node 22 和 pnpm 10 后执行以下命令。仅使用 Docker 和外部数据库的部署步骤见[部署指南](docs/deployment/compose.md)。

```bash
make install
make build
make up
make status
```

使用 `make logs` 查看日志，`make restart` 重新加载配置，`make down` 停止容器并保留卷。定时任务和语义检索可能产生模型费用。

## 接入与本地测试

- MCP 地址为 `http://127.0.0.1:28888/mcp`。运行 `.venv/bin/python examples/mcp/client.py`，按提示输入令牌并列出工具。
- HTTP 通过 `GET /api/v1/tools` 获取工具定义，使用 `POST /api/v1/tools/{name}` 调用。参见 [HTTP 示例](examples/http/tools.http)。
- 本地运行 `make demo` 列出原有 10 个场景，`make demo ARGS=preview` 预览导读。问答、联网、逐步工具输出和本地 SSE 入口见 [Demo 手册](demo/README.md)。
- `make test` 运行无需模型的测试和上游校验，`make integration` 启动本机 openGauss 并执行数据库用例。真实服务联调另行执行，会消耗模型额度。

## 目录

| 目录 | 内容 |
|---|---|
| [personainsight-api](personainsight-api/src/personainsight) | Python 包、工具、业务引擎、适配器、任务与迁移 |
| [personainsight-console](personainsight-console) | Next.js 控制台 |
| [demo](demo) | 本地 Agent、追问生成、终端输出、流式调试及推理实验 |
| [examples](examples) | 客户端示例、[调用场景](examples/scenarios/README.md)及演示数据 |
| [config](config) | 观察规则、画像模型和调度策略 |
| [docker](docker) | 基础、本机和生产 Compose 配置 |
| [scripts](scripts) | 开发、数据库及发布脚本 |
| [tests](tests) | 单元、集成、端到端、效果评估和性能测试 |
| [monitoring](monitoring) | Prometheus 和 Grafana 模板 |
| [docs](docs) | [架构](docs/architecture/architecture.md)、[调度](docs/deployment/profile-scheduling.md)、[检索](docs/api/retrieval.md)与设计资料 |

根目录 `.env` 保存本机配置，`.runtime/` 存放数据库、日志和凭据，`.demo-data/` 存放运行数据。不要提交这些文件或移动已初始化的数据库目录。

Mem0 的 Apache 2.0 许可随[后端](licenses/LICENSE.mem0)和[控制台](personainsight-console/LICENSE)分别分发。详见[上游说明](docs/deployment/mem0-upstream.md)。
