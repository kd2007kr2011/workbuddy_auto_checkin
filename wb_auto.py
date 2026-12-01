#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WorkBuddy automation: check-in, buddy travel and Telegram reporting.

设计要点：
  1. 一次运行把签到与派猫都做掉；
  2. 先领已到家的旅行积分，再判断能否派新一趟；今日名额已用则不派；
  3. 签到与猫猫状态分开汇报；
  4. 猫猫失败不污染签到结论 —— 签到成功即整体成功。

凭证来自 GitHub Secret（由本机 refresh_token.py 注入），只读环境变量，不落盘、不打日志。
"""

import argparse
import datetime
import html
import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.request

from telegram import TelegramClient, TelegramError

DEFAULT_ENDPOINT = "https://copilot.tencent.com"
REQUEST_TIMEOUT = 20
MAX_RETRY = 3

CODE_NO_NETWORK = -1


def log(msg):
    print(msg, flush=True)


def masked(text):
    """把返回体里的 token 类字段脱敏后再落日志。"""
    if isinstance(text, dict):
        out = {}
        for k, v in text.items():
            if isinstance(v, (dict, list)):
                out[k] = masked(v)
            elif isinstance(v, str) and len(v) > 24:
                out[k] = v[:6] + "***" + v[-4:]
            else:
                out[k] = v
        return out
    if isinstance(text, list):
        return [masked(x) for x in text]
    if isinstance(text, str) and len(text) > 200:
        return text[:200] + "..."
    return text


def dig(obj, *keys):
    """逐层取值，任一层缺失返回 None。"""
    for k in keys:
        if isinstance(obj, dict) and k in obj:
            obj = obj[k]
        else:
            return None
    return obj


def as_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def request(url, headers, method="GET", payload=None, retry=True):
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    ctx = ssl.create_default_context()
    attempt = 0
    while True:
        attempt += 1
        try:
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT, context=ctx) as resp:
                raw = resp.read().decode("utf-8", "replace")
                try:
                    return resp.status, json.loads(raw)
                except ValueError:
                    return resp.status, {"raw": raw[:300]}
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            try:
                body = json.loads(raw)
            except ValueError:
                body = {"raw": raw[:300]}
            # 偶发 3xx（快速轮询时网关会短暂跳转）不是业务结论，退避后重试
            if 300 <= e.code < 400 and attempt < MAX_RETRY:
                log("  · 收到 %d 跳转，%.1fs 后重试（%d/%d）"
                    % (e.code, 2.0 * attempt, attempt, MAX_RETRY))
                import time
                time.sleep(2.0 * attempt)
                continue
            return e.code, body
        except Exception as e:
            # 只对网络抖动与 5xx 重试；写操作靠接口幂等，最多重试一次
            if not retry or attempt >= MAX_RETRY:
                return CODE_NO_NETWORK, {"error": "%s: %s" % (type(e).__name__, e)}
            log("  · 请求异常，%.1fs 后重试（%d/%d）" % (2.0, attempt, MAX_RETRY))
            import time
            time.sleep(2.0)


def get(url, headers):
    return request(url, headers, method="GET")


def post(url, headers, payload=None):
    return request(url, headers, method="POST", payload=payload)


def api_ok(code, body):
    return 200 <= code < 300 and (not isinstance(body, dict) or body.get("code", 0) == 0)


def unwrap(body):
    """真实返回统一是 {code,msg,data} 信封，业务字段都在 data 里。"""
    if isinstance(body, dict) and isinstance(body.get("data"), dict):
        return body["data"]
    return body if isinstance(body, dict) else {}


# ---------------------------------------------------------------- 签到

def run_checkin(headers, endpoint):
    """查状态 → 未签才领。返回 (ok, 汇报 dict)。"""
    scode, sbody = post(endpoint + "/v2/billing/meter/checkin-activity-status", headers)
    log("  [签到-状态] HTTP %s %s" % (scode, json.dumps(masked(sbody), ensure_ascii=False)))

    if scode == CODE_NO_NETWORK:
        return False, {"result": "NETWORK", "report": "网络不可达，签到未完成"}
    if scode in (401, 403):
        return False, {"result": "AUTH", "report": "认证被拒（HTTP %s），请重新运行 refresh_token.py 注入新 token" % scode}
    if not (200 <= scode < 300):
        return False, {"result": "ERROR", "report": "状态接口异常（HTTP %s）" % scode}

    status = unwrap(sbody)
    if dig(status, "active") is False:
        name = dig(status, "activity_name")
        return True, {"result": "INACTIVE", "report": "签到活动未开启" + ("（%s）" % name if name else "")}

    if dig(status, "today_checked_in") in (True, 1):
        return True, {"result": "ALREADY", "report": _fmt_already(status)}

    ccode, cbody = post(endpoint + "/v2/billing/meter/daily-checkin", headers)
    log("  [签到-领取] HTTP %s %s" % (ccode, json.dumps(masked(cbody), ensure_ascii=False)))

    if ccode == CODE_NO_NETWORK:
        return False, {"result": "NETWORK", "report": "领取请求未送达，签到未完成"}
    if ccode in (401, 403):
        return False, {"result": "AUTH", "report": "认证被拒（HTTP %s）" % ccode}

    if _already_checked_in(ccode, cbody):
        _, fresh = post(endpoint + "/v2/billing/meter/checkin-activity-status", headers)
        return True, {"result": "ALREADY",
                      "report": _fmt_already(unwrap(fresh), via="今日已签过（服务端判定已领取）")}

    credit = dig(unwrap(cbody), "credit")
    if credit is not None:
        _, fresh = post(endpoint + "/v2/billing/meter/checkin-activity-status", headers)
        s = unwrap(fresh)
        bonus = "，且为连签奖励日" if dig(s, "is_streak_day") else ""
        streak = dig(s, "streak_days")
        cum = dig(s, "total_credits")
        tail = ""
        if streak is not None:
            tail = "（连续 %s 天%s）" % (streak, "，累计 %s 积分" % cum if cum is not None else "")
        return True, {"result": "CLAIMED", "credit": credit,
                      "report": "成功领取 %s 积分%s%s" % (credit, bonus, tail)}

    if isinstance(cbody, dict) and ("code" in cbody or "msg" in cbody):
        return False, {"result": "ERROR",
                       "report": "领取失败：%s（HTTP %s）" % (cbody.get("msg") or cbody.get("code"), ccode)}
    return False, {"result": "UNKNOWN", "report": "未识别的领取返回"}


def query_checkin(headers, endpoint):
    """Read-only check-in query; it must never claim a reward."""
    code, body = post(endpoint + "/v2/billing/meter/checkin-activity-status", headers)
    log("  [签到-只读状态] HTTP %s %s" % (code, json.dumps(masked(body), ensure_ascii=False)))
    if code == CODE_NO_NETWORK:
        return False, {"result": "NETWORK", "report": "网络不可达，无法查询签到状态"}
    if code in (401, 403):
        return False, {"result": "AUTH", "report": "认证被拒（HTTP %s）" % code}
    if not (200 <= code < 300):
        return False, {"result": "ERROR", "report": "状态接口异常（HTTP %s）" % code}
    status = unwrap(body)
    if dig(status, "active") is False:
        return True, {"result": "INACTIVE", "report": "签到活动未开启"}
    if dig(status, "today_checked_in") in (True, 1):
        return True, {"result": "ALREADY", "report": _fmt_already(status)}
    return True, {"result": "NOT_CHECKED", "report": "今日尚未签到"}


def _already_checked_in(code, body):
    if isinstance(body, dict):
        msg = body.get("msg") or ""
        if body.get("code") == 10001 or "已签" in msg:
            return True
    return False


def _fmt_eta(arrive_at, server_now):
    """把秒级时间戳差格式化成人类可读文案；数据缺失时不编造。"""
    if arrive_at is None or server_now is None:
        return ""
    try:
        left = int(arrive_at) - int(server_now)
    except (TypeError, ValueError):
        return ""
    if left <= 0:
        return "，已到家待领"
    if left < 3600:
        return "，约 %d 分钟后到家" % max(1, left // 60)
    return "，约 %.1f 小时后到家" % (left / 3600)


def _fmt_already(status, via="今日已签过"):
    parts = []
    if dig(status, "today_credit") is not None:
        parts.append("今日 +%s" % dig(status, "today_credit"))
    if dig(status, "streak_days") is not None:
        parts.append("连续 %s 天" % dig(status, "streak_days"))
    if dig(status, "total_credits") is not None:
        parts.append("累计 %s 积分" % dig(status, "total_credits"))
    return "%s（%s）" % (via, "，".join(parts)) if parts else via


# ---------------------------------------------------------------- 猫猫

def run_buddy(headers, endpoint):
    """先领已到家的旅行积分，再判断能否派新一趟。猫猫失败不影响签到结论。"""
    base = endpoint + "/v2/activity/growth"
    notes = []
    try:
        scode, sbody = get(base + "/buddy/travel/status", headers)
        log("  [猫猫-状态] HTTP %s %s" % (scode, json.dumps(masked(sbody), ensure_ascii=False)))

        if scode == CODE_NO_NETWORK:
            return {"result": "NETWORK", "report": "网络不可达，猫猫未处理", "notes": notes}
        if scode in (401, 403):
            return {"result": "AUTH", "report": "猫猫认证被拒（HTTP %s）" % scode, "notes": notes}
        if not (200 <= scode < 300):
            return {"result": "ERROR", "report": "旅行状态接口异常（HTTP %s）" % scode, "notes": notes}

        raw_state = dig(unwrap(sbody), "state")
        travel = raw_state
        daily_limit = bool(dig(unwrap(sbody), "daily_limit_reached"))
        travel_body = unwrap(sbody)

        # 1) 已到家 → 先领积分
        if travel == "arrived":
            ccode, cbody = post(base + "/buddy/travel/claim", headers,
                                {"record_id": dig(travel_body, "record_id")})
            log("  [猫猫-领礼物] HTTP %s %s" % (ccode, json.dumps(masked(cbody), ensure_ascii=False)))
            got = dig(unwrap(cbody), "reward_credit")
            if api_ok(ccode, cbody) and got is not None:
                notes.append("领旅行礼物 +%s 积分" % got)
                travel = "idle"
            else:
                return {"result": "ERROR",
                        "report": "领旅行礼物失败：%s（HTTP %s）" % (dig(cbody, "msg") or "未知", ccode),
                        "notes": notes}
        elif travel == "traveling":
            loc = dig(travel_body, "location", "name") or "?"
            notes.append("旅行中（%s%s）" % (loc, _fmt_eta(dig(travel_body, "arrive_at"),
                                                          dig(travel_body, "server_now"))))

        # 2) 判断能否派新一趟
        if travel == "traveling":
            return {"result": "IN_TRIP", "notes": notes,
                    "report": "；".join(notes) if notes else "猫猫在旅行中，无需派出"}

        if travel == "idle":
            if daily_limit:
                return {"result": "LIMIT_REACHED",
                        "report": "；".join(notes + ["今日旅行名额已用完，不再派出"])}
            kcode, kbody = get(base + "/buddy/travel/config", headers)
            log("  [猫猫-目的地] HTTP %s %s" % (kcode, json.dumps(masked(kbody), ensure_ascii=False)))
            locs = dig(unwrap(kbody), "locations") if 200 <= kcode < 300 else None
            if not locs or not isinstance(locs[0], dict):
                return {"result": "ERROR", "report": "未取到可派目的地", "notes": notes}
            loc = locs[0]
            dcode, dbody = post(base + "/buddy/travel/depart", headers,
                                {"location_id": loc.get("id")})
            log("  [猫猫-派出] HTTP %s %s" % (dcode, json.dumps(masked(dbody), ensure_ascii=False)))
            if 200 <= dcode < 300:
                depart = unwrap(dbody)
                name = dig(depart, "location", "name") or loc.get("name") or "?"
                dur = dig(depart, "duration_hours") or dig(depart, "location", "duration_hours")
                notes.append("已派猫猫去%s%s" % (name, "（约 %s 小时后回）" % dur if dur else ""))
                return {"result": "DEPARTED", "notes": notes, "report": "；".join(notes)}
            msg = dig(unwrap(dbody), "msg") or dig(dbody, "msg") or ""
            # 名额已用完属于正常幂等结果，不算失败
            if "limit" in str(msg).lower() or dcode == 429:
                notes.append("今日旅行名额已用完，不再派出")
                return {"result": "LIMIT_REACHED", "notes": notes, "report": "；".join(notes)}
            return {"result": "ERROR",
                    "report": "派出失败：%s（HTTP %s）" % (msg or "未知", dcode), "notes": notes}

        # 兜底：state 不是已知取值。原样汇报、不做写操作，避免误派或误领。
        return {"result": "UNKNOWN_STATE",
                "report": "；".join(notes) if notes else "未识别的旅行状态：%s" % raw_state,
                "notes": notes}
    except Exception as e:
        return {"result": "ERROR", "report": "猫猫模块异常（%s: %s）" % (type(e).__name__, e), "notes": notes}


def query_buddy(headers, endpoint):
    """Read-only travel query; it never claims or departs."""
    code, body = get(endpoint + "/v2/activity/growth/buddy/travel/status", headers)
    log("  [猫猫-只读状态] HTTP %s %s" % (code, json.dumps(masked(body), ensure_ascii=False)))
    if code == CODE_NO_NETWORK:
        return {"result": "NETWORK", "report": "网络不可达，无法查询猫猫状态"}
    if code in (401, 403):
        return {"result": "AUTH", "report": "猫猫认证被拒（HTTP %s）" % code}
    if not (200 <= code < 300):
        return {"result": "ERROR", "report": "旅行状态接口异常（HTTP %s）" % code}
    data = unwrap(body)
    state = dig(data, "state")
    if state == "traveling":
        location = dig(data, "location", "name") or "未知目的地"
        return {"result": "IN_TRIP", "report": "旅行中（%s%s）" % (
            location, _fmt_eta(dig(data, "arrive_at"), dig(data, "server_now")))}
    if state == "arrived":
        return {"result": "ARRIVED", "report": "已到家，有旅行奖励待领取"}
    if state == "idle":
        suffix = "，今日名额已用完" if dig(data, "daily_limit_reached") else "，可以派出"
        return {"result": "IDLE", "report": "猫猫在家%s" % suffix}
    return {"result": "UNKNOWN_STATE", "report": "未识别的旅行状态：%s" % state}


# ---------------------------------------------------------------- Telegram

def push_telegram(token, chat_id, title, checkin_line, buddy_line, overall_ok):
    """Send a report without allowing notification failure to affect business."""
    text = (
        "🐱 <b>WorkBuddy %s</b>\n\n"
        "<b>签到</b>\n%s\n\n"
        "<b>猫猫旅行</b>\n%s\n\n"
        "<b>系统状态</b>：%s"
    ) % tuple(html.escape(str(value)) for value in (
        title, checkin_line, buddy_line, "运行完成" if overall_ok else "存在失败"))
    try:
        TelegramClient(token).send_message(chat_id, text)
        return True, ""
    except (TelegramError, ValueError) as exc:
        return False, str(exc)


def load_extra_accounts(raw):
    """Parse ``WB_EXTRA_ACCOUNTS_JSON`` without ever logging token values."""
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise ValueError("WB_EXTRA_ACCOUNTS_JSON 不是有效 JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("WB_EXTRA_ACCOUNTS_JSON 必须是账号名到 Token 的对象")
    accounts = {}
    for name, token in data.items():
        clean_name = str(name).strip()
        if not clean_name or not isinstance(token, str) or not token.strip():
            raise ValueError("额外账号名称和 Token 均不能为空")
        accounts[clean_name] = token.strip()
    return accounts


# ---------------------------------------------------------------- 主流程

def main(argv=None, _single=False):
    parser = argparse.ArgumentParser(description="WorkBuddy automation")
    parser.add_argument("--task", choices=("full", "checkin", "status", "travel"),
                        default=os.environ.get("WB_TASK", "full"))
    args = parser.parse_args(argv)

    if not _single:
        try:
            extra_accounts = load_extra_accounts(os.environ.get("WB_EXTRA_ACCOUNTS_JSON"))
        except ValueError as exc:
            log("多账号配置错误：%s" % exc)
            return 2
        primary_token = os.environ.get("WB_ACCESS_TOKEN")
        if extra_accounts:
            accounts = [(os.environ.get("WB_PRIMARY_ACCOUNT_NAME", "我的账号"), primary_token)]
            accounts.extend(extra_accounts.items())
            if not primary_token:
                log("缺少主账号 WB_ACCESS_TOKEN")
                return 2
            log("检测到 %d 个 WorkBuddy 账号，将依次执行" % len(accounts))
            result_file = os.environ.get("WB_RESULT_FILE")
            if result_file:
                try:
                    open(result_file, "w", encoding="utf-8").close()
                except OSError as exc:
                    log("结果文件初始化失败：%s" % exc)
                os.environ["WB_MULTI_APPEND"] = "1"
            original_name = os.environ.get("WB_ACCOUNT_NAME")
            codes = []
            for account_name, account_token in accounts:
                log("\n=== 账号：%s ===" % account_name)
                os.environ["WB_ACCESS_TOKEN"] = account_token
                os.environ["WB_ACCOUNT_NAME"] = account_name
                codes.append(main(argv, _single=True))
            os.environ["WB_ACCESS_TOKEN"] = primary_token
            if original_name is None:
                os.environ.pop("WB_ACCOUNT_NAME", None)
            else:
                os.environ["WB_ACCOUNT_NAME"] = original_name
            return 0 if all(code == 0 for code in codes) else 1

    token = os.environ.get("WB_ACCESS_TOKEN")
    account_name = os.environ.get("WB_ACCOUNT_NAME", os.environ.get("WB_PRIMARY_ACCOUNT_NAME", "我的账号"))
    telegram_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    telegram_chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    endpoint = os.environ.get("WB_ENDPOINT") or DEFAULT_ENDPOINT

    if not token:
        log("缺少环境变量 WB_ACCESS_TOKEN（请在本机运行 refresh_token.py 注入 GitHub Secret）")
        return 2
    if not telegram_token or not telegram_chat_id:
        log("未完整配置 TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID，本次不推送")

    headers = {
        "Accept": "application/json",
        "Authorization": "Bearer %s" % token,
        "Content-Type": "application/json",
        "User-Agent": "WorkBuddy",
    }

    log("=== 签到 ===")
    if args.task == "status":
        checkin_ok, checkin = query_checkin(headers, endpoint)
    elif args.task == "travel":
        checkin_ok, checkin = True, {"result": "SKIPPED", "report": "本任务未查询签到"}
    else:
        checkin_ok, checkin = run_checkin(headers, endpoint)
    log("  结论：%s" % checkin["report"])

    # 猫猫独立 try：任何异常都不影响签到结论
    log("=== 猫猫旅行 ===")
    if args.task == "full":
        buddy = run_buddy(headers, endpoint)
    elif args.task == "travel":
        buddy = query_buddy(headers, endpoint)
    else:
        buddy = {"result": "SKIPPED", "report": "本任务未处理猫猫旅行"}
    log("  结论：%s" % buddy.get("report", ""))

    # 完整任务延续上游约定：猫猫异常不污染签到结论；旅行查询则看旅行本身。
    buddy_ok = buddy.get("result") not in {"NETWORK", "AUTH", "ERROR", "UNKNOWN_STATE"}
    overall_ok = buddy_ok if args.task == "travel" else checkin_ok
    checkin_line = ("✅ " if checkin_ok else "❌ ") + checkin["report"]
    buddy_line = ("🐱 " + buddy.get("report", "")) if buddy.get("report") else "🐱 无结论"

    # 推送状态与业务结论分开呈现：失败原因可诊断，但不污染签到结论
    push_ok, push_reason = None, "未配置 Telegram，本次不推送"
    if telegram_token and telegram_chat_id:
        title = "%s · %s · %s" % (
            account_name, args.task, datetime.datetime.now().astimezone().strftime("%Y-%m-%d"))
        push_ok, push_reason = push_telegram(
            telegram_token, telegram_chat_id, title, checkin_line, buddy_line, overall_ok)

    result = {
        "account": account_name,
        "checkin": {"ok": checkin_ok, **checkin},
        "buddy": {k: v for k, v in buddy.items() if k != "notes"},
        "push": {"ok": push_ok, "reason": push_reason},
        "overall_ok": overall_ok,
    }
    print("RESULT_JSON " + json.dumps(result, ensure_ascii=False))

    # 结果文件只含结论文案，不含 token，供 Actions 写入 step summary
    result_file = os.environ.get("WB_RESULT_FILE")
    if result_file:
        try:
            push_line = ("✅ 已推送到 Telegram" if push_ok
                         else "❌ 推送失败：%s" % push_reason)
            mode = "a" if os.environ.get("WB_MULTI_APPEND") == "1" else "w"
            with open(result_file, mode, encoding="utf-8") as f:
                f.write("\n#### %s\n\n" % account_name)
                f.write("| 项目 | 结论 |\n| --- | --- |\n")
                f.write("| 签到 | %s |\n" % checkin_line)
                f.write("| 猫猫旅行 | %s |\n" % buddy_line)
                f.write("| Telegram 推送 | %s |\n" % push_line)
                f.write("| 整体 | %s |\n" % ("成功" if overall_ok else "失败"))
        except OSError as e:
            log("结果文件写入失败：%s" % e)

    return 0 if overall_ok else 1


if __name__ == "__main__":
    sys.exit(main())
