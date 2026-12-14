#!/usr/bin/env python3
"""Мок-тест сценария лід-бота — БЕЗ сети. Transport подменён (tg/post), CSV во временный файл.
Запуск: python workspace/projects/hive-studio/bot/test_flow.py"""
import os
import sys
import csv
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from leadbot import LeadBot, CSV_HEADER  # noqa: E402

sent = []   # (chat_id, text, keyboard_json)
posts = []  # тексты в sales


def fake_tg(method, params):
    if method == "sendMessage":
        sent.append((params["chat_id"], params["text"], params.get("reply_markup")))
        return {"message_id": len(sent)}
    if method == "answerCallbackQuery":
        return True
    raise AssertionError("unexpected API method: " + method)


def fake_post(text):
    posts.append(text)


def msg(uid, text, chat=-100):
    return {"message": {"message_id": uid, "from": {"id": uid}, "chat": {"id": chat}, "text": text}}


def cb(uid, data, chat=-100):
    return {"callback_query": {"id": str(data) + str(uid), "from": {"id": uid},
                               "message": {"message_id": 1, "chat": {"id": chat}}, "data": data}}


def last_text():
    return sent[-1][1]


def run():
    tmp_csv = os.path.join(tempfile.gettempdir(), "hive_leadbot_test_inbox.csv")
    if os.path.exists(tmp_csv):
        os.remove(tmp_csv)
    bot = LeadBot(token=None, tg=fake_tg, post=fake_post, leads_csv=tmp_csv, log=lambda *_: None)
    fails = []

    def check(name, cond):
        print(("PASS " if cond else "FAIL ") + name)
        if not cond:
            fails.append(name)

    # --- EN happy path ---------------------------------------------
    bot.handle_update(msg(1, "/start"))
    check("greet + lang buttons", "Choose your language" in last_text() and "lang:en" in sent[-1][2])
    bot.handle_update(cb(1, "lang:en"))
    check("EN services menu", "What do you need" in last_text() and "svc:booking" in sent[-1][2])
    bot.handle_update(cb(1, "svc:landing"))
    check("ask name", last_text() == "What's your name?")
    bot.handle_update(msg(1, "Olena Kovalenko"))
    check("ask business", "about your business" in last_text())
    bot.handle_update(msg(1, "Coffee shop in Lviv, roasts beans"))
    check("ask contact", "Telegram @nickname or phone" in last_text())
    bot.handle_update(msg(1, "not a contact!!"))
    check("bad contact re-ask", "doesn't look like" in last_text())
    bot.handle_update(msg(1, "olena_k"))
    # (olena_k валиден как TG-ник -> нормализация @ + следующий шаг deadline)
    check("ask deadline", "When would you like to start" in last_text())
    bot.handle_update(msg(1, "as soon as possible"))
    check("done msg", "passed to the team" in last_text())
    check("session cleaned", 1 not in bot.sessions)

    # --- CSV --------------------------------------------------------
    with open(tmp_csv, encoding="utf-8") as f:
        rows = list(csv.reader(f))
    check("csv header", rows[0] == CSV_HEADER)
    check("csv row values", rows[1][1:6] == ["en", "Landing page", "Olena Kovalenko",
                                             "Coffee shop in Lviv, roasts beans", "@olena_k"])
    check("csv deadline+status", rows[1][6] == "as soon as possible" and rows[1][7] == "new")

    # --- sales post -------------------------------------------------
    check("sales post content", posts and "NEW LEAD" in posts[0] and "@olena_k" in posts[0]
          and "tg:1" in posts[0])

    # --- UA path + телефон ------------------------------------------
    bot.handle_update(msg(2, "/start"))
    bot.handle_update(cb(2, "lang:uk"))
    bot.handle_update(cb(2, "svc:vizitka"))
    check("UA ask name", last_text() == "Як вас звати?")
    bot.handle_update(msg(2, "Ігор Петренко"))
    bot.handle_update(msg(2, "СТО послуг"))
    bot.handle_update(msg(2, "+380 67 123 45 67"))
    check("UA ask deadline", "Коли зручно стартувати" in last_text())
    bot.handle_update(msg(2, "через 2 тижні"))
    check("UA done", "передано команді" in last_text())

    # /cancel посередине
    bot.handle_update(msg(3, "/start"))
    bot.handle_update(cb(3, "lang:uk"))
    bot.handle_update(cb(3, "svc:shop"))
    bot.handle_update(msg(3, "/cancel"))
    check("cancel clears session", 3 not in bot.sessions)
    bot.handle_update(msg(3, "щось не в flow"))
    check("free text ack (outside flow)", "протягом дня" in last_text() or "within a day" in last_text())

    # /start сброс уже идущего flow
    bot.handle_update(msg(4, "/start"))
    bot.handle_update(cb(4, "lang:en"))
    bot.handle_update(cb(4, "svc:booking"))
    bot.handle_update(msg(4, "/start"))
    check("restart resets", "Choose your language" in last_text())
    n_rows_pre = sum(1 for _ in open(tmp_csv, encoding="utf-8")) - 1
    bot.handle_update(msg(4, "random text"))
    n_rows_post = sum(1 for _ in open(tmp_csv, encoding="utf-8")) - 1
    check("no stray lead", n_rows_post == n_rows_pre)

    # валидация имени
    bot.handle_update(msg(5, "/start"))
    bot.handle_update(cb(5, "lang:en"))
    bot.handle_update(cb(5, "svc:shop"))
    bot.handle_update(msg(5, "!!!"))
    check("bad name rejected", "name looks odd" in last_text())
    bot.handle_update(msg(5, "Max Power"))
    bot.handle_update(msg(5, "x" * 600))
    check("long text rejected", "Too long" in last_text())

    n_rows = sum(1 for _ in open(tmp_csv, encoding="utf-8")) - 1
    check("exactly 2 leads saved", n_rows == 2)

    # --- RU path (issue #1) -----------------------------------------
    bot.handle_update(msg(6, "/start"))
    check("RU lang button offered", "lang:ru" in sent[-1][2])
    bot.handle_update(cb(6, "lang:ru"))
    check("RU services menu", "Что вам нужно" in last_text() and "svc:booking" in sent[-1][2])
    bot.handle_update(cb(6, "svc:landing"))
    check("RU ask name", last_text() == "Как вас зовут?")
    bot.handle_update(msg(6, "Анна Смирнова"))
    bot.handle_update(msg(6, "Салон красоты в Киеве"))
    bot.handle_update(msg(6, "@anna_sm"))
    check("RU ask deadline", "Когда удобно стартовать" in last_text())
    bot.handle_update(msg(6, "как можно скорее"))
    check("RU done", "передана команде" in last_text())
    with open(tmp_csv, encoding="utf-8") as f:
        rows_ru = list(csv.reader(f))
    check("RU lead lang+service", rows_ru[-1][1] == "ru" and rows_ru[-1][2] == "Лендинг")
    check("RU sales header", "НОВАЯ ЗАЯВКА" in posts[-1])
    n_rows = sum(1 for _ in open(tmp_csv, encoding="utf-8")) - 1
    check("RU lead saved (3 total)", n_rows == 3)

    # --- deep-link /start payload (issue #2) ------------------------
    bot.handle_update(msg(7, "/start landing"))
    check("deeplink greet", "Choose your language" in last_text())
    bot.handle_update(cb(7, "lang:en"))
    check("deeplink skips service menu -> ask name", last_text() == "What's your name?")
    bot.handle_update(msg(7, "Deep Link"))
    bot.handle_update(msg(7, "Test business"))
    bot.handle_update(msg(7, "@deep_link"))
    bot.handle_update(msg(7, "ASAP"))
    check("deeplink done", "passed to the team" in last_text())
    with open(tmp_csv, encoding="utf-8") as f:
        rows_dl = list(csv.reader(f))
    check("deeplink service preselected", rows_dl[-1][2] == "Landing page")
    bot.handle_update(msg(8, "/start bogus"))
    bot.handle_update(cb(8, "lang:en"))
    check("deeplink invalid payload -> service menu", "What do you need" in last_text())
    n_rows = sum(1 for _ in open(tmp_csv, encoding="utf-8")) - 1
    check("deeplink lead saved (4 total)", n_rows == 4)

    # --- /help + /menu (issue #3) -----------------------------------
    bot.handle_update(msg(9, "/help"))
    check("help lists commands", "/start" in last_text() and "/cancel" in last_text())
    bot.handle_update(msg(10, "/start"))
    bot.handle_update(cb(10, "lang:en"))
    bot.handle_update(cb(10, "svc:booking"))
    bot.handle_update(msg(10, "/menu"))
    check("menu returns to service menu", "What do you need" in last_text() and "svc:landing" in sent[-1][2])
    bot.handle_update(msg(11, "/menu"))
    check("menu without lang -> lang picker", "Choose your language" in last_text())
    n_rows = sum(1 for _ in open(tmp_csv, encoding="utf-8")) - 1
    check("commands create no leads (still 4)", n_rows == 4)

    # --- free-text routing to sales (issue #4) ----------------------
    posts_before = len(posts)
    bot.handle_update(msg(12, "Здравствуйте, сколько стоит лендинг?"))
    check("free text routed to sales", len(posts) == posts_before + 1 and "лендинг" in posts[-1])
    check("free text auto-reply", "в течение дня" in last_text())
    n_rows = sum(1 for _ in open(tmp_csv, encoding="utf-8")) - 1
    check("free text is not a lead (still 4)", n_rows == 4)

    print(f"\nsent={len(sent)} posts={len(posts)} rows={n_rows}")
    print("RESULT: " + ("ALL PASS" if not fails else "FAILURES: " + "; ".join(fails)))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(run())
