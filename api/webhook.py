import json
import os
from http.server import BaseHTTPRequestHandler
import urllib.error
import urllib.request

BOT_TOKEN = os.environ["BOT_TOKEN"]
STORAGE_CHANNEL_ID = int(os.environ["STORAGE_CHANNEL_ID"])
FILM_MESSAGE_ID = int(os.environ["FILM_MESSAGE_ID"])
API_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"

TARGETS = [
    ("1. @vira.studio.ai", "https://www.tiktok.com/@vira.studio.ai"),
    ("2. @f_scenes", "https://www.tiktok.com/@f_scenes"),
    ("3. @veshi_govoryat", "https://www.tiktok.com/@veshi_govoryat"),
]


def tg_call(method: str, payload: dict) -> dict:
    req = urllib.request.Request(
        f"{API_URL}/{method}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print(f"Telegram API error [{method}]: {e.code} {body}")
        return {"ok": False, "error_code": e.code, "description": body}
    except Exception as e:
        print(f"Request error [{method}]: {e}")
        return {"ok": False, "description": str(e)}


def main_keyboard(clicked: set[int]) -> dict:
    rows = []
    for idx, (label, url) in enumerate(TARGETS):
        mark = "✅ " if idx in clicked else "⬜ "
        rows.append([{"text": f"{mark}{label}", "url": url}])
        rows.append([
            {"text": f"Подтвердить шаг {idx + 1}", "callback_data": f"step:{idx}"}
        ])
    rows.append([
        {"text": "Проверить и получить фильм", "callback_data": "verify"}
    ])
    # Служебная строка хранит прогресс без внешней БД
    rows.append([
        {"text": "—", "callback_data": f"state:{','.join(map(str, sorted(clicked)))}"}
    ])
    return {"inline_keyboard": rows}


def extract_state(reply_markup: dict) -> set[int]:
    for row in reply_markup.get("inline_keyboard", []):
        for btn in row:
            cb = btn.get("callback_data", "")
            if cb.startswith("state:"):
                raw = cb.split(":", 1)[1].strip()
                if not raw:
                    return set()
                return {int(x) for x in raw.split(",") if x.isdigit()}
    return set()


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot webhook is running")

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            update = json.loads(self.rfile.read(length).decode("utf-8"))

            if "message" in update:
                msg = update["message"]
                chat_id = msg["chat"]["id"]
                text = msg.get("text", "")
                if text.startswith("/start"):
                    tg_call("sendMessage", {
                        "chat_id": chat_id,
                        "text": (
                            "Чтобы получить фильм, перейдите по всем 3 ссылкам, "
                            "нажмите «Подтвердить шаг» под каждой и затем "
                            "«Проверить и получить фильм»."
                        ),
                        "reply_markup": main_keyboard(set()),
                    })

            elif "callback_query" in update:
                cq = update["callback_query"]
                cq_id = cq["id"]
                msg = cq["message"]
                chat_id = msg["chat"]["id"]
                message_id = msg["message_id"]
                data = cq.get("data", "")

                current = extract_state(msg.get("reply_markup", {}))

                if data.startswith("step:"):
                    idx = int(data.split(":", 1)[1])
                    current.add(idx)
                    tg_call("editMessageReplyMarkup", {
                        "chat_id": chat_id,
                        "message_id": message_id,
                        "reply_markup": main_keyboard(current),
                    })
                    tg_call("answerCallbackQuery", {
                        "callback_query_id": cq_id,
                        "text": f"Шаг {idx + 1} подтверждён",
                    })

                elif data == "verify":
                    if current == {0, 1, 2}:
                        tg_call("answerCallbackQuery", {
                            "callback_query_id": cq_id,
                            "text": "Доступ открыт, отправляю фильм…",
                        })
                        res = tg_call("copyMessage", {
                            "chat_id": chat_id,
                            "from_chat_id": STORAGE_CHANNEL_ID,
                            "message_id": FILM_MESSAGE_ID,
                            "protect_content": True,
                        })
                        if not res.get("ok"):
                            tg_call("sendMessage", {
                                "chat_id": chat_id,
                                "text": "Не удалось выдать файл. Попробуйте позже.",
                            })
                    else:
                        missing = 3 - len(current)
                        tg_call("answerCallbackQuery", {
                            "callback_query_id": cq_id,
                            "text": f"Отказ: подтвердите все 3 кнопки (осталось {missing})",
                            "show_alert": True,
                        })
                else:
                    tg_call("answerCallbackQuery", {"callback_query_id": cq_id})

        except Exception as e:
            print(f"Webhook error: {e}")

        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")
      
