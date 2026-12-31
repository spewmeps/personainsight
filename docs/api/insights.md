# 用户洞察查询 API

`POST /api/v1/users/insights` 读取当前租户已接入的 extended 数据。只接受字符串 `uid` 或 `w3id`，二选一。UID 为 1 至 19 位数字。W3ID 去掉首尾空格后区分大小写精确匹配。查询不会触发同步、模型生成或语义检索。可在后端 [Swagger UI](http://127.0.0.1:28888/docs) 查看请求和响应模型。

## 调用示例

管理员登录后把访问令牌放入环境变量 `ACCESS_TOKEN`。一次获取五个维度时，原始记录默认仅取第一页。

```bash
curl -sS http://127.0.0.1:28888/api/v1/users/insights \
  -H "Authorization: Bearer ${ACCESS_TOKEN}" \
  -H 'Content-Type: application/json' \
  -d '{"uid":"100001","include":["raw_data","panorama","memories","observations","profiles"]}'
```

已授权的业务系统可以按 W3ID 只取全景和画像。

```bash
curl -sS http://127.0.0.1:28888/api/v1/users/insights \
  -H "X-API-Key: ${INSIGHTS_API_KEY}" \
  -H 'Content-Type: application/json' \
  -d '{"w3id":"demo100001","include":["panorama","profiles"]}'
```

## 访问控制

管理员会话可查当前租户。普通会话、内部发布器和未授权密钥无权查询。通过已有的 `POST /api-keys` 创建密钥，或从 `GET /api-keys` 取得密钥的 `id`。在后端环境变量或根目录 .env 中按密钥 ID 配置授权，重新加载后端配置。示例中的 UUID 替换为密钥 ID，不能填写密钥明文、前缀或账号 ID。

```dotenv
INSIGHTS_GRANTS='{"00000000-0000-0000-0000-000000000001":{"tenant":"demo","uids":["100001","100002"],"scopes":["insights:panorama:read","insights:profile:read"]}}'
```

每个授权绑定一个与 MEM0_TENANT 一致的租户和明确的 UID 列表。两种查询方式都受此列表限制。请求多个维度时需要具备全部相应权限。授权缺失时不会自动缩减查询范围。审计日志记录请求 ID、调用方 ID、目标主体、请求维度、证据展开选项和结果，不记录正文。请限制日志访问。

| include 中的维度 | 所需权限 | 内容与分页 |
|---|---|---|
| raw_data | insights:raw:read | 已接入的标准化来源，含可见历史，默认 20 条，最多 100 条 |
| panorama | insights:panorama:read | 基本资料和当前有效的来源，按分类独立分页，每类默认 10 条，最多 50 条 |
| memories | insights:memory:read | 明确关注和长期偏好，默认 20 条，最多 100 条 |
| observations | insights:observation:read | 行为观察，默认 20 条，最多 100 条 |
| profiles | insights:profile:read | 当前发布的所有画像类型，最多每类一条 |

省略 `include` 默认请求除 raw_data 外的四项。全景查询没有原始数据权限时仅返回允许的结构化字段，AI 提问保留时间和来源编号，正文不返回。管理员或具有原始数据权限的调用方能在全景中看到有效来源的完整业务字段。

记忆、观察和画像包含 `evidence.count`、前 20 个 `source_ids` 和 `has_more`。显式传入 `expand_evidence: true` 还需 `insights:evidence:read`，它允许读取这批证据原文，包括已授权的用户消息。请仅向确需原文的调用方授予此权限。

## 筛选和翻页

```json
{
  "uid": "100001",
  "include": ["raw_data", "panorama", "memories", "observations"],
  "options": {
    "raw_data": {
      "source_codes": ["browse", "favorite"],
      "start": "2026-12-01",
      "end": "2027-01-01",
      "state": "active",
      "limit": 20
    },
    "panorama": {"source_codes": ["browse", "follow_tech"], "limit": 5},
    "memories": {"limit": 10},
    "observations": {
      "group": "reading",
      "direction": "technical_interest",
      "min_evidence": 2,
      "cross_article": true,
      "updated_since": "2026-12-01"
    }
  }
}
```

- 原始记录按发生时间倒序排列，日期采用北京时间，包含 start，排除 end。指定日期范围时排除没有发生时间的记录。可选状态有 active、expired、review、ended、superseded。未来、不可见、被屏蔽和未授权消息不会返回。
- 来源代码见 [来源配置](../../config/memory/sources.yaml)。原始数据另支持 identity 和 relation。全景基本信息单列，按分类过滤时汇总数字只计算选中分类。观察还可以按 topic 精确过滤，方向和组见 [观察配置](../../config/memory/observations.yaml)。
- 原始记录、记忆、观察将响应的 `pagination.next_cursor` 原样放到相应 `options.<维度>.cursor`。全景按分类传递，例如 `"panorama":{"source_codes":["browse"],"cursors":{"browse":"<上次该分类的 next_cursor>"}}`。保持筛选条件一致。游标绑定用户、版本和筛选条件。返回 409 时丢弃旧游标，从第一页重查。
- `pagination.has_more` 为 false 时已取完。统计和最早到期时间覆盖全部匹配记录。当前原始数据及全景在服务中先对该用户完整来源执行生命周期判断，再分页返回，单次读取成本随用户来源数量增长。

## 响应与有效期

顶层包含 request_id、status、as_of、user、snapshot 和 data。data 只含选中维度。以下为只查询全景时的示例。

```json
{
  "request_id": "example",
  "status": "success",
  "as_of": "2026-12-20T10:00:00+08:00",
  "user": {"uid":"100001","w3id":"demo100001","name":"示例用户"},
  "snapshot": {"version":"example-version","is_current":false,"sync_status":"queued","published_at":null},
  "data": {
    "panorama": {
      "status": "ready",
      "identity": {"name":"示例用户"},
      "summary": {"active_dimensions":1,"active_records":1,"next_expiration_at":"2027-01-09T00:00:00+08:00"},
      "dimensions": [{
        "code":"browse","name":"浏览内容","active_count":1,
        "validity":{"type":"ttl","ttl_days":30,"next_expiration_at":"2027-01-09T00:00:00+08:00"},
        "items":[{"source_id":"event:1","value":{"topic":"计算"},"occurred_at":"2026-12-10T17:00:00+08:00","expires_at":"2027-01-09T00:00:00+08:00"}],
        "pagination":{"limit":10,"has_more":false,"next_cursor":null}
      }]
    }
  }
}
```

全景只返回 as_of 时刻有效的记录，空分类省略。按来源规则从事件所在自然日零时计算 TTL，与显式 valid_until 取较早者。到期时刻起移出全景。validity.type 描述分类规则，包括 ttl、review、explicit、until_changed。以每条记录的 expires_at 为准，null 表示没有已知的到期时间。状态覆盖、取消和撤回可提前结束有效性。next_expiration_at 是下一条记录到期的时间。

snapshot.is_current 指发布版本是否仍匹配来源。published_at 取当前版本成功同步的完成时间，无可用时间时为 null。记忆、观察和画像仅从有效发布版本中读取，并核对索引内容和证据。ready 且 items 为空表示无结果。pending 表示等待生成，stale 表示版本已失效，failed 表示同步失败或读取校验失败。这三种情况都隐藏旧内容，顶层返回 HTTP 200 和 status=partial。只查询原始数据或全景时无需等待画像发布。

| HTTP | 处理 |
|---|---|
| 401 / 403 | 检查凭据、租户和所需权限 |
| 404 | 当前授权范围内未找到该用户 |
| 409 | AMBIGUOUS_W3ID 时改用 UID，SNAPSHOT_CHANGED 或 INVALID_OR_STALE_CURSOR 时重新查询 |
| 422 | 检查标识、维度、日期、分页和未知字段 |
| 503 | 检查后端依赖和授权配置 |
