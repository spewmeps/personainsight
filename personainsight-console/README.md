# PersonaInsight 控制台

从项目根目录运行 `make up`。控制台默认使用 http://127.0.0.1:28999 ，通过同源路径 `/mem0-api` 访问后端。模型、数据库及服务凭据只交给后端。前端依赖使用 pnpm-lock.yaml 锁定。

登录后打开「系统管理 → MCP 工具调试」。输入独立的 MCP 客户端令牌，获取授权工具，展开 JSON Schema 并填写参数。调试页通过共享的 HTTP 接口执行真实调用，令牌仅保存在页面内存中。请优先使用专用只读令牌。协议级调试请使用 [MCP 客户端](../example/clients/mcp_client.py)。

本机单独启动控制台使用 `./scripts/dev/run_dashboard.sh`。完整说明见[控制台手册](../docs/development/dashboard.md)。
