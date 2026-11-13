# 旅行 Agent 学习示例

这是一个面向学习的旅行助手示例，用于展示以下相互独立的 Agent 开发概念：

- React 消费带有类型定义的 SSE 流式对话事件。
- FastAPI 负责会话状态、凭据、Agent 编排和取消操作。
- `query_weather` 是模型唯一可见的天气工具。
- 默认天气源返回按地点和日期生成的稳定伪随机模拟数据，也可切换到 Open-Meteo。
- 高德地图 MCP 仅提供经过白名单审核的地点、距离和路线能力。
- SQLite 保存会话、消息、运行诊断和用户确认过的旅行偏好。
- 左侧历史会话按最近活动排序，可新建会话并恢复尚未过期的消息记录。
- `search_travel_knowledge` 使用中文分词和 BM25 检索项目内置旅行资料。
- 侧栏显示本轮采用的记忆、待确认建议和带来源日期的知识引用。
- `backend/skills/trip-planner/SKILL.md` 定义可复用的行程规划策略。
- `backend/evals/travel-agent.json` 提供无需外部凭据的确定性 Agent 评测集。
- 真实运行模式固定使用 `gpt-5.6-sol` 模型和 `high` 推理强度。

## 快速开始

运行环境要求：Python 3.12+、`uv`、Node.js 22+ 和 npm。

以演示模式启动后端：

```powershell
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

在另一个终端中启动前端：

```powershell
cd frontend
npm install --registry=https://registry.npmjs.org/
npm run dev
```

浏览器访问 `http://localhost:5173`。演示模式使用固定的天气和路线数据，无需配置凭据即可体验完整界面。所有演示结果都会明确标记为演示数据。

## 接入真实服务

将 `backend/.env.example` 复制为 `backend/.env`，设置 `DEMO_MODE=false`，并填写以下配置：

```text
OPENAI_API_KEY=...
OPENAI_BASE_URL=https://api.openai.com/v1
AMAP_MAPS_API_KEY=...
AUTH_TOKEN_SECRET=至少 32 字节的随机密钥
OPENAI_MODEL=gpt-5.6-sol
OPENAI_REASONING_EFFORT=high
AGENT_ORCHESTRATOR=langgraph
WEATHER_PROVIDER=random
PREFERENCE_DB_PATH=data/preferences.db
RUNTIME_DB_PATH=data/runtime.db
KNOWLEDGE_DIR=knowledge
KNOWLEDGE_TOP_K=3
```

后端不会在浏览器响应、模型可见的工具输出、SSE 事件或日志中暴露这些配置值。如果指定模型不可用，或高德地图 MCP 工具清单与预期不兼容，启动和就绪检查会直接失败，不会自动切换模型或放宽校验。

非演示模式默认由 LangGraph 编排模型与工具节点。迁移期间可将 `AGENT_ORCHESTRATOR=legacy` 临时切回兼容循环；两种实现共用相同的工具路由、审批、缓存、重试和 SSE 事件契约。

非演示模式的会话、偏好和运行诊断接口要求 `Authorization: Bearer <token>`。当前参考实现使用 `AUTH_TOKEN_SECRET` 对包含 `sub` 和 `exp` 的载荷做 HMAC-SHA256 签名；部署到企业环境时，应在网关或 `PrincipalAuthenticator` 边界替换成 OIDC/JWT 验证。`profile_id` 仍只是资源标识，权限以 token 中的 `sub` 为准。

本地开发时，若 `APP_ENV=development` 且 `DEMO_MODE=false`，前端在首次收到 `401` 后会通过仅限回环地址访问的 `/api/auth/development-session` 获取 8 小时短期 Token，并自动重试请求。前端开发服务器也默认仅监听 `127.0.0.1`。该入口在演示模式和生产环境均返回 `404`，不会向浏览器暴露 `AUTH_TOKEN_SECRET`；生产部署仍必须接入企业身份提供方。

OpenAI 账号必须具备通过 API 调用 `gpt-5.6-sol` 的权限。本地 Codex 能够使用该模型，并不代表当前 OpenAI API 账号也拥有调用权限。

如需使用兼容 OpenAI Responses API 的中转服务，可通过 `OPENAI_BASE_URL` 配置 API 根地址。填写完整的 `/v1/responses` 地址时，后端会自动转换为 SDK 所需的 `/v1` 根地址。

