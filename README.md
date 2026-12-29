# Гострі язики — браузерна багатокористувацька гра з ШІ / Sharp tongues / Codenames

Окремий проєкт: FastAPI + WebSocket + React/TypeScript + `uv` + Docker Compose + Caddy.
Побудовано на основі розбору `course-infra-3/AI-Agentic-Engineer/code/Chapter-02/solution/my_test_game.py` (`llm_provider.py` включено в `backend/app/llm_provider.py`, щоб контейнер був автономним).

## Правила гри

- Дві команди (**червоні / сині**), **рівного розміру** (за замовчуванням по 3, від 3 до 8).
- У кожній команді **1 майстер + гравці**; якщо людей не вистачає — порожні слоти заповнює ШІ (за кнопкою «Заповнити ШІ» або автоматично при старті).
- **Кольори невідкритих карт бачить тільки майстер.** Сервер надсилає різний стан для ролі `master` і `agent`; у відповідях для гравців поля `color` просто немає.
- Поле 5×5: 25 слів, 8 карт стартової команди, 7 іншої, 1 поліцейський, 9 нейтральних. Нове випадкове поле щораунду.
- Майстер дає підказку «одне слово + число N» (не збігається зі словами на полі). Гравці активної команди відповідають **по черзі**, мають **N + 1 спроб** і можуть явно **передати хід** (поточний гравець або майстер активної команди).
- **Поліцейський** → миттєва поразка команди в раунді. **Будь-яка інша не своя карта** (сіра або суперника) → передача ходу.
- Перемог у матчі: **1–5** (за замовчуванням до 1). Після раунду поле оновлюється, стартова команда чергується.
- Таймер на хід для людей: **0 / 5 / 10 / 15 / 30 сек** (0 = вимкнено). Для ШІ таймер не діє, поки модель думає; при перевищенні часу хід переходить іншій команді.
- Ідентифікація — **httpOnly cookie** (`gst_session`), код кімнати 6 символів. Нік, команда й роль запам'ятовуються в `localStorage` браузера (`gst_profile`) і підставляються у форми створення/приєднання; після входу зберігається фактична роль/команда, призначена сервером.

## Структура

```text
game-sharp-tongues/
  pyproject.toml / uv.lock        # uv: бекенд і dev-залежності
  docker-compose.yml              # dev, game-server, redis, postgres, caddy
  Caddyfile                       # HTTPS, /api + /ws → backend, / → React
  .devcontainer/                  # devcontainer для VS Code / OpenCode
  .vscode/                        # launch.json (debugpy + Chrome CDP), tasks.json
  backend/
    Dockerfile                    # uv sync --frozen --no-dev + uvicorn
    app/
      main.py                     # REST + WebSocket + lifespan (ticker, AI)
      engine.py                   # авторитетний автомат і валідація правил
      projection.py               # єдине місце формування стану за роллю
      service.py                  # лок/команди/таймери/планувальник ШІ
      models.py, config.py, words.py
      ai/prompts.py               # MASTER_PROMPT (кольори) vs PLAYER_PROMPT (без кольорів)
      ai/actor.py                 # виклик LLM, ретраї, резервна підказка
      llm_provider.py             # копія з курсу (openai/openrouter/minimax/ollama)
      store/memory.py             # dev
      store/redis.py              # Pub/Sub + розподілений лок для публічного доступу
      store/history.py            # Postgres: історія раундів/матчів
      tests/                      # pytest: правила, cookie, прихованість кольорів
  frontend/                       # React + TS + Vite
    vite.config.ts                # proxy /api і /ws → game-server:8000
    src/                          # api.ts, useGameSocket.ts, components/, pages/
  caddy/Dockerfile                # multi-stage: npm run build → Caddy static
```

## Швидкий старт (Docker Compose)

```bash
cp .env.example .env
# вкажіть OPENROUTER_API_KEY / OPENAI_API_KEY або LLM_PROVIDER=ollama

docker compose up -d --build
```

