"""Small dependency-free Telegram Bot API client."""

import json
import ssl
import time
import urllib.error
import urllib.request


class TelegramError(RuntimeError):
    pass


class TelegramClient:
    def __init__(self, token, timeout=15, retries=3):
        if not token:
            raise ValueError("Telegram bot token is required")
        self.base_url = "https://api.telegram.org/bot%s" % token
        self.timeout = timeout
        self.retries = retries

    def send_message(self, chat_id, text, parse_mode="HTML"):
        payload = {
            "chat_id": str(chat_id),
            "text": text,
            "disable_web_page_preview": True,
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode
        return self._call("sendMessage", payload)

    def _call(self, method, payload):
        data = json.dumps(payload).encode("utf-8")
        last_error = None
        for attempt in range(1, self.retries + 1):
            request = urllib.request.Request(
                self.base_url + "/" + method,
                data=data,
                method="POST",
                headers={"Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(
                    request, timeout=self.timeout, context=ssl.create_default_context()
                ) as response:
                    body = json.loads(response.read().decode("utf-8", "replace"))
                    if body.get("ok"):
                        return body.get("result")
                    raise TelegramError(body.get("description") or "Telegram API rejected request")
            except TelegramError:
                raise
            except urllib.error.HTTPError as exc:
                raw = exc.read().decode("utf-8", "replace")
                last_error = "HTTP %s: %s" % (exc.code, raw[:200])
                if exc.code < 500 and exc.code != 429:
                    break
            except Exception as exc:  # network and malformed responses
                last_error = "%s: %s" % (type(exc).__name__, exc)
            if attempt < self.retries:
                time.sleep(2.0 * attempt)
        raise TelegramError(last_error or "Telegram request failed")
