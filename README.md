# PriceHunt: поиск цен в открытых источниках

Проект хакатона **Tender Hack, Санкт-Петербург, 2026** (по истории коммитов: 22–24 мая 2026).
По запросу, категории и региону сервис собирает предложения из Wildberries, Ozon, Яндекс Маркета и
интернет-магазинов Рунета, приводит их к одному формату, ранжирует и показывает по источникам.

[![CI](https://github.com/Oleg4311/pricehunt/actions/workflows/ci.yml/badge.svg)](https://github.com/Oleg4311/pricehunt/actions/workflows/ci.yml)

![Демо-режим: результаты поиска на вымышленных данных](docs/screenshots/results-tires.png)

> На скриншотах демо-режим: все товары, цены, продавцы и отзывы вымышлены.

## Задача

Поиск цен на товары в открытых источниках без внешних поисковых API. Категории: одежда (`clothes`),
шины (`tires`), офисная техника и товары (`office`). В подвале интерфейса команды указаны
«Портал Поставщиков» и «ДИТ Москвы». Текста постановки задачи в репозитории нет.

## Быстрый старт: демо

По умолчанию включён демо-режим: он не обращается ни к одной площадке. Нужен Docker:

```bash
docker compose up --build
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

> **Внимание.** В живом режиме сервис отправляет запросы сторонним сайтам. Прежде чем включать его, проверьте,
> что правила этих площадок разрешают автоматический сбор данных: разрешения в `robots.txt` для этого мало.

Включается только явным значением `DEMO_MODE=0` (любое другое оставляет демо):

```bash
DEMO_MODE=0 docker compose up --build        # PowerShell: $env:DEMO_MODE=0; docker compose up --build
```

Живой режим принимает отказ площадки как окончательный ответ, поэтому **многие источники будут
`blocked`**. Настройки перечислены в [.env.example](.env.example); прочитайте [«Ограничения»](#ограничения).

Без Docker (Python 3.12):

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
# во втором терминале
cd frontend && npm ci && npm run dev
```

При таком запуске тоже действует демо; для живого режима задайте backend `DEMO_MODE=0`.

## Что делает сервис

- Нормализует запрос: раскладка клавиатуры, частые опечатки, размеры шин (`205 55 r16` → `205/55 R16`), синонимы.
- Определяет категорию по ключевым словам.
- Параллельно опрашивает четыре группы источников; сбой одной не останавливает остальные.
- Читает обычные страницы поиска и товаров: JSON-LD, microdata, встроенный в страницу JSON, HTML.
- Считает релевантность (совпадение слов и чисел, символьные триграммы) и полноту карточки.
- Собирает блок «Рекомендуемые» по эвристической оценке из цены, текстового сходства и ключевых слов.
  Это набор формул с фиксированными правилами, обучаемой модели нет.

## Как сервис обращается к сайтам

- Обычный HTTP-клиент (httpx), без браузера. User-Agent: `PriceHunt/2.0 (educational price search prototype)`.
- Перед страницей читается `robots.txt` сайта; запрещённые пути не запрашиваются (поддержаны `*`, `$`
  и `Crawl-delay`). Если `robots.txt` недоступен из-за ошибки сервера или сети, сайт не опрашивается.
- Запросы к одному сайту начинаются не чаще раза в 2 секунды (или реже, по `Crawl-delay`).
- Отказ (HTTP 401, 403, 407, 418, 429, 451, 498, 503, запрет в `robots.txt`, страница с капчей) даёт статус
  `blocked`. Повторов и обходных путей нет; отказавший по HTTP или капчей сайт не опрашивается 10 минут.
- Маркетплейс получает один запрос страницы поиска (плюс `robots.txt` и перенаправления).
- Внутренние API сайтов и мобильных приложений не используются.

## Архитектура

```text
React + Vite (Nginx :3000)
        │ /api/*
        ▼
FastAPI :8000
        │
app/parsers/service.py ── оркестрация
        ├── marketplaces.py  Wildberries, Ozon, Яндекс Маркет
        ├── runet.py         интернет-магазины по категориям
        │       └── http_client.py (httpx), robots.py, extractors.py
        ├── query_normalizer.py  common.py (модель товара, релевантность)  ml_ranker.py
        └── app/demo/        вымышленные предложения для DEMO_MODE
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
Статусы: `ok`, `empty`, `blocked` (сайт отказал), `error`, `skipped`.

## Команда

Вклад каждого виден в [истории коммитов](https://github.com/Oleg4311/pricehunt/commits/hackathon).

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
[`hackathon`](https://github.com/Oleg4311/pricehunt/tree/hackathon).

После хакатона:

- **убрано всё, что маскировало автоматизацию или обходило защиту**: подмена признаков браузера, имитация
  TLS и User-Agent, ротация прокси, повторы после блокировки, браузерный сбор через Playwright, внутренние API
  сторонних сайтов и приложений, дополнение выдачи через API price.ru, настройки прокси, заметки с разбором
  чужих приложений; вместо этого добавлены честный User-Agent, `robots.txt`, паузы и статус `blocked`;
- кэш, подменявший отказ источника старыми результатами, удалён;
- исправлен разбор цен с копейками («1299.00» превращалось в 129900);
- цена и рейтинг больше не берутся из первого попавшегося на странице числа;
- исправлены нормализация запросов («205/55 r16», «hp», «футболка мужская»), ложное определение шин
  по слову «машина», разбор вложенной цены, признак «нет в наличии», список `offers` в JSON-LD;
- добавлены демо-режим, статичное демо, проверка ссылок в интерфейсе, тесты и CI;
- удалены неиспользуемые модули (краулер, индекс SQLite, старые NLP- и ML-модули, заготовки агрегаторов),
  настройки неиспользуемого SearXNG, функция OCR капчи (нигде не вызывалась) и случайные файлы;
- прототипы и старые документы перенесены в `prototypes/` и `docs/hackathon/`.

## Ограничения

**Живой режим даёт мало данных, и это ожидаемо.** Проверка 30.11.2026, по одному поиску «ноутбук» на
маркетплейс, 6 запросов без прокси с одной машины:

| Источник | Результат |
|---|---|
| Wildberries | `blocked`: HTTP 498 |
| Ozon | `blocked`: запрет в `robots.txt` |
| Яндекс Маркет | `ok`: разобраны 3 позиции (точность цен и названий не сверялась с сайтом) |

Повторная проверка 01.12.2026 в Docker, один поиск «ноутбук»: Wildberries и Ozon `blocked`, Яндекс Маркет `ok` (5 позиций), магазины Рунета `empty` (три отказали по `robots.txt` или HTTP 403, ещё один не дал позиций). Страницы, которые заполняются скриптами,
без браузера дадут `empty`. Разрешение в `robots.txt` не означает, что правила сайта допускают сбор данных:
перед использованием живого режима это нужно проверить. Структуры страниц меняются; тесты на синтетических
данных этого не обнаружат.

**Прочее:**

- Нет авторизации и ограничения частоты запросов; CORS открыт для всех источников. Не выставляйте API в интернет.
- Живой поиск может длиться десятки секунд из-за пауз между запросами (общий таймаут 85 с); при нехватке
  времени часть магазинов останется непрочитанной.
- Регион передаётся только Яндекс Маркету и только для части городов.
- Страница с капчей распознаётся по словам в тексте; возможны ложные `blocked`.
- Веса «Рекомендуемых» не нормированы: для запросов из одного-двух слов сумма больше 1, а вес ключевых слов нулевой.
  Расстояние до продавца не вычисляется. Качество ранжирования не измерялось.
- Интерфейс загружает шрифты с Google Fonts.
- Лицензия не выбрана.

## English

**PriceHunt** is a Tender Hack Saint Petersburg 2026 project: it searches for product prices on Wildberries,
Ozon, Yandex Market and other Russian online shops, normalizes the offers, ranks them with hand-written
heuristics and groups them by source. Stack: FastAPI, httpx, React, Vite, Docker Compose.

Try it without touching any external site: `docker compose up --build` (demo mode is the default), or
`cd frontend && npm ci && npm run demo`. All demo products, prices and sellers are invented.

Live mode is opt-in (`DEMO_MODE=0`); check that the rules of the sites allow automated access first.
It uses a plain HTTP client with an honest User-Agent, obeys robots.txt, keeps a moderate request rate
and treats a refusal as final, so many sources are reported as `blocked`. In a check on 2026-11-30 Wildberries
answered HTTP 498, Ozon's robots.txt disallowed the page and Yandex Market returned a page with offers; shops
were not checked. A Docker run on 2026-12-01 gave the same marketplace statuses; the shops returned no offers. The evasion techniques written during the hackathon were removed from the current code.
Post-hackathon changes were made later. Team contributions are visible in the commit history; the
repository owner,
Oleg4311, is a full-stack developer. No license has been chosen.
