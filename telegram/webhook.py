"""Portable Telegram update validation helpers.

Production webhook execution lives in ``worker/src/index.js`` because Cloudflare
Workers do not run CPython. Keeping parsing here makes the contract testable and
usable by alternate Python deployments.
"""

from .commands import resolve_command
from .security import is_authorized


def parse_update(update, allowed_ids):
    message = update.get("message") or {}
    sender = message.get("from") or {}
    chat = message.get("chat") or {}
    if not message or not is_authorized(sender.get("id"), chat.get("id"), allowed_ids):
        return {"authorized": False, "chat_id": chat.get("id")}
    return {
        "authorized": True,
        "chat_id": chat.get("id"),
        "user_id": sender.get("id"),
        **resolve_command(message.get("text")),
    }
