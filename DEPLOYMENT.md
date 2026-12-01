# 部署指南

## Telegram 与 GitHub

通过 BotFather 创建机器人，然后在 GitHub Actions Secrets 添加：

| Secret | 用途 |
| --- | --- |
| `WB_ACCESS_TOKEN` | `refresh_token.py` 导出的 WorkBuddy Token |
| `TELEGRAM_BOT_TOKEN` | Telegram Bot Token |
| `TELEGRAM_CHAT_ID` | 接收执行结果的 Chat ID |
| `WB_EXTRA_ACCOUNTS_JSON` | 可选；额外账号名到 WorkBuddy Token 的 JSON 对象 |

`daily.yml` 每天自动执行完整任务。`manual.yml` 接收 `full`、`checkin`、
`status`、`travel` 四种任务；后两种严格只读。

## Cloudflare Worker

1. 创建 KV namespace，将 ID 填入 `worker/wrangler.toml.example`，再复制为
   `worker/wrangler.toml`。
2. 设置 Worker secrets：`TELEGRAM_BOT_TOKEN`、`TELEGRAM_WEBHOOK_SECRET`、
   `GITHUB_TOKEN`（仅授予目标仓库 Actions 写权限）、`ALLOWED_USER_IDS`
   （逗号分隔的 Telegram User ID 或 Chat ID）。
3. 设置 `GITHUB_OWNER`、`GITHUB_REPO` 和 `GITHUB_REF` 后部署。
4. 调用 Telegram `setWebhook`，URL 指向 Worker，并令 `secret_token` 等于
   `TELEGRAM_WEBHOOK_SECRET`。

Worker 验证 webhook secret 与用户白名单。KV 会去重 Telegram 重试请求，并对
同类命令设置 60 秒冷却。不要在日志中打印任何 secret。

## 命令

| 命令 | 行为 |
| --- | --- |
| `/run` | 签到、领取旅行奖励并按条件派出猫猫 |
| `/checkin` | 只执行签到 |
| `/status` | 只读查询签到状态 |
| `/travel` | 只读查询旅行状态 |
| `/start`, `/help` | 显示帮助 |

Worker 先回复“已提交”，GitHub Actions 完成后由 Python 脚本主动推送结果。
通知失败只记录在结果中，不改变签到任务的业务结论。

## 本地验证

```bash
python -m unittest discover -s tests -v
python -m py_compile wb_auto.py telegram/*.py core/*.py
```

真实执行前设置 `WB_ACCESS_TOKEN`：

```bash
python wb_auto.py --task status
python wb_auto.py --task travel
```
