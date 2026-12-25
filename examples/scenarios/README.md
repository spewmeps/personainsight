# 从画像到依据

使用已完成同步的测试用户，按顺序执行以下只读调用。脚本会提示输入令牌。远程服务可通过 PERSONA_URL 指定 HTTPS 地址。

```bash
.venv/bin/python examples/mcp/client.py
.venv/bin/python examples/mcp/client.py get_profile
.venv/bin/python examples/mcp/client.py query_user_data '{"filters":{"knowledge_level":"fact"},"limit":5}'
```

从事实列表选取一个 memory_id，再用 get_memory 核对正文和 refs。使用 get_context 会请求向量服务。写工具仅支持授权的本人消息与偏好纠正，详见[工具说明](../../personainsight-api/README.md)。
