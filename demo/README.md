# 本地 Agent 调试

从项目根目录运行。先执行 `make install` 安装包含 demo 可选依赖的 Python 环境和控制台依赖。沿用根目录 `.env`，无需另建配置。终端入口 `./scripts/run_demo.sh`、`.venv/bin/python -m demo` 和 `make demo ARGS="..."` 使用同一套命令。

## 无需模型和数据库

```bash
./scripts/run_demo.sh list
./scripts/run_demo.sh preview
./scripts/run_demo.sh --help
.venv/bin/python -m unittest tests.evaluation.test_context
```

## 联调

使用专用测试库或隔离租户。勿与 Compose 同时占用相同端口或消费同一租户。先填写根目录模型和嵌入配置，联网场景还需 Tavily。测试数据位于 [examples/datasets](../examples/datasets)，命令会写入数据库并可能产生模型费用。

```bash
./scripts/run_demo.sh ui
./scripts/run_demo.sh sync --user zhang --dataset extended
./scripts/run_demo.sh 01 --details --color always
./scripts/run_demo.sh ask '我最近关注什么？' --dataset extended --level 3 --scope site
./scripts/run_demo.sh 10 --json
./scripts/run_demo.sh questions --dataset extended --timeout 45
./scripts/run_demo.sh memories --dataset extended --knowledge-level fact --stats-only
./scripts/dev/stop_stack.sh --db
```

编号场景默认使用 extended 并先同步。自定义 ask 默认使用 baseline，切换数据集时先同步对应数据。可选用户为 zhang、yi。保留 `--level 0–3`、`--scope auto/site/web`、`--details`、`--json`、`--color` 和 `infer` 原生推理实验。完整参数见 [开发指南](../docs/development/development.md)。

本地 UI 启动 [demo.api](api.py)，要求 MEM0_API_HOST 为 127.0.0.1。它在同一后端额外注册 `POST /v1/ask`，以 SSE 返回 delta、done 或 error。MCP_CLIENTS 留空时生成本机只读令牌 `.runtime/mcp.key`，绑定 zhang / extended。若已自行配置，则使用有 search_memories 和 query_user_data 权限的测试令牌。CLI 仍通过独立 stdio MCP 子进程调试。

```bash
curl -N http://127.0.0.1:28888/v1/ask \
  -H "Authorization: Bearer $(cat .runtime/mcp.key)" \
  -H 'Content-Type: application/json' \
  -d '{"question":"我最近关注什么？","scope":"site","level":3}'
```

本地调试服务启动后可运行 `./scripts/dev/run_tests.sh` 做真实模型联调，或执行 `.venv/bin/python -m tests.evaluation.test_retrieval` 评估检索。生产镜像中没有 Agent 和示例数据。
