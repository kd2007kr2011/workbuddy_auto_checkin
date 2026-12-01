# PLAN.md — WorkBuddy Telegram 自动化控制系统

## 一、项目目标

基于现有开源项目 `FXmonkey/workbuddy_auto_checkin` 进行二次开发，将原有的飞书通知功能替换为 Telegram Bot，并进一步增加 Telegram 远程控制能力。

项目最终实现：

1. 每天通过 GitHub Actions 自动执行 WorkBuddy 签到。
2. 自动领取每日签到积分。
3. 自动处理猫猫旅行，包括领取旅行奖励、判断旅行状态、派出猫猫。
4. 通过 Telegram 接收每日自动化执行结果。
5. 支持通过 Telegram 命令手动触发签到和查询运行状态。
6. 支持远程控制自动化任务，不需要打开电脑或登录 GitHub。

核心原则：保留原项目已经验证的业务逻辑，优先复用现有代码，不重复开发签到、积分和猫猫旅行功能。

## 二、技术架构

### 2.1 技术选型

| 模块 | 技术 | 作用 |
|---|---|---|
| 自动化执行 | Python | 执行签到及猫猫旅行 |
| 定时任务 | GitHub Actions | 每日定时运行 |
| 消息交互 | Telegram Bot API | 接收指令、发送通知 |
| 远程触发 | Cloudflare Workers | 接收 Telegram Webhook 并触发 GitHub Actions |
| 业务接口 | WorkBuddy API | 执行签到和旅行相关操作 |
| 凭证管理 | GitHub Secrets / Worker Secrets | 安全管理 Token |

### 2.2 系统架构

Telegram 用户发送指令：

Telegram → Telegram Bot Webhook → Cloudflare Worker → GitHub Actions → Python 自动化脚本 → WorkBuddy API

执行完成后：

Python 自动化脚本 → Telegram Bot API → 用户接收执行结果。

每日自动任务仍然由 GitHub Actions 的 Cron 独立触发，不依赖 Telegram 是否在线。

## 三、功能需求

### 3.1 每日自动化任务

保留原项目的全部核心业务逻辑。

| 功能 | 具体要求 |
|---|---|
| 每日签到 | 查询签到状态，未签到时自动领取 |
| 积分领取 | 获取签到结果和积分信息 |
| 猫猫状态 | 查询猫猫当前旅行状态 |
| 领取奖励 | 猫猫到家后自动领取旅行奖励 |
| 派出猫猫 | 判断旅行名额，符合条件时自动派出 |
| 异常处理 | 处理网络异常、认证失效和接口异常 |
| 结果汇总 | 生成统一的 JSON 执行结果 |

必须保留原项目的幂等性设计，避免重复签到、重复领取或重复派出。

### 3.2 Telegram 消息通知

删除原有飞书推送依赖，新增 Telegram 通知模块。

通知内容包括：

- 每日任务执行时间
- 签到成功或失败
- 今日获得积分
- 累计积分和连续签到天数（接口有返回时）
- 猫猫旅行状态
- 旅行奖励领取情况
- 异常信息及处理建议

消息示例：

🐱 WorkBuddy 每日自动化

📅 执行日期：2026-12-01

签到状态：✅ 成功

今日积分：+10

连续签到：12 天

猫猫旅行：
- 旅行奖励：已领取
- 当前状态：已派出
- 目的地：XXX

系统状态：运行完成

### 3.3 Telegram 远程控制

新增 Telegram Bot 命令处理功能。

| 命令 | 功能 | 操作类型 |
|---|---|---|
| /start | 启动机器人，显示使用说明 | 基础 |
| /help | 查看所有可用命令 | 基础 |
| /run | 手动执行完整自动化任务 | 写操作 |
| /checkin | 手动执行签到任务 | 写操作 |
| /status | 查询今日签到状态 | 只读 |
| /travel | 查询猫猫旅行状态 | 只读 |

要求：

1. 所有命令均需要进行 Telegram 用户身份校验。
2. 只有预先配置的授权 Chat ID / User ID 才能执行操作。
3. 未授权用户发送命令时，机器人拒绝执行。
4. 执行任务时返回任务已提交的提示。
5. 执行结束后主动推送执行结果。
6. 防止短时间重复触发任务。
7. 查询类命令不得修改 WorkBuddy 数据。

