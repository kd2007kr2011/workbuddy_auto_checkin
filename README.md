# WorkBuddy 自动签到与 Telegram 远程控制

基于 `FXmonkey/workbuddy_auto_checkin` 的二次开发：保留已验证的签到、积分与猫猫
旅行业务逻辑，以 Telegram 替换飞书通知，并通过 Cloudflare Worker 远程触发
GitHub Actions。

## 功能

- GitHub Actions 每日定时签到、领取旅行奖励并按条件派出猫猫
- Telegram 接收完整执行报告，通知失败不影响业务结果
- `/run`、`/checkin`、`/status`、`/travel`、`/help` 命令
- Telegram webhook secret、用户白名单、KV 请求去重和命令冷却
- 查询命令与写操作分离，`status` 和 `travel` 不修改 WorkBuddy 数据

## 目录

```text
.github/workflows/   daily.yml 与 manual.yml
core/                可编程调用入口
telegram/            Bot API、命令解析和权限校验
worker/              Cloudflare Worker webhook
tests/               单元测试
wb_auto.py           已验证业务逻辑与 CLI
refresh_token.py     本机导出 WorkBuddy Token
DEPLOYMENT.md        部署说明
PLAN.md              项目计划
```

## 快速开始

1. 在本机运行 `refresh_token.py`，按提示获取 WorkBuddy Token。解密逻辑必须留在
   本机，不要迁移到 Actions 或 Worker。
2. 按 [DEPLOYMENT.md](DEPLOYMENT.md) 配置 GitHub Secrets、Telegram Bot 与
   Cloudflare Worker。
3. 在 GitHub Actions 手动运行 `WorkBuddy 远程任务` 验证配置。

本地测试：

```bash
python -m unittest discover -s tests -v
python -m py_compile wb_auto.py telegram/*.py core/*.py
```

本地任务示例：

```bash
python wb_auto.py --task full
python wb_auto.py --task checkin
python wb_auto.py --task status
python wb_auto.py --task travel
```

所需运行环境变量为 `WB_ACCESS_TOKEN`、`TELEGRAM_BOT_TOKEN`、
`TELEGRAM_CHAT_ID`，可选 `WB_ENDPOINT` 与 `WB_RESULT_FILE`。所有敏感信息均应
通过 Secrets 注入，禁止提交到仓库或打印到日志。

## 行为约定

- 完整任务保持幂等：已签到不重复领，旅行中不重复派，名额用完视为正常结果。
- 完整任务仍以签到是否达成为整体结论，猫猫模块异常会单独报告。
- `status` 只调用签到状态接口；`travel` 只调用旅行状态接口。
- Worker 只负责鉴权和触发 Actions，不接触 WorkBuddy Token。

## 多账号

主账号继续使用 `WB_ACCESS_TOKEN`。额外账号通过 GitHub Secret
`WB_EXTRA_ACCOUNTS_JSON` 配置，格式为账号显示名到 Token 的 JSON 对象：

```json
{"朋友A":"朋友A的WorkBuddy Token","朋友B":"朋友B的WorkBuddy Token"}
```

定时任务和手动任务会依次执行主账号与全部额外账号，并分别发送 Telegram 报告。
单个账号失败不会阻止后续账号执行。不要把上述 JSON 或 Token 提交到仓库。

详细配置、权限范围与 webhook 设置见 [DEPLOYMENT.md](DEPLOYMENT.md)。
