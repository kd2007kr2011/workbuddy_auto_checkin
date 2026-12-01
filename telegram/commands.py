"""Telegram command parsing and dispatch metadata."""

HELP_TEXT = """🐱 <b>WorkBuddy 自动化</b>

/run - 执行签到和猫猫旅行
/checkin - 仅执行签到
/status - 查询今日签到状态（只读）
/travel - 查询猫猫旅行状态（只读）
/help - 查看帮助"""

WORKFLOW_COMMANDS = {
    "/run": "full",
    "/checkin": "checkin",
    "/status": "status",
    "/travel": "travel",
}


def normalize_command(text):
    first = (text or "").strip().split(maxsplit=1)[0].lower()
    return first.split("@", 1)[0]


def resolve_command(text):
    command = normalize_command(text)
    if command in ("/start", "/help"):
        return {"kind": "help", "command": command}
    if command in WORKFLOW_COMMANDS:
        return {"kind": "dispatch", "command": command, "task": WORKFLOW_COMMANDS[command]}
    return {"kind": "unknown", "command": command}