## 四、项目目录设计

在原有项目基础上进行适度重构。

```text
workbuddy_auto_checkin/
│
├── .github/
│   └── workflows/
│       ├── daily.yml
│       └── manual.yml
│
├── telegram/
│   ├── __init__.py
│   ├── bot.py
│   ├── webhook.py
│   ├── client.py
│   ├── commands.py
│   └── security.py
│
├── core/
│   ├── __init__.py
│   ├── checkin.py
│   ├── buddy.py
│   └── executor.py
│
├── wb_auto.py
├── refresh_token.py
├── requirements.txt
├── README.md
├── PLAN.md
└── .gitignore
```

说明：

- core：承载原有签到、积分领取和猫猫旅行业务逻辑。
- telegram：负责 Telegram 消息收发、指令解析和权限验证。
- .github/workflows：负责定时任务和手动触发任务。
- refresh_token.py：保留原有本机凭证导出逻辑。

具体重构时应优先复用原代码，不要求为了目录结构而大规模改写。

## 五、实施阶段

### Phase 1：项目分析与现状梳理

目标：充分理解原项目，确保二次开发不会破坏原有功能。

任务：

1. 获取并分析原项目完整代码。
2. 梳理 wb_auto.py 的执行流程。
3. 分析签到、积分领取和猫猫旅行的接口。
4. 分析原有飞书推送实现。
5. 分析 GitHub Actions 定时任务。
6. 梳理所有环境变量和 Secret。
7. 明确需要保留、替换和新增的模块。

交付物：
- 项目结构分析
- 业务流程说明
- 技术改造方案

### Phase 2：Telegram 消息通知开发

目标：实现 Telegram 替代飞书的基础通知能力。

任务：

1. 创建 Telegram Bot。
2. 实现 Telegram Bot API 客户端。
3. 实现文本消息发送。
4. 实现 Markdown 消息格式。
5. 实现请求超时和失败重试。
6. 将原有 push_feishu 替换为 Telegram 推送。
7. 修改环境变量读取逻辑。
8. 删除不再使用的飞书配置。

交付物：
- telegram/client.py
- Telegram 消息推送功能
- 修改后的 wb_auto.py

验收标准：
- 能够向指定 Telegram 用户发送消息。
- 每日签到完成后能够收到结果。
- 签到失败时能够收到错误信息。
- Telegram 推送异常不会影响签到业务结果。

### Phase 3：GitHub Actions 集成

目标：实现完整的云端自动化执行。

任务：

1. 保留原有 Cron 定时任务。
2. 修改 workflow 环境变量。
3. 增加 Telegram Bot Token 和 Chat ID。
4. 配置 GitHub Secrets。
5. 增加手动执行入口。
6. 检查 Actions 执行日志。
7. 验证执行结果推送。

交付物：
- daily.yml
- manual.yml
- 完整的 GitHub Actions 配置

验收标准：
- 每日能够自动运行。
- 不依赖本地电脑开机。
- 手动运行能够正常执行。
- Telegram 能够收到完整执行报告。

### Phase 4：Telegram 远程控制开发

目标：允许用户通过 Telegram 发送指令控制自动化任务。

任务：

1. 创建 Telegram Webhook 接收入口。
2. 使用 Cloudflare Workers 部署 Webhook。
3. 实现 Telegram 指令解析。
4. 实现用户身份验证。
5. 实现 GitHub Actions workflow_dispatch 触发。
6. 将指令参数传递给 GitHub Actions。
7. 实现 /run 和 /checkin。
8. 实现 /status 和 /travel。
9. 增加任务执行状态反馈。
10. 增加重复请求拦截机制。

交付物：
- telegram/webhook.py
- telegram/commands.py
- telegram/security.py
- Cloudflare Worker 部署代码
- GitHub Actions 手动触发配置

