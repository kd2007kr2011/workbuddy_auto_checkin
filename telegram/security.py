"""Authorization helpers shared by webhook implementations."""


def parse_allowed_ids(value):
    return {item.strip() for item in (value or "").split(",") if item.strip()}


def is_authorized(user_id, chat_id, allowed_ids):
    allowed = parse_allowed_ids(allowed_ids) if isinstance(allowed_ids, str) else set(allowed_ids)
    return str(user_id) in allowed or str(chat_id) in allowed
