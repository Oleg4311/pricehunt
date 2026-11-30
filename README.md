# PriceHunt: поиск цен в открытых источниках

Проект хакатона **Tender Hack, Санкт-Петербург, 2026** (по истории коммитов: 22–24 мая 2026).
По запросу, категории и региону сервис собирает предложения из Wildberries, Ozon, Яндекс Маркета и
интернет-магазинов Рунета, приводит их к одному формату, ранжирует и показывает по источникам.

[![CI](https://github.com/Oleg4311/tenderhack_spb_2026/actions/workflows/ci.yml/badge.svg)](https://github.com/Oleg4311/tenderhack_spb_2026/actions/workflows/ci.yml)

![Демо-режим: результаты поиска на вымышленных данных](docs/screenshots/results-tires.png)

> На скриншотах демо-режим: все товары, цены, продавцы и отзывы вымышлены.

## Задача

Поиск цен на товары в открытых источниках без внешних поисковых API. Категории: одежда (`clothes`),
шины (`tires`), офисная техника и товары (`office`). В подвале интерфейса команды указаны
«Портал Поставщиков» и «ДИТ Москвы». Текста постановки задачи в репозитории нет.

## Быстрый старт: демо

Демо не обращается ни к одной площадке. Нужен Docker:

```bash
DEMO_MODE=1 docker compose up --build        # PowerShell: $env:DEMO_MODE=1; docker compose up --build
```

Интерфейс: http://localhost:3000, Swagger: http://localhost:8000/docs.

Только интерфейс, без backend и Docker (Node.js 22):

```bash
cd frontend
npm ci
npm run demo            # статичное демо; `npm run build:demo` собирает его в dist/
```

В демо отвечают четыре запроса: «шины 205/55 R16», «ноутбук», «лазерный принтер», «куртка зимняя мужская».
Статичное демо читает снимок ответов backend (`frontend/src/demo/responses.json`), который создаётся
командой `python -m scripts.export_demo`; CI проверяет, что снимок не устарел.

## Живой режим

```bash
docker compose up --build                    # DEMO_MODE по умолчанию 0
```

Настройки перечислены в [.env.example](.env.example). Прежде чем включать живой режим, прочитайте
[«Ограничения»](#ограничения): площадки закрывают автоматический доступ, а их правила это обычно запрещают.

Без Docker (Python 3.12):

```bash
cd backend
pip install -r requirements.txt
playwright install chromium
uvicorn app.main:app --host 127.0.0.1 --port 8000
# во втором терминале
cd frontend && npm ci && npm run dev
```

Переменная `DEMO_MODE=1` включает демо и при таком запуске.

## Что делает сервис

- Нормализует запрос: раскладка клавиатуры, частые опечатки, размеры шин (`205 55 r16` → `205/55 R16`), синонимы.
- Определяет категорию по ключевым словам.
- Параллельно опрашивает четыре группы источников; сбой одной не останавливает остальные.
- Дополняет группы предложениями агрегатора price.ru по названию магазина.
- Разбирает JSON-ответы, HTML, JSON-LD, microdata и встроенный в страницу JSON.
- Считает релевантность (совпадение слов и чисел, символьные триграммы) и полноту карточки.
- Собирает блок «Рекомендуемые» по эвристической оценке из цены, текстового сходства и ключевых слов.
  Это набор формул с фиксированными правилами, обучаемой модели нет.

## Архитектура

```text
React + Vite (Nginx :3000)
        │ /api/*
        ▼
FastAPI :8000
        │
app/parsers/service.py ── оркестрация, кэш последнего удачного ответа в памяти
        ├── wildberries.py ─┐
        ├── ozon.py         ├── http_client.py (curl_cffi / httpx), browser.py (Playwright)
        ├── yandex_market.py│   extractors.py (JSON-LD, HTML, встроенный JSON)
        ├── runet.py ───────┘
        ├── aggregator.py        price.ru, один проход на поисковый запрос
        ├── query_normalizer.py  common.py (модель товара, релевантность)  ml_ranker.py
        └── app/demo/            вымышленные предложения для DEMO_MODE
```

Базы данных и авторизации нет.

| Путь | Содержимое |
|---|---|
| `backend/` | API, парсеры, демо-данные, тесты |
| `frontend/` | интерфейс и тесты утилит |
| `prototypes/` | самостоятельные скрипты участников команды, приложением не используются |
| `docs/hackathon/` | материалы времён хакатона (не описывают текущий код) |

### API

| Метод | Назначение |
|---|---|
| `POST /api/search` (`query`, `category`, `region`, `limit` 1–30) | поиск; то же через `GET /api/search?q=...` |
| `GET /api/search/suggest?q=` | подсказки |
| `GET /api/health` | состояние сервиса и признак `demoMode` |
| `GET /api/parsers/health` | итог последнего запуска каждого источника |
| `GET /api/parsers/smoke` | короткий поиск по всем источникам (в живом режиме обращается к площадкам) |

Ответ поиска: `groups` (по источникам: `status`, `count`, `errorReason`, `diagnostics`, `items`),
`recommended`, `summary`, `normalizedQuery`, `expandedQueries`, `demoMode`.
Статусы: `ok`, `empty`, `blocked`, `error`, `skipped`. Если прямой парсер не дал результата, а price.ru дал,
статус группы `ok`, а исходный сохранён в `diagnostics.directStatus`.

## Команда

Вклад каждого виден в [истории коммитов](https://github.com/Oleg4311/tenderhack_spb_2026/commits/hackathon).

| Участник | Что видно в истории |
|---|---|
| [Oleg4311](https://github.com/Oleg4311) (Олег), full-stack разработчик | backend, парсеры, интерфейс, Docker |
| [Vladimir-Plat](https://github.com/Vladimir-Plat) | скрипт сортировки результатов `ml.py` (теперь `prototypes/ml_sorting.py`) |
| [BabakotUUUUU](https://github.com/BabakotUUUUU) | расширение запросов `RDT-expander` (теперь `prototypes/rdt_expander.py`) |
| [art7235](https://github.com/art7235) | варианты парсеров с SearXNG в ветке `my-work-branch`; в `main` эти коммиты не вошли |

## Проверки

```bash
cd backend && pip install -r requirements-dev.txt && ruff check app scripts tests && python -m pytest
cd frontend && npm ci && npm test && npm run build
```

Тесты используют только синтетические данные; внешние соединения в тестах backend запрещены фикстурой.
CI дополнительно собирает оба образа, поднимает Docker Compose в демо-режиме и выполняет поиск через Nginx.

## Хакатон и доработки после него

Состояние на конец хакатона отмечено тегом
[`hackathon`](https://github.com/Oleg4311/tenderhack_spb_2026/tree/hackathon).

После хакатона (с помощью [Claude Code](https://claude.com/claude-code)):

- прокси читается из окружения, а не из файла compose; пароль прокси больше не пишется в лог;
- исправлен разбор цен с копейками («1299.00» превращалось в 129900);
- цена и рейтинг больше не берутся из первого попавшегося на странице числа;
- исправлены нормализация запросов («205/55 r16», «hp», «футболка мужская»), ложное определение шин
  по слову «машина», разбор вложенной цены, признак «нет в наличии», список `offers` в JSON-LD;
- price.ru опрашивается один раз на поиск вместо четырёх одинаковых проходов; запись его сырых ответов
  на диск выключена по умолчанию;
- добавлены демо-режим, статичное демо, проверка ссылок в интерфейсе, тесты и CI;
- удалены неиспользуемые модули (краулер, индекс SQLite, старые NLP- и ML-модули, заготовки агрегаторов),
  настройки неиспользуемого SearXNG, функция OCR капчи (нигде не вызывалась) и случайные файлы;
- прототипы и старые документы перенесены в `prototypes/` и `docs/hackathon/`.

## Ограничения

**Живой сбор данных ненадёжен.** Проверка после хакатона состояла из двух одиночных запросов без прокси
с одной машины (29.11.2026): поиск price.ru ответил 15 позициями с ценами (среди них не оказалось магазинов,
распознанных как Wildberries, Ozon или Яндекс Маркет), поисковый API Wildberries вернул HTTP 403.
Полный живой поиск, Playwright, Ozon, Яндекс Маркет и магазины Рунета после хакатона **не проверялись**.
Структуры ответов площадок меняются; тесты на синтетических данных этого не обнаружат.

**Обход защиты от ботов.** Написанный на хакатоне код маскирует автоматизацию: подменяет признаки браузера,
TLS-профиль и User-Agent (в том числе под мобильные приложения), ротирует прокси. Это может нарушать
правила площадок. После хакатона эти механизмы не развивались; использовать живой режим без разрешения
владельцев сайтов не следует. Решения капч в приложении нет.

**Прочее:**

- Нет авторизации и ограничения частоты запросов; CORS открыт для всех источников. Не выставляйте API в интернет.
- Один живой поиск порождает много исходящих запросов и может длиться десятки секунд (общий таймаут 85 с).
- Кэш удачных ответов живёт в памяти без срока годности и ограничения размера; после сбоя источника
  могут вернуться устаревшие цены (`diagnostics.cacheHit`).
- Регион влияет на Wildberries и Яндекс Маркет только для части городов; price.ru всегда опрашивается с `region_id=1`.
- Признак блокировки определяется по словам на странице и может срабатывать ложно.
- Веса «Рекомендуемых» не нормированы: для запросов из одного-двух слов сумма больше 1, а вес ключевых слов нулевой.
  Расстояние до продавца не вычисляется. Качество ранжирования не измерялось.
- Интерфейс загружает шрифты с Google Fonts.
- Лицензия не выбрана.

## English

**PriceHunt** is a Tender Hack Saint Petersburg 2026 project: it searches for product prices on Wildberries,
Ozon, Yandex Market and other Russian online shops, normalizes the offers, ranks them with hand-written
heuristics and groups them by source. Stack: FastAPI, curl_cffi/httpx, Playwright, React, Vite, Docker Compose.

Try it without touching any external site: `DEMO_MODE=1 docker compose up --build`, or
`cd frontend && npm ci && npm run demo`. All demo products, prices and sellers are invented.

Live scraping is unreliable and was barely re-verified after the hackathon (price.ru answered one request,
the Wildberries search API returned 403). The hackathon code contains anti-bot evasion that may violate the
terms of the sites; do not use live mode without permission. Post-hackathon fixes, tests, CI and demo mode
were made with Claude Code. Team contributions are visible in the commit history; the repository owner,
Oleg4311, is a full-stack developer. No license has been chosen.
