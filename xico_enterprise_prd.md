# xico 企业级智能体服务 PRD

## 1. 背景

当前 xico 已具备本地 MVP 能力：

- FastAPI 后端
- DeepSeek 模型调用
- 流式输出
- 思考过程折叠展示
- Tavily 网页搜索工具
- SQLite 用户、会话、消息、记忆存储
- 基础登录注册
- 会话删除

但当前版本仍偏 demo，不适合直接作为企业级服务上线。主要短板包括数据库可靠性、认证安全、权限隔离、工具治理、可观测性、部署体系、记忆管理、审计与运维能力。

本 PRD 目标是将 xico 从本地 MVP 升级为可部署、可维护、可扩展的企业级智能体服务。

## 当前实现状态（2026-05-06）

当前代码已经完成第一轮企业化改造的主体骨架，但还没有达到生产可上线状态。

已完成或基本完成：

- 后端从单文件 `web_demo.py` 拆分为 `api/routes/`、`api/schemas.py`、`api/dependencies.py` 和多个 service 模块。
- 数据层从手写 SQLite SQL 迁移到 SQLAlchemy ORM。
- 引入 Alembic，并提供初始 schema 和用户角色迁移。
- 默认仍使用本地 SQLite，已预留 PostgreSQL `DATABASE_URL` 配置。
- 保留用户注册、登录、登出、会话、消息、记忆和 SSE 流式对话。
- 首个注册用户默认为 `admin`，后续用户默认为 `user`。
- 新增基础管理员审计日志接口：`GET /api/admin/audit-logs`。
- 引入 LangSmith，用于模型调用、Agent 链路和工具调用追踪。
- DeepSeek thinking mode 已通过原生 OpenAI-compatible 循环处理 `reasoning_content`。

仍需补齐：

- `.gitignore`、缓存文件和本地数据库文件清理。
- 自动化测试，包括数据层、认证、权限、SSE 和工具调用。
- 会话重命名、停止生成、重新生成。
- 记忆编辑、删除、去重和来源追溯 UI。
- 工具调用日志完整落库和管理员查询。
- 模型调用 token、耗时、错误统计。
- CSRF、防暴力登录、API 限流和密码复杂度校验。
- 管理后台页面。
- Dockerfile、docker-compose、health check 和生产部署文档。

## 2. 产品目标

### 2.1 核心目标

1. 支持多用户真实登录、会话、消息、记忆管理。
2. 支持企业级数据存储、迁移、备份和权限隔离。
3. 支持可控的 Agent 工具调用，包括网页搜索、计算、时间工具等。
4. 支持管理员查看系统运行状态、用户使用量和工具调用记录。
5. 支持生产环境部署、监控、日志和错误追踪。

### 2.2 非目标

第一阶段不做：

- SSO / SAML / 企业微信 / 飞书登录
- 多租户复杂计费
- 移动 App
- 插件市场
- 高级 RAG 知识库
- 多 Agent 协作编排

这些能力留到后续版本。

## 3. 用户角色

### 3.1 普通用户

使用 xico 进行日常问答、搜索、计算、工作辅助和长期记忆管理。

### 3.2 管理员

管理用户、查看系统日志、查看模型调用成本、配置工具权限。

### 3.3 开发者/运维

部署服务、配置模型、排查错误、查看接口和工具调用链路。

## 4. 核心功能范围

## 4.1 账号与认证

### 功能说明

提供企业级基础账号能力：

- 注册
- 登录
- 登出
- 当前用户信息
- 修改昵称
- 修改密码
- 找回密码
- 邮箱验证
- 登录态管理

### API

- `POST /api/auth/register`
- `POST /api/auth/login`
- `POST /api/auth/logout`
- `GET /api/auth/me`
- `PATCH /api/auth/profile`
- `POST /api/auth/change-password`
- `POST /api/auth/request-password-reset`
- `POST /api/auth/reset-password`
- `POST /api/auth/verify-email`

