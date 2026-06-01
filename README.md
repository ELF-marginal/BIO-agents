# Agent 使用说明

本项目把一个“自然语言实验协议 -> API 工作流”的规划服务封装成 WebSocket 服务。机器人作为客户端连接服务器，发送任务文本，服务器调用 Main Agent 和 Plan Agent 生成 API 流程，再把规划结果返回给机器人。

## 如何使用

先安装依赖：

```powershell
pip install -r requirements.txt
```

确认 `configs/plan.yaml` 里已经配置好 LLM：

```yaml
llm:
  provider: "deepseek"
  api_style: "openai_chat"
  model: "deepseek-chat"
  api_key: "你的 API KEY"
  endpoint: "https://api.deepseek.com/chat/completions"
```

启动服务器：

```powershell
python run_websocket_server.py
```

默认监听地址是：

```text
ws://127.0.0.1:8765/ws
```

如果机器人在另一台设备上，把 `configs/websocket.yaml` 中的 `server.host` 改成：

```yaml
server:
  host: "0.0.0.0"
```

然后机器人连接服务器电脑的局域网 IP，例如：

```text
ws://192.168.1.23:8765/ws
```

### 发送规划请求

机器人向 WebSocket 发送：

```json
{
  "version": "1.0",
  "request_id": "0001",
  "type": "plan",
  "timestamp": "2026-06-01T10:00:00Z",
  "payload": {
    "task_no": 1,
    "protocol_text": "Add 10 uL buffer to tube A, then mix 5 times."
  },
  "options": {}
}
```

服务器返回：

```json
{
  "version": "1.0",
  "request_id": "0001",
  "type": "plan",
  "timestamp": "2026-06-01T10:00:02Z",
  "payload": {
    "task_no": 1,
    "sum_API": 2,
    "workflow": [
      {
        "API_no": 1,
        "API_name": "example_api",
        "args": {}
      }
    ]
  },
  "options": {}
}
```

机器人执行完成后发送：

```json
{
  "version": "1.0",
  "request_id": "0002",
  "type": "success",
  "timestamp": "2026-06-01T10:05:00Z",
  "payload": {
    "task_no": 1
  },
  "options": {}
}
```

机器人执行出错时发送：

```json
{
  "version": "1.0",
  "request_id": "0003",
  "type": "error",
  "timestamp": "2026-06-01T10:03:00Z",
  "payload": {
    "task_no": 1,
    "error_API_no": 2
  },
  "options": {}
}
```

也可以用手动客户端测试：

```powershell
python tests/manual_websocket_client.py --protocol-text "Add 10 uL buffer to tube A, then mix 5 times."
```

## 配置文件说明

### `configs/websocket.yaml`

控制 WebSocket 服务、消息 schema 和消息路由。

```yaml
server:
  host: "127.0.0.1"
  port: 8765
  path: "/ws"
  max_message_size: 1048576
```

- `server.host`：监听地址。单机测试用 `127.0.0.1`；给机器人连接时通常用 `0.0.0.0`。
- `server.port`：监听端口。
- `server.path`：WebSocket 路径。目前代码主要使用 host 和 port，路径用于约定连接地址。
- `server.max_message_size`：单条消息最大字节数。

```yaml
protocol:
  version: "1.0"
  require_request_id: true
  envelope_schema: "schemas/Websocket/envelope.schema.json"
```

- `protocol.version`：消息协议版本。
- `protocol.require_request_id`：是否要求消息带 `request_id`。目前配置保留，schema 本身要求该字段。
- `protocol.envelope_schema`：公共消息外壳 schema 路径。

```yaml
logging:
  save_messages: true
  save_dir: "runs/Websocket/messages"
```

- `logging.save_messages`：是否保存 WebSocket 收发消息。
- `logging.save_dir`：旧式保存目录。服务器启动后会自动改用本次运行目录，例如 `runs/server_时间/websocket/messages`。

```yaml
messages:
  plan:
    direction: "robot_to_main"
    schema: "schemas/Websocket/robot_plan_request.schema.json"
    handler: "handle_plan_request"
```

- `messages`：机器人发给 Main 的消息类型注册表。
- `direction`：消息方向，目前可读值包括 `robot_to_main`、`main_to_robot`。
- `schema`：该消息类型使用的 schema。
- `handler`：Main Agent 中处理该消息的方法名。

当前支持的机器人消息：

- `plan`：请求规划。
- `error`：反馈某个 API 执行出错。
- `success`：反馈任务执行完成。

```yaml
outgoing_messages:
  plan:
    direction: "main_to_robot"
    schema: "schemas/Websocket/main_plan_response.schema.json"
```

- `outgoing_messages`：Main 发给机器人的消息类型注册表。

### `configs/main.yaml`

控制 Main Agent 的智能体启用状态、Plan 输入文件和 Main 层日志。

```yaml
agents:
  plan:
    enabled: true
```