## 验证

运行全部可重复执行的检查：

```powershell
.\scripts\verify.ps1
```

只运行离线 Agent 质量门禁并输出逐场景结果：

```powershell
cd backend
uv run python -m app.evaluation
```

命令返回非零表示至少一个关键场景失败；`--json` 可输出机器可读报告。

单独运行需要真实凭据的在线检查：

```powershell
cd backend
$env:RUN_LIVE_SMOKE = "1"
uv run pytest tests/test_live_smoke.py -q
```

在线检查会调用外部服务，因此不会包含在默认测试套件中。

## API 接口

- `GET /api/health/live`：存活检查。
- `GET /api/health/ready`：依赖项和服务就绪检查。
- `POST /api/conversations`：创建会话。
- `GET /api/conversations`：列出当前 principal 尚未过期的历史会话。
- `GET /api/conversations/{conversation_id}`：读取当前 principal 拥有的会话及消息。
- `POST /api/conversations/{conversation_id}/messages/stream`：提交消息并接收 SSE 流式响应。
- `GET /api/profiles/{profile_id}/preferences`：读取已确认的旅行偏好。
- `PUT /api/profiles/{profile_id}/preferences/{key}`：确认并保存一项旅行偏好。
- `DELETE /api/profiles/{profile_id}/preferences/{key}`：删除一项旅行偏好。
- `DELETE /api/profiles/{profile_id}/preferences`：清空该 profile 的旅行偏好。
- `GET /api/runs/{run_id}`：读取当前 principal 拥有的脱敏运行诊断。

`POST /api/conversations` 可接受可选的 `{ "profile_id": "<uuid>" }`，并返回
`conversation_id` 与最终采用的 `profile_id`。浏览器仅把该 UUID 用作本机演示数据的
关联标识。演示模式固定映射到本机匿名 principal；非演示模式不会把 UUID 当作凭据。

响应流可能包含 `message_start`、`reasoning_summary`、`tool_start`、`tool_result`、
`memory_context`、`memory_suggestion`、`citations`、`text_delta`、`itinerary`、
`message_end`、`error` 和 `heartbeat` 事件。`memory_suggestion` 只表示待确认建议，
不会自动写入 SQLite；`citations` 提供回答中 `[K1]` 等标记对应的标题、摘录、来源和
更新时间。`reasoning_summary` 是安全执行摘要，不是模型的原始隐藏思维链；
`tool_result` 仅包含脱敏后的关键结果。后端不会把 OpenAI 或 MCP 的原始事件直接转发给浏览器。

行程通过严格的 `submit_itinerary` 工具参数 Schema 校验后才会产生 `itinerary` 事件，不再从 Markdown 代码块中提取 JSON。模型可见工具统一应用超时、并发上限和有限重试；取消和参数校验失败不会重试。

会话、消息、Agent run 和工具调用诊断保存在 `RUNTIME_DB_PATH`。新表会在启动时幂等创建，现有偏好数据库无需迁移。诊断接口只返回标识、状态、时间、次数和 token 计数，不返回消息正文、提示词、工具参数或原始结果。

内置知识文档位于 `backend/knowledge`，全部标记为教学资料。它们用于演示检索、工具调用和
引用溯源，不代表实时票价、开放时间、交通管制或安全预警；实际出行应核对引用中的官方来源。

`WEATHER_PROVIDER=random` 为默认设置，生成明确标注为模拟天气的稳定伪随机结果。需要调用真实天气服务时可改为 `WEATHER_PROVIDER=open-meteo`。

## 已知限制

- SQLite 运行库适合本地或单节点部署；多写节点应将仓储实现替换为 PostgreSQL 等共享数据库。
- 当前版本不包含企业 SSO、预订、支付、语音或实时导航功能。
- demo 模式的匿名 principal 不提供多用户隔离；生产环境必须关闭 demo 模式并配置认证。
- 知识检索是离线 BM25 词法检索，不包含文档上传、网页抓取、向量数据库或语义嵌入。
- 界面展示路线详情和高德地图外部链接，不集成内嵌地图 SDK。
- 高德地图 MCP 工具名称采用严格白名单策略。上游 schema 发生变化后，需要重新审核白名单。
- `high` 推理强度可能增加响应时间和调用成本。

运行流程和信任边界详见 [架构说明](docs/architecture.md)。

