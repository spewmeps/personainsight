# PersonaInsight API

从项目根目录运行 `make install`。服务入口为 `python -m personainsight`，包含 HTTP、MCP、调度和执行进程。独立 stdio 工具入口为 `python -m personainsight.mcp`，须在受信任的进程环境中设置 SITE_USER 和 SITE_DATASET。生产使用 [Compose](../docs/deployment/compose.md)。

| 包 | 职责 |
|---|---|
| api、mcp | 管理路由、版本化 HTTP 工具接口和 MCP 传输 |
| tools | 工具注册、参数验证、权限检查和审计 |
| services、engine、models | 按主体编排同步与发布、事实与画像计算、检索和领域模型 |
| repositories、providers | 数据访问、Mem0、模型和搜索适配 |
| workers、migrations | 定时作业、租约、任务处理及数据库版本升级 |
| core、observability、cli | 配置、凭据、监控和运维入口 |

## 工具契约

MCP 与 HTTP 使用相同的工具名称、JSON Schema 和权限。令牌只能访问服务端配置的租户、用户和数据集。通过工具请求覆盖用户或租户会被拒绝。省略 tools 时默认开放 10 个只读工具，应用应按需缩小授权范围。写工具必须逐项列入 tools。调用日志保留工具名、主体摘要、结果和耗时，不输出令牌或消息正文。指标为 `persona_tool_calls_total`。

`add_memory` 接受经本人授权的消息，写入版本化来源，由 Worker 异步加工。示例请求体如下。

```json
{"message":{"session_id":"s1","message_id":"m1","occurred_at":"2026-12-21T10:00:00+08:00","consent":true,"content":"我偏好简短的技术摘要。"}}
```

首次版本为 1。更新使用 update_memory，提供完整 message 和下一版本 version。撤回使用 delete_memory，传入 add_memory 返回的 document_id 和下一版本 version。相同版本和内容可重试。这里的 document_id 对应 chat 来源，查询工具中的 memory_id 对应已发布记忆。submit_feedback 用于屏蔽本人可见的兴趣主题。授权前请核对数据来源和业务范围。

修改工具后运行 `make tools-docs` 刷新[工具说明](../docs/api/tools.md)。更新依赖时编辑 pyproject.toml 并运行 `make lock`，该命令同步 uv.lock 与容器使用的带哈希生产依赖清单。
