# Лід-бот Hive Studio — запуск

Код: `workspace/projects/hive-studio/bot/leadbot.py` (stdlib, без зависимостей).
Мок-тест (без сети): `python workspace/projects/hive-studio/bot/test_flow.py` → ALL PASS (23 проверки).

## Что нужно для запуска (от Lex)
1. Зарегистрировать бота у @BotFather (имя на выбор, напр. @hive_studio_lead_bot) → получить токен.
2. Положить токен в `C:\Users\DELL\AppData\Local\hermes\profiles\scripts\.env` строкой:
   `LEAD_BOT_TOKEN=<токен>` (или задать переменную окружения). В код/чат/логи токен не попадает.
3. Убедиться, что основной бот-токен в hermes `.env` имеет доступ в группу The Hive (для поста в топик sales через `bin/post_to_topic.py`).

## Запуск
```
cd C:\Users\DELL\Documents\Hive
python workspace/projects/hive-studio/bot/leadbot.py
```
Long polling, работает без публичного IP/порта. Остановка — Ctrl+C. Для 24/7 — держать в терминале/VPS (решение Lex позже).

## Поведение
- `/start` — сброс + приветствие + выбор мови UA/EN.
- Кнопки услуг: сайт-візитка / лендинг / бот запису / бот-магазин.
- Далі текстом: ім'я → бізнес → контакт (@нік або телефон, валідація + переспрос) → коли стартувати.
- `/cancel` — скидання на будь-якому кроці; текст поза flow → підказка.
- Кожна заявка: рядок у `workspace/leads/inbox.csv` (date,language,service,name,business,contact,deadline,status=new) + картка в топик **sales**.
- Мережеві збої: ретраї з експоненційним backoff, обробка 429 (retry_after) і 409; запис заявки не втрачається через помилку доставки — логи в stdout.