验收标准：
- Telegram 发送 /run 可以触发完整自动化任务。
- Telegram 发送 /checkin 可以单独执行签到。
- Telegram 发送 /status 可以查询签到状态。
- Telegram 发送 /travel 可以查询猫猫旅行状态。
- 未授权用户无法操作。
- 机器人能够反馈任务提交、执行结果和失败原因。

### Phase 5：安全性与异常处理

目标：保证系统长期稳定运行。

任务：

1. 所有敏感 Token 使用 Secrets 管理。
2. 禁止在日志中输出明文 Token。
3. 验证 Telegram Webhook 请求来源。
4. 对 Telegram 用户进行白名单校验。
5. 防止重复执行任务。
6. 增加接口请求超时和重试。
7. 处理 WorkBuddy Token 过期。
8. 处理 Telegram 网络异常。
9. 避免签到失败与通知失败相互影响。

特别注意：
WorkBuddy Token 仍然由原项目的 refresh_token.py 在本机导出，不能将本机凭证解密逻辑错误地迁移到 Cloudflare Workers 或 GitHub Actions。

### Phase 6：集成测试与部署

目标：完成整个系统的端到端测试。

测试项目：

| 测试场景 | 预期结果 |
|---|---|
| 每日定时运行 | 自动执行签到和猫猫旅行 |
| Telegram 发送 /run | 触发完整任务 |
| Telegram 发送 /checkin | 单独执行签到 |
| Telegram 发送 /status | 返回签到状态 |
| Telegram 发送 /travel | 返回旅行状态 |
| 未授权用户发送指令 | 拒绝执行 |
| WorkBuddy Token 过期 | 返回认证失败提示 |
| Telegram API 不可用 | 记录通知失败，不影响业务 |
| 重复发送执行指令 | 拦截重复任务 |
| 猫猫模块异常 | 不影响签到结果 |

最终交付：
- 完整可运行的项目代码
- Telegram Bot
- Cloudflare Workers 部署配置
- GitHub Actions 配置
- 环境变量配置说明
- 项目部署与使用文档

## 六、环境变量设计

### GitHub Secrets

| 名称 | 作用 |
|---|---|
| WB_ACCESS_TOKEN | WorkBuddy 访问凭证 |
| TELEGRAM_BOT_TOKEN | Telegram Bot Token |
| TELEGRAM_CHAT_ID | Telegram 消息接收 ID |
| WORKER_TRIGGER_TOKEN | Worker 与 GitHub 之间的触发认证凭证 |

GitHub Actions 还需要通过合适的仓库权限或专用 GitHub Token 触发 workflow。

### Cloudflare Workers Secrets

| 名称 | 作用 |
|---|---|
| TELEGRAM_BOT_TOKEN | 验证和调用 Telegram Bot API |
| TELEGRAM_WEBHOOK_SECRET | 验证 Webhook 请求 |
| GITHUB_TOKEN | 调用 GitHub Actions API |
| GITHUB_OWNER | GitHub 用户名 |
| GITHUB_REPO | 仓库名称 |
| ALLOWED_USER_IDS | Telegram 授权用户白名单 |

注意：GITHUB_TOKEN 应使用权限最小化的专用凭证，只授予所需仓库的 Actions 工作流触发权限。

## 七、开发约束

1. 不随意修改原项目已经验证的 WorkBuddy API 接口。
2. 保留签到和猫猫旅行原有业务逻辑。
3. 不重复实现已有功能。
4. 业务执行与消息推送必须解耦。
5. 所有敏感凭证不得写入源代码。
6. 所有远程操作必须经过权限验证。
7. 所有写操作必须考虑幂等性。
8. 每个阶段完成后进行测试，再进入下一阶段。
9. 优先采用简单、稳定的实现方式，避免不必要的技术复杂化。

## 八、最终验收标准

整个项目完成后，用户只需要：

1. 打开 Telegram。
2. 找到自己的 WorkBuddy Bot。
3. 发送 `/run`。
4. 等待机器人返回执行结果。

此外，即使用户不发送任何指令，GitHub Actions 仍会每天自动完成签到和猫猫旅行。

最终实现：

**自动执行 + 远程控制 + 实时通知 + 异常反馈 + 安全管理。**