- `agents.plan.enabled`：是否允许 Main 调用 Plan Agent。
- 可选值：`true`、`false`。

```yaml
plan_inputs:
  start_lab_state_path: "tests/start_lab_status.yaml"
  terminate_lab_state_path: "tests/terminate_lab_state.yaml"
  api_domain_path: "tests/api_domain.yaml"
  safety_rules_path: "tests/safety_rules.yaml"
```

- `start_lab_state_path`：实验开始时的实验室状态文件。
- `terminate_lab_state_path`：实验步骤完成后希望调整到的终止状态文件。
- `api_domain_path`：可用 API 库文件。
- `safety_rules_path`：安全规则文件。

这些文件路径可以是相对项目根目录的路径，也可以是绝对路径。

```yaml
logging:
  save_main_events: true
```

- `logging.save_main_events`：是否保存 Main 层运行记录。
- 可选值：`true`、`false`。

### `configs/plan.yaml`

控制 Plan Agent 的层级开关、LLM 调用、提示词补充和 validator/repair 策略。

```yaml
plan:
  parser_enabled: true
  grounder_enabled: true
  validator_enabled: false
  repair_enabled: false
```

- `parser_enabled`：是否启用 parser。当前应保持 `true`，否则无法从文本解析协议。
- `grounder_enabled`：是否启用 grounder。当前应保持 `true`，否则无法生成 API workflow。
- `validator_enabled`：是否启用 validator。默认关闭。
- `repair_enabled`：是否启用 repair。默认关闭。

可选值均为 `true` 或 `false`。

repair 的实际触发条件是同时满足：

- `repair_enabled: true`
- `validator_enabled: true`
- validator 发现错误

```yaml
llm:
  provider: "deepseek"
  api_style: "openai_chat"
  model: "deepseek-chat"
  api_key: "你的 API KEY"
  endpoint: "https://api.deepseek.com/chat/completions"
  temperature: 0.0
  max_retries: 3
  timeout_seconds: 60
```

- `provider`：模型供应商名称，只作为记录标签使用。
- `api_style`：接口风格。目前支持 `openai_chat`，即 OpenAI Chat Completions 兼容格式。
- `model`：模型名称。
- `api_key`：直接写在配置里的 API key。
- `api_key_env`：可选。如果不想在配置里写 key，可以写环境变量名，例如 `DEEPSEEK_API_KEY`。
- `endpoint`：模型接口地址。
- `temperature`：采样温度。
- `max_retries`：请求失败后的最大重试次数。
- `timeout_seconds`：单次请求超时时间。

`api_key` 和 `api_key_env` 二选一即可。如果同时存在，优先使用 `api_key`。

```yaml
prompts:
  parser_append_path: "rules/Plan/prompt_parser.txt"
  grounder_append_path: "rules/Plan/prompt_ground.txt"
  repair_append_path: "rules/Plan/prompt_repair.txt"
```

- `parser_append_path`：追加到 parser 内置提示词后的调试提示词文件。
- `grounder_append_path`：追加到 grounder 内置提示词后的调试提示词文件。
- `repair_append_path`：追加到 repair 内置提示词后的调试提示词文件。

这些文件可以为空。为空时等于不追加。

```yaml
parser:
  require_json_output: true
  require_schema_validation: true
  max_chars: 8000
```

- `require_json_output`：保留配置项，表示期望 LLM 返回 JSON。
- `require_schema_validation`：保留配置项，表示期望做 schema 校验。
- `max_chars`：送入 parser 的协议文本最大字符数。

```yaml
grounder:
  require_json_output: true
  require_schema_validation: true
```

- `require_json_output`：保留配置项，表示期望 LLM 返回 JSON。
- `require_schema_validation`：保留配置项，表示期望做 schema 校验。

```yaml
validator:
  stop_on_error: false
```

- `stop_on_error`：validator 遇到第一个错误时是否停止。
- 可选值：`true`、`false`。

```yaml
repair:
  max_repair_rounds: 1
  only_when_unresolved: true
  allowed_issue_types:
    - "UnknownAPI"
    - "PreconditionViolation"
```

- `max_repair_rounds`：最多修复轮数。
- `only_when_unresolved`：保留配置项，表示只在存在未解决错误时修复。
- `allowed_issue_types`：允许 repair 处理的问题类型列表。

## 项目结构

```text
Agent/
  configs/
  rules/
  runs/
  schemas/
  src/
  tests/
  requirements.txt
  run_websocket_server.py
```

### 根目录关键文件

- `run_websocket_server.py`：启动 WebSocket 服务器的入口。
- `requirements.txt`：Python 依赖列表。
- `README.md`：本文档。

### `configs/`

存放配置文件。

- `websocket.yaml`：WebSocket 服务、消息 schema 和消息路由配置。
- `main.yaml`：Main Agent 配置，包括 Plan Agent 开关和 Plan 输入文件路径。
- `plan.yaml`：Plan Agent 配置，包括层级开关、LLM 配置、提示词追加路径、validator/repair 策略。

