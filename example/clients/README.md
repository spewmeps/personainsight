# MCP 和 HTTP 客户端示例

从项目根目录执行。先在服务端[配置调用方授权](../../docs/deployment/compose.md#外部-mcp-和-http-工具)。客户端只需要服务地址和对应的调用令牌，无需数据库或模型密钥。

## MCP 查询画像和依据

运行 `make install` 准备 Python 环境，使用 [mcp_client.py](mcp_client.py) 调用服务。

使用已完成同步的测试用户，按顺序执行以下只读调用。脚本会提示输入令牌。远程服务可通过 PERSONA_URL 指定 HTTPS 地址。

```bash
.venv/bin/python example/clients/mcp_client.py
.venv/bin/python example/clients/mcp_client.py get_profile
.venv/bin/python example/clients/mcp_client.py query_user_data '{"filters":{"knowledge_level":"fact"},"limit":5}'
```

从事实列表选取一个 memory_id，再用 get_memory 核对正文和 refs。使用 get_context 会请求向量服务。写工具仅支持授权的本人消息与偏好纠正，详见[工具说明](../../docs/api/tools.md)。

## HTTP 调用

用支持 `.http` 文件的 REST Client 打开 [tools.http](tools.http)，设置客户端进程环境变量 `PERSONA_TOKEN`。按需修改 `@base`，先获取工具列表，再调用已授权的查询工具。不要把令牌写入示例文件。
