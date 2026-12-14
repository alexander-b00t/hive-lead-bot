#!/usr/bin/env python3
"""Hive Studio — TG-бот приёма заявок (lead capture).

Стек: только Python stdlib (urllib long polling). Без зависимостей.
Токен: env LEAD_BOT_TOKEN или profiles/scripts/.env (не печатается).
Запуск: python workspace/projects/hive-studio/bot/leadbot.py  (из корня Hive)

Сценарий: /start -> язык UA/EN -> услуга (4 кнопки) -> имя -> бизнес ->
контакт (валидация TG/телефон) -> срок старта -> "передали команде".
Каждая заявка: строка в workspace/leads/inbox.csv + пост в топик sales
через bin/post_to_topic.py.
"""
import os
import re
import csv
import sys
import json
import time
import subprocess
import urllib.request
import urllib.error
import urllib.parse

HIVE_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
LEADS_CSV = os.path.join(HIVE_ROOT, "workspace", "leads", "inbox.csv")
POST_SCRIPT = os.path.join(HIVE_ROOT, "bin", "post_to_topic.py")
PROFILE_ENV = os.path.join(os.environ.get("LOCALAPPDATA", ""), "hermes", "profiles", "scripts", ".env")
PYTHON = sys.executable or "python"

CSV_HEADER = ["date", "language", "service", "name", "business", "contact", "deadline", "status"]

RE_NAME = re.compile(r"^[\w\- '.\u0400-\u04FF][\w\- '.\u0400-\u04FF ]{1,58}$", re.UNICODE)
RE_TG = re.compile(r"^@?[A-Za-z0-9_]{5,32}$")
RE_PHONE = re.compile(r"^\+?[0-9 ()-]{7,20}$")

T = {  # тексты UA/EN
 "uk": {
  "greet": "Привіт! Я бот Hive Studio — робимо сайти та Telegram-боти для малого бізнесу. Обери мову / Choose your language:",
  "lang_q": "Мова:",
  "need": "Що вам потрібно?",
  "svc_names": {"vizitka": "Сайт-візитка", "landing": "Лендинг", "booking": "Бот запису", "shop": "Бот-магазин"},
  "ask_name": "Як вас звати?",
  "ask_business": "Розкажіть коротко про бізнес: чим займаєтесь?",
  "ask_contact": "Куди відповісти? Telegram @нік або телефон.",
  "bad_contact": "Не схоже на @нік або телефон. Спробуйте ще раз (напр. @john_doe або +380 67 123 45 67).",
  "ask_deadline": "Коли зручно стартувати? (напр. «якомога швидше», «через 2 тижні»)",
  "done": "Дякуємо! ⭐ Заявку передано команді — відповімо протягом дня.",
  "bad_name": "Ім'я виглядає дивно. Напишіть, будь ласка, ще раз (2-60 символів).",
  "too_long": "Задовго — напишіть, будь ласка, коротше (до 500 символів).",
  "idle": "Напишіть /start, щоб залишити заявку.",
  "reset": "Скинули. Почнемо спочатку:",
  "post_hdr": "📝 НОВА ЗАЯВКА (лід-бот)\n",
 },
 "en": {
  "greet": "Hi! I'm the Hive Studio bot — we build websites and Telegram bots for small businesses. Обери мову / Choose your language:",
  "lang_q": "Language:",
  "need": "What do you need?",
  "svc_names": {"vizitka": "Business site", "landing": "Landing page", "booking": "Booking bot", "shop": "Shop bot"},
  "ask_name": "What's your name?",
  "ask_business": "Tell us briefly about your business: what do you do?",
  "ask_contact": "Where should we reply? Telegram @nickname or phone.",
  "bad_contact": "That doesn't look like an @nickname or phone. Try again (e.g. @john_doe or +380 67 123 45 67).",
  "ask_deadline": "When would you like to start? (e.g. \"ASAP\", \"in 2 weeks\")",
  "done": "Thank you! ⭐ Your request has been passed to the team — we'll reply within a day.",
  "bad_name": "That name looks odd. Please try again (2-60 characters).",
  "too_long": "Too long — please keep it under 500 characters.",
  "idle": "Send /start to submit a request.",
  "reset": "Reset. Let's start over:",
  "post_hdr": "📝 NEW LEAD (lead-bot)\n",
 },
 "ru": {
  "greet": "Привет! Я бот Hive Studio — делаем сайты и Telegram-боты для малого бизнеса. Выбери язык / Choose your language:",
  "lang_q": "Язык:",
  "need": "Что вам нужно?",
  "svc_names": {"vizitka": "Сайт-визитка", "landing": "Лендинг", "booking": "Бот записи", "shop": "Бот-магазин"},
  "ask_name": "Как вас зовут?",
  "ask_business": "Расскажите кратко о бизнесе: чем занимаетесь?",
  "ask_contact": "Куда ответить? Telegram @ник или телефон.",
  "bad_contact": "Не похоже на @ник или телефон. Попробуйте ещё раз (напр. @john_doe или +380 67 123 45 67).",
  "ask_deadline": "Когда удобно стартовать? (напр. «как можно скорее», «через 2 недели»)",
  "done": "Спасибо! ⭐ Заявка передана команде — ответим в течение дня.",
  "bad_name": "Имя выглядит странно. Напишите, пожалуйста, ещё раз (2-60 символов).",
  "too_long": "Слишком длинно — напишите, пожалуйста, короче (до 500 символов).",
  "idle": "Напишите /start, чтобы оставить заявку.",
  "reset": "Сбросили. Начнём сначала:",
  "post_hdr": "📝 НОВАЯ ЗАЯВКА (лид-бот)\n",
 },
}
GREET = ("Привіт! Hi! Привет! Hive Studio — сайти та боти для малого бізнесу / "
         "websites & bots for small business / сайты и боты для малого бизнеса.\n"
         "Обери мову / Choose your language / Выбери язык:")
