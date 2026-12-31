# MCP 调用监控

## 升级已有服务

在项目根目录使用应用账号和后端 Python 环境，核对 `.env` 的连接、应用模式和租户。脚本只适用于已有 v5 应用库，执行期间使用初始化锁，出错回滚。可重复运行，不删除已有记录。新安装已包含这两张表，启动时也会检查缺表。

```bash
bash scripts/database/update_mcp_monitor.sh
bash scripts/database/update_mcp_monitor.sh --check
```

按原部署方式更新后端和控制台并重启。在控制台「系统管理 → MCP 调用监控」中选择今天。通过已授权的 MCP 客户端执行一次 get_agent_state，等待一个刷新周期后点击刷新，核对用户、时间、调用方和结果。记忆索引仍可从右上角和用户总览打开。旧的聚合计数无法还原成逐次明细。

## 身份和口径

- 保留 Bearer 令牌绑定及可信服务 UID 认证。可在每个 MCP_CLIENTS 对象内添加 `"client_id":"context-agent"`，未配置时显示 scoped_client。可信 UID 模式显示 service_uid，本地标准输入输出模式显示 stdio。
- 已认证请求可附带 `X-Persona-W3ID`，仅作为请求标识展示。关联 W3ID 和姓名取自已同步的当前用户资料。用户数按认证后的 UID 去重。按 W3ID 搜索会同时匹配资料和请求标识，排查不一致时请以 UID 为准。工具参数无需携带用户信息。
- 只有在原本就允许任意 UID 的受信网络，才能使用无令牌的 W3ID 请求。设置 `MCP_UID_ENABLED=1` 和 `MCP_W3ID_MAP='{"w001234":"100001"}'` 后重启，向 /mcp 传 `X-Persona-W3ID: w001234`。仅允许明确配置的映射，变更工号时需同步更新。令牌绑定和显式 UID 优先。不要在公网启用 UID 模式。
- 只统计进入工具执行入口的 MCP 调用，包括校验失败、权限拒绝、执行失败和取消。工具列表、入口认证失败和普通 HTTP 工具不计入。调用耗时从进入工具注册表到执行结束，不含网络传输。P95 为合并耗时分桶后的上界。
- 搜索和查询的返回数为实际返回的 items 条数，纯统计查询可为零。画像和状态按有无内容记为 1 或 0。查询字段数按显式投影和首条返回记录计算。
- 管理员接口 `GET /site/console/mcp-calls` 按当前租户、北京时间起止日查询。必填 start、end，最多 366 天，可选 q、tool、status、client。按每页末条的 called_at、id 传 before、key 继续。后续页省略汇总。

## 性能、保留与回退

每个进程最多新增一个写连接和一个监控查询连接。同步工具路径只更新内存计数和尝试入队，不等待数据库。后台批量写明细及小时分桶，单事务提交。独立连接仍共享数据库 CPU 和磁盘，请按实例数量预留资源并对照验证业务吞吐。初始参数可在 .env 调整，重启生效。

| 环境变量 | 默认值 | 含义 |
|---|---:|---|
| MCP_MONITOR_ENABLED | 1 | 设为 0 停止明细和小时统计写入，保留无用户标识的进程计数 |
| MCP_MONITOR_QUEUE | 10000 | 每进程最大排队条数 |
| MCP_MONITOR_BATCH | 200 | 单批条数上限 |
| MCP_MONITOR_FLUSH_MS | 2000 | 正常情况下最长攒批时间 |
| MCP_MONITOR_ROWS_PER_SECOND | 2000 | 每进程写入限速，按批次调节间隔 |
| MCP_MONITOR_DAYS | 30 | 逐次明细保留天数 |
| MCP_MONITOR_HISTORY_DAYS | 365 | 按用户、工具、调用方、结果和耗时分桶的小时统计保留天数 |

两表均含用户标识，仅限管理员。不会记录令牌、请求或响应正文、原始异常。启用期间后台按租户分批清理，每次每表最多 2000 行。停用采集也会暂停自动清理。回退可停用采集并重启，保留两张独立表即可。

队列满时直接丢弃新增明细。写入异常退避重试两次，连续失败时最长退避 30 秒。正常关闭最多等待 3 秒，异常退出或长时间故障可能丢失明细。监控页只汇总已持久化的数据。受保护的 /metrics 提供 persona_mcp_calls_total 及 persona_mcp_monitor_ 前缀的 enabled、queued、written、errors、dropped、lag。lag 表示最近成功批次最早调用开始到写入的秒数。生产告警应关注各进程的丢弃增量、错误增量和持续积压。

## 在测试库复测

在隔离的 openGauss 测试库执行下列命令。性能脚本用随机租户提交 5000 条模拟记录，校验明细和汇总总数后清理该租户。该测量仅覆盖采集入队开销。上线前仍需在相同业务负载下对比开关采集时的 MCP P99、同步吞吐、数据库 CPU 和磁盘写入量。

```bash
TEST_PROFILE_DB=1 .venv/bin/python -m unittest tests.integration.test_mcp_monitor
TEST_PROFILE_DB=1 .venv/bin/python tests/performance/mcp_monitor.py
```