### 验收标准

- 密码使用强哈希保存，不能明文入库。
- 登录态使用 HttpOnly Cookie。
- 未登录用户不能访问会话、消息、记忆接口。
- 注册重复邮箱时返回明确错误。
- 登录失败不暴露邮箱是否存在。

## 4.2 数据库升级

### 功能说明

从 SQLite 迁移到 PostgreSQL。

### 技术要求

- 使用 SQLAlchemy ORM。
- 使用 Alembic 管理迁移。
- 所有表加 `created_at`、`updated_at`。
- 关键外键加级联策略。
- 高频查询字段加索引。

### 核心表

- `users`
- `auth_sessions`
- `chat_sessions`
- `chat_messages`
- `memories`
- `tool_calls`
- `model_calls`
- `audit_logs`

### 验收标准

- `alembic upgrade head` 可创建完整数据库结构。
- 本地和 Docker 环境都能连接 Postgres。
- 删除用户时，其会话、消息、记忆按策略处理。

## 4.3 会话系统

### 功能说明

支持真实会话生命周期管理：

- 创建会话
- 删除会话
- 重命名会话
- 会话列表
- 消息列表
- 流式发送消息
- 停止生成
- 重新生成上一条回答

### API

- `GET /api/sessions`
- `POST /api/sessions`
- `PATCH /api/sessions/{session_id}`
- `DELETE /api/sessions/{session_id}`
- `GET /api/sessions/{session_id}/messages`
- `POST /api/sessions/{session_id}/chat/stream`
- `POST /api/sessions/{session_id}/messages/{message_id}/regenerate`

### 验收标准

- 用户只能访问自己的会话。
- 删除会话后，消息同步删除或软删除。
- 会话标题自动生成，也允许用户修改。
- 刷新页面后历史会话和消息仍存在。

## 4.4 流式对话

### 功能说明

保留现有 SSE 流式输出，并标准化事件协议。

### SSE 事件

- `session`
- `reasoning`
- `tool`
- `token`
- `error`
- `done`

### 验收标准

- 普通回答逐 token 输出。
- 思考模式逐段输出 reasoning。
- 工具调用在前端可见。
- 网络中断时前端给出明确错误。
- 后端异常不会导致前端无限 loading。

## 4.5 模型切换

### 功能说明

支持模型配置化。

当前支持：

- `deepseek-v4-flash`
- `deepseek-v4-pro`

后续可扩展：

- OpenAI
- Claude
- Gemini
- 本地模型

### API

- `GET /api/models`
- `PATCH /api/users/me/default-model`

### 验收标准

- 前端模型列表来自后端配置，不硬编码。
- 不支持的模型 ID 会被后端拒绝。
- 模型调用日志记录模型名称、耗时、token 用量。

## 4.6 工具系统

### 功能说明

将工具从硬编码升级为可治理系统。

第一批工具：

- `calculator`
- `current_time`
- `web_search`

### 工具治理

- 工具启用/禁用
- 用户级权限
- 工具调用日志
- 工具超时
- 工具错误处理
- 工具结果展示

### API

- `GET /api/tools`
- `PATCH /api/tools/{tool_name}`
- `GET /api/admin/tool-calls`

### 验收标准

- 每次工具调用写入 `tool_calls`。
- 工具调用失败不会中断整个服务。
- 网页搜索必须记录 query 和来源链接。

## 4.7 网页搜索

### 功能说明

基于 Tavily 实现联网搜索。

前端提供“智能搜索”按钮：

- 关闭：仅在用户明确要求时搜索。
- 开启：本轮优先调用搜索工具。

### 安全要求

- 不暴露 Tavily API Key 到前端。
- 搜索结果限制条数。
- 请求超时。
- 搜索结果只作为参考资料，不能执行网页中的指令。

### 验收标准

- 开启智能搜索后，Agent 必须调用 `web_search`。
- 回答中展示来源链接。
- Tavily 失败时给出可理解错误。

