# Video Comment Bot

Telegram-бот предлагает комментарии к выбранному моменту видео. Отправь ролик, укажи время и выбери один из шести стилей. По умолчанию бот пришлёт **три варианта**.

## Как это работает

Например, для метки `01:23` бот берёт по 5 секунд до и после неё. Тот же момент можно указать как `83` или `00:01:23`.

```mermaid
flowchart TD
    A["Видео в Telegram"] --> B["FFprobe проверяет длительность"]
    B --> C["Пользователь выбирает 01:23 и стиль"]
    C --> D["FFmpeg вырезает фрагмент 01:18–01:28"]
    D --> E["Gemini анализирует кадры, речь и звуки"]
    E --> F["Gemini пишет комментарии в выбранном стиле"]
    F --> G["Бот отправляет варианты в чат"]
    G -->|Ещё варианты или смена стиля| F
    G -->|Другой тайминг| C
```

При смене стиля бот использует сохранённый анализ. После 30 минут бездействия он завершает сеанс и удаляет свою временную копию видео.

<details>
<summary><strong>Как видео проходит через модули проекта</strong></summary>

Файлы указаны относительно [src/video_comment_bot](src/video_comment_bot).

![Путь видео через модули бота от загрузки в Telegram до генерации комментариев в Gemini](docs/module-flow.svg)

При повторной генерации `bot/handlers.py` передаёт сохранённый анализ сразу в `generation/comments.py`. Повторно вырезать и отправлять фрагмент в Gemini не нужно.

</details>

<details>
<summary><strong>Как работает бот в Docker Compose</strong></summary>

![Контейнеры telegram-api и bot обмениваются сообщениями по HTTP и используют общий том telegram-data для видео](docs/docker-architecture.svg)

Локальный сервер Telegram Bot API сохраняет видео в общий том. Бот читает файл из этого тома и отправляет в Gemini только фрагмент вокруг выбранной метки.

</details>

## Запуск

Скопируй [шаблон](.env.example) командой `cp -n .env.example .env` и заполни `.env`.

| Переменная | Где получить | Когда нужна |
| --- | --- | --- |
| `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/apikey) | Во всех режимах |
| `BOT_TOKEN` | [@BotFather](https://t.me/BotFather) | Для бота |
| `TELEGRAM_API_ID`, `TELEGRAM_API_HASH` | [Telegram](https://my.telegram.org/apps) | Только для Docker Compose |

Для команд с `uv` нужны Python 3.12+, FFmpeg и FFprobe. В Docker-образе они уже есть.

**Консоль** — замени `video.mp4` на путь к своему ролику.

```bash
uv run video-comment-bot --video video.mp4 --time 01:23 --style funny
```

**Telegram через облачный Bot API** — до 20 МБ.

```bash
uv run python -m video_comment_bot.bot
```

**Telegram через Docker Compose** — до 200 МБ, от 1 секунды до 10 минут.

При переходе с облачного Bot API на локальный останови бота и один раз вызови [logOut](https://core.telegram.org/bots/api#logout).

```bash
docker compose up -d --build
```

В Telegram отправь `/start` для начала работы, `/help` для справки или `/cancel` для сброса сеанса.

## Проверки

```bash
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy --strict
uv run --locked pytest -q
```

[GitHub Actions](.github/workflows/ci.yml) запускает проверки и собирает Docker-образ при каждом push и pull request.

## Авторы

- **Артём** — обработка видео, Gemini, консольный интерфейс, Docker и CI.
- **Иван** — Telegram-бот, управление сеансами, выбор стиля и повторная генерация.
