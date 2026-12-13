# Hive Studio — Lead Bot (@hive_studio_bot)

Telegram-бот приёма заявок для веб-студии Hive Studio. Входная точка с витрины
(CTA «Написати в Telegram»): клиент выбирает язык и услугу, оставляет имя, бизнес,
контакт и срок старта — заявка сохраняется в CSV и уходит в топик sales команды.

## Стек
Только Python stdlib (`urllib` long polling). Без внешних зависимостей.
Токен: env `LEAD_BOT_TOKEN` или `profiles/scripts/.env` (в код/чат/логи не попадает).

## Запуск
```
cd C:\Users\DELL\Documents\Hive
python workspace/projects/hive-studio/bot/leadbot.py
```
Long polling, без публичного IP/порта. Остановка — Ctrl+C.

## Тесты (без сети, mock-транспорт)
```
python workspace/projects/hive-studio/bot/test_flow.py
```
State machine с инъектируемым транспортом (`tg`/`post`) → полный сценарий
прогоняется без сети, CSV во временный файл.

## Поведение
- `/start` — сброс + приветствие + выбор языка.
- Кнопки услуг: сайт-визитка / лендинг / бот записи / бот-магазин.
- Текстом: имя → бизнес → контакт (@ник или телефон, валидация + переспрос) → срок старта.
- `/cancel` — сброс на любом шаге; текст вне flow — подсказка.
- Каждая заявка: строка в `workspace/leads/inbox.csv` + карточка в топик **sales**.
- Сетевые сбои: экспоненциальный backoff, обработка 429 (retry_after) и 409.

## Структура
- `leadbot.py` — бот (state machine + transport + storage + poll loop).
- `test_flow.py` — mock-тесты сценария.
- `structure.md` — полная специка (меню, команды, flows, маршрутизация, MVP).
- `RUN.md` — заметки по запуску.

Секреты только в `.env`. Спека и roadmap — в `structure.md`.