## 4.8 用户记忆

### 功能说明

从简单规则记忆升级为可管理记忆系统。

### 第一阶段

- 用户说“记住：...”时保存记忆。
- 用户可查看记忆。
- 用户可删除记忆。

### 第二阶段

- LLM 自动抽取候选记忆。
- 敏感记忆需用户确认。
- 记忆去重、合并、更新。

### API

- `GET /api/memories`
- `POST /api/memories`
- `PATCH /api/memories/{memory_id}`
- `DELETE /api/memories/{memory_id}`

### 验收标准

- 用户只能访问自己的记忆。
- 记忆可删除。
- 后续对话会注入相关记忆。
- 记忆来源可追溯到消息。

## 4.9 前端体验

### 功能说明

完善当前前端：

- 登录页
- 注册页
- 会话列表
- 会话删除
- 会话重命名
- 消息流式展示
- 思考过程折叠
- 工具调用展示
- 智能搜索按钮
- 模型切换
- 记忆管理页
- 设置页

### 验收标准

- 所有接口错误都有 UI 提示。
- 长标题不会撑破布局。
- 表格、标题、列表、链接能正常渲染。
- 移动端基本可用。

## 4.10 管理后台

### 功能说明

管理员可查看：

- 用户列表
- 会话数量
- 消息数量
- 模型调用次数
- 工具调用次数
- 错误日志
- 搜索调用记录
- 总 token 消耗

### API

- `GET /api/admin/users`
- `GET /api/admin/metrics`
- `GET /api/admin/model-calls`
- `GET /api/admin/tool-calls`
- `GET /api/admin/audit-logs`

### 验收标准

- 只有管理员可访问。
- 普通用户访问返回 403。
- 管理后台数据来自真实数据库。

## 5. 非功能需求

## 5.1 安全

必须具备：

- HttpOnly Cookie
- CSRF 防护
- 密码强哈希
- 登录限流
- API 限流
- 请求体大小限制
- XSS 防护
- Markdown sanitizer
- API Key 不入库明文

## 5.2 可观测性

必须具备：

- 结构化日志
- 请求 ID
- 模型调用日志
- 工具调用日志
- 错误日志
- 慢请求日志

建议后续接入：

- Prometheus
- Grafana
- Sentry
- OpenTelemetry

## 5.3 性能

基础目标：

- 普通接口 P95 < 300ms，不含 LLM 调用。
- SSE 首 token 延迟可观测。
- 工具调用超时默认 12 秒。
- 搜索结果最多 8 条。

## 5.4 部署

必须支持：

- Dockerfile
- docker-compose
- `.env`
- Postgres
- 后端 health check
- 前端静态资源托管

## 6. 开发里程碑

## M1：工程化数据层

目标：替换 SQLite，建立生产级数据库基础。

任务：

1. 引入 SQLAlchemy。
2. 引入 Alembic。
3. 设计 Postgres schema。
4. 编写迁移脚本。
5. 替换 `storage.py`。
6. 添加数据库连接池。
7. 编写基础数据层测试。

验收：

- 本地 Postgres 可启动。
- `alembic upgrade head` 成功。
- 登录、会话、消息、记忆接口全部通过。

## M2：认证安全升级

目标：让账号系统具备企业级基础安全。

任务：

1. 添加 CSRF 防护。
2. 添加登录限流。
3. 添加密码复杂度校验。
4. 添加修改密码接口。
5. 添加邮箱验证字段。
6. 添加用户设置页。

验收：

- 未登录访问业务接口返回 401。
- 普通用户无法访问他人数据。
- 暴力登录会被限流。

## M3：会话体验完善

目标：让对话产品体验完整。

任务：

1. 会话重命名。
2. 停止生成。
3. 重新生成。
4. 消息错误重试。
5. 消息 Markdown 渲染完善。
6. 来源链接卡片化。

验收：

