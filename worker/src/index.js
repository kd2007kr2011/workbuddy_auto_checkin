const HELP = `🐱 <b>WorkBuddy 自动化</b>

/run - 执行签到和猫猫旅行
/checkin - 仅执行签到
/status - 查询今日签到状态（只读）
/travel - 查询猫猫旅行状态（只读）
/help - 查看帮助`;

const TASKS = { "/run": "full", "/checkin": "checkin", "/status": "status", "/travel": "travel" };

async function telegram(env, chatId, text) {
  return fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/sendMessage`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ chat_id: chatId, text, parse_mode: "HTML" }),
  });
}

function allowed(env, message) {
  const ids = new Set((env.ALLOWED_USER_IDS || "").split(",").map(x => x.trim()).filter(Boolean));
  return ids.has(String(message?.from?.id)) || ids.has(String(message?.chat?.id));
}

async function dispatch(env, task, updateId) {
  const url = `https://api.github.com/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}/actions/workflows/manual.yml/dispatches`;
  return fetch(url, {
    method: "POST",
    headers: {
      authorization: `Bearer ${env.GITHUB_TOKEN}`,
      accept: "application/vnd.github+json",
      "content-type": "application/json",
      "user-agent": "workbuddy-telegram-worker",
      "x-github-api-version": "2022-11-28",
    },
    body: JSON.stringify({ ref: env.GITHUB_REF || "main", inputs: { task, request_id: String(updateId) } }),
  });
}

export default {
  async fetch(request, env) {
    if (request.method !== "POST") return new Response("Not found", { status: 404 });
    if (request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.TELEGRAM_WEBHOOK_SECRET) {
      return new Response("Forbidden", { status: 403 });
    }
    const update = await request.json();
    const message = update.message;
    if (!message?.text) return new Response("OK");
    if (!allowed(env, message)) {
      await telegram(env, message.chat.id, "⛔ 未授权，无法执行此命令。");
      return new Response("OK");
    }
    const command = message.text.trim().split(/\s+/, 1)[0].toLowerCase().split("@", 1)[0];
    if (command === "/start" || command === "/help") {
      await telegram(env, message.chat.id, HELP);
      return new Response("OK");
    }
    const task = TASKS[command];
    if (!task) {
      await telegram(env, message.chat.id, "未知命令，请发送 /help 查看帮助。");
      return new Response("OK");
    }

    // Telegram retries the same update; KV makes dispatch idempotent and adds a short task cooldown.
    const updateKey = `update:${update.update_id}`;
    if (await env.DEDUPE.get(updateKey)) return new Response("OK");
    const lockKey = `lock:${task}`;
    if (await env.DEDUPE.get(lockKey)) {
      await telegram(env, message.chat.id, "⏳ 同类任务正在执行或刚刚提交，请稍后再试。");
      return new Response("OK");
    }
    await env.DEDUPE.put(updateKey, "1", { expirationTtl: 86400 });
    await env.DEDUPE.put(lockKey, "1", { expirationTtl: 60 });
    const response = await dispatch(env, task, update.update_id);
    if (response.status === 204) {
      await telegram(env, message.chat.id, `✅ ${command} 已提交，执行完成后会主动推送结果。`);
    } else {
      await env.DEDUPE.delete(lockKey);
      await telegram(env, message.chat.id, `❌ 提交失败（GitHub HTTP ${response.status}），请检查 Worker 配置。`);
    }
    return new Response("OK");
  },
};