- **Розробка в браузері:** VS Code → «Reopen in Container» (`.devcontainer/devcontainer.json` підключається до сервісу `dev`; Node 22 ставиться feature `node:2`, uv — через `pip`, OpenCode CLI — у `postCreateCommand`, розширення `sst-dev.opencode` — у списку розширень). Домашній каталог `/home/vscode` змонтований у named volume `dev-home`, тому історія команд (bash/OpenCode), конфіги, git-налаштування та VS Code extensions зберігаються між перебілдами. Щоб скинути їх, видаліть відповідний named volume (повне ім'я див. у `docker compose config`). Сокет Docker проброшений у `dev`, але `docker compose` надійніше запускати **з хоста** (у devcontainer Docker CLI встановлюється best-effort, бо офіційний feature тягне зовнішні apt-репо). Потім у терміналі devcontainer:
  ```bash
  cd frontend && npm run dev
  ```
  Відкрийте `http://localhost:5173`. Vite проксіє `/api` і `/ws` на `game-server:8000`, тому httpOnly-cookie працює без CORS.
- **Публічний доступ (Caddy):** `SITE_ADDRESS=game.example.com SECURE_COOKIE=true STORE_BACKEND=redis HISTORY_BACKEND=postgres docker compose up -d --build caddy game-server redis postgres`
  Caddy автоматично отримує TLS-сертифікат; браузер відкриває `https://game.example.com`.

### Без Docker (локально)

```bash
uv sync
uv run uvicorn app.main:app --app-dir backend --reload --port 8000   # бекенд
cd frontend && VITE_BACKEND_TARGET=http://localhost:8000 npm run dev # фронт
```

## Дебаг

### Бекенд (брейкпоінти Python)
Сервіс `game-server` запускається під `debugpy` на порту `5678` (порт **не** публікується на хост, щоб не конфліктувати з іншими проєктами; він доступний лише всередині compose-мережі). Усередині devcontainer у VS Code:
**Run and Debug → «Attach FastAPI (debugpy :5678)»** (`connect` до `game-server:5678`, `pathMappings` `/workspace/backend` ↔ `/app`).

### Фронтенд (брейкпоінти React/TS)
1. **Найпростіше:** відкрийте `http://localhost:5173` у браузері на хості → F12 → **Sources** (source maps увімкнені й у dev, і в prod-збірці). У **Network → WS** видно всі кадри стану — зручно перевіряти, що гравцю не надходить `color` невідкритих карт.
2. **З(devcontainer) через VS Code:** запустіть Chrome на **хості** з віддаленим налагодженням:
   ```bash
   google-chrome --remote-debugging-port=9222 --remote-allow-origins='*' --user-data-dir=/tmp/gst-chrome
   ```
   потім у VS Code (всередині devcontainer): **«Attach React (host Chrome CDP :9222)»** — брейкпоінти працюють прямо в редакторі, `host.docker.internal` проброшений у compose.
3. **Тести:** `.vscode/tasks.json` → «Backend: pytest» або конфіг «Pytest: поточний файл».

## API / WebSocket (коротко)

- `POST /api/rooms` `{name, team, role}` → створює кімнату, ставить cookie
- `POST /api/rooms/{code}/join` `{name, team?, role?}` → приєднання, cookie
- `GET /api/rooms/{code}/state` → персональний snapshot згідно з роллю
- `POST /api/rooms/{code}/action` `{type, ...}` → ті самі дії, що й по WS (фолбек/діагностика)
- `WS /ws/rooms/{code}` → cookie авторизує з'єднання; повідомлення: `state`, `error`, `pong`; дії: `give_clue`, `guess`, `pass_turn`, `start_match`, `next_round`, `add_ai`, `fill_ai`, `set_config`, `ping`

## Тести

```bash
uv run pytest -q
uv run ruff check --no-respect-gitignore backend/app
cd frontend && npm run typecheck && npm run build
```