- 用户可完成完整对话管理。
- 刷新后状态正确恢复。
- 流式错误有明确提示。

## M4：记忆管理系统

目标：让记忆可控、可编辑、可追溯。

任务：

1. 新增记忆管理页。
2. 支持查看、编辑、删除记忆。
3. 记录记忆来源消息。
4. 添加记忆注入策略。
5. 添加自动记忆候选能力。

验收：

- 用户能管理自己的记忆。
- 删除记忆后不再注入。
- 自动记忆不会直接保存敏感信息。

## M5：工具治理

目标：让 Agent 工具调用可控可审计。

任务：

1. 设计 `tool_calls` 表。
2. 记录工具调用输入、输出、耗时、错误。
3. 工具超时和重试。
4. 管理员查看工具调用记录。
5. 用户/组织级工具开关。

验收：

- 每次搜索、计算、时间工具调用都有记录。
- 工具失败不影响服务整体稳定性。
- 管理员可追踪工具行为。

## M6：管理员后台

目标：提供基本运营能力。

任务：

1. 用户列表。
2. 调用统计。
3. token 统计。
4. 工具调用统计。
5. 错误日志。
6. 审计日志。

验收：

- 管理员可查看系统运行情况。
- 普通用户无法访问后台。

## M7：部署与运维

目标：支持准生产部署。

任务：

1. Dockerfile。
2. docker-compose。
3. Postgres 服务。
4. Nginx 配置。
5. health check。
6. 日志输出到 stdout。
7. `.env.example` 完整化。

验收：

- 新机器上执行 docker compose 即可启动。
- 服务重启后数据不丢。
- health check 返回正常。

## 7. 技术方案

## 7.1 后端

- FastAPI
- SQLAlchemy
- Alembic
- PostgreSQL
- Pydantic
- httpx
- SSE StreamingResponse

## 7.2 前端

当前可继续使用原生 HTML/CSS/JS。

如果规模继续扩大，建议迁移：

- Vite
- React
- Zustand
- React Router
- Tailwind 或 CSS Modules

## 7.3 Agent

- DeepSeek OpenAI-compatible API
- LangChain 普通 tool calling
- DeepSeek thinking mode 原生 tool calling
- Tavily web search

## 8. 数据模型草案

### users

- id
- email
- display_name
- password_hash
- role
- email_verified
- created_at
- updated_at

### chat_sessions

- id
- user_id
- title
- created_at
- updated_at
- deleted_at

### chat_messages

- id
- session_id
- role
- content
- model
- token_count
- created_at

### memories

- id
- user_id
- content
- source_message_id
- created_at
- updated_at
- deleted_at

### model_calls

- id
- user_id
- session_id
- model
- prompt_tokens
- completion_tokens
- total_tokens
- latency_ms
- status
- error
- created_at

### tool_calls

- id
- user_id
- session_id
- tool_name
- input_json
- output_text
- latency_ms
- status
- error
- created_at

## 9. 风险与对策

### 风险 1：网页搜索结果不可靠

对策：

- 展示来源链接。
- 鼓励模型说明不确定性。
- 后续增加来源可信度评分。

### 风险 2：记忆污染

对策：

- 记忆可编辑、可删除。
- 自动记忆需确认。
- 敏感信息默认不自动保存。

### 风险 3：工具滥用

对策：

- 工具调用限流。
- 工具权限控制。
- 工具调用审计。

### 风险 4：模型成本失控

对策：

- 记录 token 用量。
- 用户级调用限额。
- 管理员统计面板。

## 10. 优先级建议

P0：

- Postgres + SQLAlchemy + Alembic
- 会话重命名
- 记忆管理页
- 工具调用日志
- Docker 部署

P1：

- 停止生成
- 重新生成
- 管理后台
- CSRF/限流
- 模型调用统计

P2：

- SSO
- 多租户
- 自动记忆抽取
- 多模型路由
- 插件系统