LANG_BTN = [("🇺🇦 Українська", "lang:uk"), ("🇬🇧 English", "lang:en"), ("🇷🇺 Русский", "lang:ru")]
SVC_KEYS = ["vizitka", "landing", "booking", "shop"]
HELP = {
 "uk": "Hive Studio — заявки на сайти та Telegram-боти.\n/start — почати заявку\n/menu — меню послуг\n/cancel — скинути\nАбо просто напишіть повідомлення — передамо команді.",
 "en": "Hive Studio — requests for websites & Telegram bots.\n/start — start a request\n/menu — services menu\n/cancel — reset\nOr just send a message — we'll pass it to the team.",
 "ru": "Hive Studio — заявки на сайты и Telegram-боты.\n/start — начать заявку\n/menu — меню услуг\n/cancel — сброс\nИли просто напишите сообщение — передадим команде.",
}
FREE_ACK = ("Дякуємо! Передали команді — відповімо протягом дня.\n"
            "Thanks! Passed to the team — we'll reply within a day.\n"
            "Спасибо! Передали команде — ответим в течение дня.")


def load_token():
    tok = os.environ.get("LEAD_BOT_TOKEN", "").strip()
    if tok:
        return tok
    try:
        with open(PROFILE_ENV, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("LEAD_BOT_TOKEN="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return None


def api_call(token, method, params, timeout=35):
    """One Telegram Bot API call. Raises RuntimeError on API error, URLError on network."""
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}", data=data)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        res = json.loads(r.read().decode())
    if not res.get("ok"):
        raise RuntimeError(f"{method} failed: {res.get('description')}")
    return res["result"]


def kb(rows):
    return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in rows]}