### `rules/`

存放提示词补充文件。

- `rules/Plan/prompt_parser.txt`：追加到 parser 内置提示词。
- `rules/Plan/prompt_ground.txt`：追加到 grounder 内置提示词。
- `rules/Plan/prompt_repair.txt`：追加到 repair 内置提示词。

### `runs/`

存放运行输出。每次启动服务器会创建一个新目录：

```text
runs/server_YYYYMMDD_HHMMSS/
  websocket/
  main/
  plan/
```

- `websocket/`：WebSocket 收发消息记录。
- `main/`：Main Agent 编排记录。
- `plan/`：Plan Agent 的 parser、grounder、validator、repair 中间输出。

### `schemas/`

存放 JSON schema。

- `schemas/Websocket/`：WebSocket 收发消息 schema。
- `schemas/Main/`：Main Agent 内部请求/响应 schema。
- `schemas/Plan/`：Plan Agent 内部 LLM 输入输出和 workflow schema。

### `tests/`

存放测试和占位输入文件。

- `manual_websocket_client.py`：手动发送一次 WebSocket plan 请求的测试客户端。
- `start_lab_status.yaml`：实验开始状态。
- `terminate_lab_state.yaml`：实验终止状态。
- `api_domain.yaml`：API 库。
- `safety_rules.yaml`：安全规则。

## `src/` 代码结构

```text
src/
  Main/
  Plan/
  Websocket/
  runtime/
```

### `src/Websocket/`

负责 WebSocket 通信层。它只处理连接、消息解析、schema 校验、路由和收发记录，不负责规划。

关键文件：

- `server.py`：WebSocket 服务启动和单机器人连接管理。
- `connection.py`：接收机器人消息、发送响应、保存消息。
- `message_registry.py`：读取 `configs/websocket.yaml`，建立消息类型注册表。
- `message_router.py`：把消息按 type 分发给 Main Agent。
- `validator.py`：根据 schema 校验输入和输出消息。
- `envelope.py`：处理公共消息外壳和错误消息格式。
- `errors.py`：WebSocket 协议相关异常。

### `src/Main/`

负责主控编排。Main 接收 WebSocket 消息，准备 Plan 输入，调用 Plan Agent，并把 Plan 结果转成机器人需要的 WebSocket schema。

关键文件：

- `main_agent.py`：Main Agent 主入口。
- `interface.py`：MainAgent 对 WebSocket 暴露的接口定义。
- `models.py`：Main 内部数据结构。
- `config.py`：读取 `configs/main.yaml`。
- `context_builder.py`：把 Main 任务转成 Plan 所需上下文。
- `schema_adapter.py`：WebSocket schema、Main 内部结构、Plan 结果之间的转换。
- `run_logger.py`：保存 Main 层运行记录。

### `src/Plan/`

负责规划。Plan 接收 Main 提供的协议文本、实验室始末状态、API 库、安全规则，逐层调用 LLM 或本地逻辑得到 API workflow。

关键文件：

- `plan_agent.py`：Plan Agent 对 Main 暴露的入口。
- `llm_plan_client.py`：统一 LLM 调用客户端。parser、grounder、repair 都通过它请求模型。

#### `src/Plan/models/`

- `contracts.py`：Plan 内部核心数据结构，例如 `ProtocolInput`、`ParsedProtocol`、`Workflow`、`PlanRequest`、`PlanResult`。

#### `src/Plan/pipeline/`

Plan 的核心流程。

- `planner.py`：串联完整流程：parser -> grounder -> validator -> repair。
- `parser.py`：把自然语言实验协议解析成结构化步骤。
- `grounder.py`：把结构化步骤转成 API workflow。
- `validator.py`：验证 API workflow，内部合并了 domain runner/simulator 逻辑。
- `repair.py`：修复 workflow，内部合并了 repair 和 LLM repair 逻辑。

#### `src/Plan/utils/`

Plan 工具函数。

- `config.py`：读取 yaml 配置和解析项目路径。
- `io.py`：创建目录、写 JSON。
- `prompts.py`：把 `rules/Plan/prompt_*.txt` 追加到内置提示词后。

### `src/runtime/`

运行上下文。

- `run_context.py`：每次服务器启动时创建独立运行目录，并提供 `websocket/main/plan` 三个输出路径。

## 当前链路

```text
机器人
  -> WebSocket plan 请求
  -> Websocket 模块校验与路由
  -> Main Agent
  -> Plan Agent
  -> parser
  -> grounder
  -> validator（默认关闭，只记录跳过）
  -> repair（默认关闭，只记录跳过）
  -> Main Agent 转换为 API response
  -> WebSocket 返回机器人
```

当前服务器只面向一个机器人连接。第二个机器人连接会被拒绝。