class LeadBot:
    """State machine. Transport (tg/post) injectable -> mock test без сети."""

    STEPS = ("lang", "service", "name", "business", "contact", "deadline")

    def __init__(self, token=None, tg=None, post=None, leads_csv=LEADS_CSV, log=print):
        self.token = token
        self._tg = tg  # fn(method, params) -> result, None = real API
        self._post = post  # fn(text) -> None, None = post_to_topic.py sales
        self.leads_csv = leads_csv
        self.log = log
        self.sessions = {}  # user_id -> {step, lang, service, name, business, contact, deadline}

    # ---- transport -------------------------------------------------
    def tg(self, method, params):
        if self._tg:
            return self._tg(method, params)
        return api_call(self.token, method, params)

    def send(self, chat_id, text, keyboard=None, thread=None):
        p = {"chat_id": chat_id, "text": text, "disable_web_page_preview": "true"}
        if keyboard:
            p["reply_markup"] = json.dumps(keyboard, ensure_ascii=False)
        if thread:
            p["message_thread_id"] = str(thread)
        try:
            self.tg("sendMessage", p)
        except Exception as e:  # не роняем бота из-за одной доставки
            self.log(f"[warn] send failed: {type(e).__name__}")

    def post_to_sales(self, text):
        if self._post:
            return self._post(text)
        try:
            subprocess.run([PYTHON, POST_SCRIPT, "sales", text],
                           capture_output=True, text=True, timeout=60, check=False)
        except Exception as e:
            self.log(f"[warn] sales post failed: {type(e).__name__}: {e}")

    # ---- storage ---------------------------------------------------
    def append_lead(self, lead):
        new = not os.path.exists(self.leads_csv)
        os.makedirs(os.path.dirname(self.leads_csv), exist_ok=True)
        with open(self.leads_csv, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(CSV_HEADER)
            w.writerow([lead["date"], lead["lang"], lead["service"], lead["name"],
                        lead["business"], lead["contact"], lead["deadline"], "new"])

    # ---- flow ------------------------------------------------------
    def start_flow(self, chat_id, user_id, pending_service=None):
        self.sessions[user_id] = {"step": "lang"}
        if pending_service:
            self.sessions[user_id]["pending_service"] = pending_service
        self.send(chat_id, GREET, kb([[LANG_BTN[0]], [LANG_BTN[1]], [LANG_BTN[2]]]))

    def send_service_menu(self, chat_id, lang):
        t = T[lang]
        rows = [[(t["svc_names"][k], "svc:" + k) for k in SVC_KEYS[:2]],
                [(t["svc_names"][k], "svc:" + k) for k in SVC_KEYS[2:]]]
        self.send(chat_id, t["need"], kb(rows))

    def post_free_message(self, chat_id, user_id, msg, text):
        frm = msg.get("from", {})
        who = frm.get("username") or frm.get("first_name") or str(user_id)
        body = f"💬 СООБЩЕНИЕ (лид-бот)\nfrom: {who}\nchat_id: {chat_id}\n{text}"
        try:
            self.post_to_sales(body)
        except Exception:
            pass

    def handle_update(self, upd):
        if "callback_query" in upd:
            self.handle_callback(upd["callback_query"])
        elif "message" in upd:
            self.handle_message(upd["message"])

    def handle_callback(self, cq):
        user_id = cq["from"]["id"]
        chat_id = cq["message"]["chat"]["id"]
        data = cq.get("data", "")
        s = self.sessions.get(user_id, {})
        try:
            self.tg("answerCallbackQuery", {"callback_query_id": cq["id"]})
        except Exception:
            pass
        if data.startswith("lang:"):
            pending = self.sessions.get(user_id, {}).get("pending_service")
            s = {"step": "service", "lang": data[5:]}
            if pending:
                s["service"] = pending
                s["step"] = "name"
            self.sessions[user_id] = s
            t = T[s["lang"]]
            if pending:
                self.send(chat_id, t["ask_name"])
            else:
                rows = [[(t["svc_names"][k], "svc:" + k) for k in SVC_KEYS[:2]],
                        [(t["svc_names"][k], "svc:" + k) for k in SVC_KEYS[2:]]]
                self.send(chat_id, t["need"], kb(rows))
        elif data.startswith("svc:") and s.get("lang"):
            s["service"] = data[4:]
            s["step"] = "name"
            self.send(chat_id, T[s["lang"]]["ask_name"])
        else:
            self.send(chat_id, T[s.get("lang", "uk")]["idle"])

    def handle_message(self, msg):
        user_id = msg["from"]["id"]
        chat_id = msg["chat"]["id"]
        text = (msg.get("text") or "").strip()
        if text.lower().startswith("/start"):
            parts = text.split(maxsplit=1)
            payload = parts[1].strip().lower() if len(parts) > 1 else ""
            pending = payload if payload in SVC_KEYS else None
            self.start_flow(chat_id, user_id, pending_service=pending)
            return
        if text.lower().startswith("/cancel"):
            self.sessions.pop(user_id, None)
            self.send(chat_id, T["uk"]["reset"])
            return
        if text.lower().startswith("/help"):
            lang = self.sessions.get(user_id, {}).get("lang", "uk")
            self.send(chat_id, HELP[lang])
            return
        if text.lower().startswith("/menu"):
            s = self.sessions.get(user_id)
            if s and s.get("lang"):
                s["step"] = "service"
                s.pop("pending_service", None)
                self.send_service_menu(chat_id, s["lang"])
            else:
                self.start_flow(chat_id, user_id)
            return
        s = self.sessions.get(user_id)
        if not s or "lang" not in s:
            if text:
                self.post_free_message(chat_id, user_id, msg, text)
                self.send(chat_id, FREE_ACK)
            else:
                self.send(chat_id, T["uk"]["idle"], kb([[LANG_BTN[0]], [LANG_BTN[1]], [LANG_BTN[2]]]))
            return
        t = T[s["lang"]]
        if not text:
            return
        if len(text) > 500:
            self.send(chat_id, t["too_long"])
            return
        step = s["step"]
        if step == "name":
            if not RE_NAME.match(text):
                self.send(chat_id, t["bad_name"])
                return
            s["name"] = text
            s["step"] = "business"
            self.send(chat_id, t["ask_business"])
        elif step == "business":
            s["business"] = text
            s["step"] = "contact"
            self.send(chat_id, t["ask_contact"])
        elif step == "contact":
            if not (RE_TG.match(text) or (RE_PHONE.match(text) and sum(c.isdigit() for c in text) >= 7)):
                self.send(chat_id, t["bad_contact"])
                return
            s["contact"] = text if text.startswith("@") or not RE_TG.match(text) else "@" + text
            s["step"] = "deadline"
            self.send(chat_id, t["ask_deadline"])
        elif step == "deadline":
            s["deadline"] = text
            self.finish(chat_id, user_id, s)
        else:  # lang/service ожидает кнопкy, а не текст
            self.send(chat_id, t["idle"])

    def finish(self, chat_id, user_id, s):
        lang = s["lang"]
        t = T[lang]
        svc = t["svc_names"][s["service"]]
        date = time.strftime("%Y-%m-%d %H:%M", time.localtime())
        lead = {"date": date, "lang": lang, "service": svc, "name": s["name"],
                "business": s["business"], "contact": s["contact"], "deadline": s["deadline"]}
        try:
            self.append_lead(lead)
        except OSError as e:
            self.log(f"[error] lead write failed: {e}")
            self.send(chat_id, "⚠ Could not save the request. Please try /start again.")
            self.sessions.pop(user_id, None)
            return
        card = (t["post_hdr"] +
                f"🗓 {date} | 🌍 {lang}\n🛠 {svc}\n👤 {s['name']}\n🏢 {s['business']}\n"
                f"📞 {s['contact']}\n⏱ {s['deadline']}\n🆔 tg:{user_id}")
        self.post_to_sales(card)
        self.sessions.pop(user_id, None)
        self.send(chat_id, t["done"])

    # ---- loop ------------------------------------------------------
    def poll_loop(self):
        offset = 0
        backoff = 1
        self.log("[info] leadbot polling started")
        while True:
            try:
                res = self.tg("getUpdates", {"timeout": 25, "offset": offset, "allowed_updates": json.dumps(["message", "callback_query"])})
                backoff = 1
                for upd in res:
                    offset = max(offset, upd["update_id"] + 1)
                    try:
                        self.handle_update(upd)
                    except Exception as e:
                        self.log(f"[error] update {upd.get('update_id')}: {type(e).__name__}: {e}")
            except urllib.error.HTTPError as e:
                if e.code == 409:  # другой инстанс — сбрасываем очередь конфликтов не our business
                    self.log("[warn] 409 conflict (another poller running?), retry in 30s")
                    time.sleep(30)
                elif e.code == 429:
                    ra = 5
                    try:
                        ra = json.loads(e.read()).get("parameters", {}).get("retry_after", 5)
                    except Exception:
                        pass
                    self.log(f"[warn] rate limited, sleep {ra}s")
                    time.sleep(ra + 1)
                else:
                    self.log(f"[warn] http {e.code}, retry in {backoff}s")
                    time.sleep(backoff)
                    backoff = min(backoff * 2, 60)
            except Exception as e:  # таймауты сети, DNS и т.п.
                self.log(f"[warn] poll error: {type(e).__name__}, retry in {backoff}s")
                time.sleep(backoff)
                backoff = min(backoff * 2, 60)


def main():
    token = load_token()
    if not token:
        sys.exit("LEAD_BOT_TOKEN not set (env or profiles/scripts/.env). "
                 "Get the token from @BotFather and add: LEAD_BOT_TOKEN=<token>")
    LeadBot(token=token).poll_loop()


if __name__ == "__main__":
    main()
