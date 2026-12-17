# AI Dev Lab

Экспериментальная лаборатория совместной разработки: облачный архитектор (ChatGPT), локальный исполнитель (Qwen), приватный GitHub и проверяемые задачи.

Целевое приложение — простой менеджер задач: React + TypeScript / Vite, Go REST API, PostgreSQL, Docker Compose. Модели взаимозаменяемы.

## Текущее состояние

- Подготовлен протокол взаимодействия и очередь задач.
- Первая задача DEV-001: локальная модель реализует минимальный Go-сервис.
- Локальный runner DEV-001 умеет вызвать Qwen через OpenAI-compatible localhost API, проверить ответ, протестировать Go в изолированном Docker и (с флагом --publish) создать PR. Постоянная очередь и применение облачных патчей пока не реализованы.

## Проверка стартового каркаса

С Python 3.11+ из корня:

```sh
python -m orchestrator validate
python -m orchestrator list
python -m unittest discover -s tests -p "test_*.py" -v
```

[Первый локальный запуск](docs/LOCAL_RUN.md).

Архитектура: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
Протокол: [docs/AGENT_PROTOCOL.md](docs/AGENT_PROTOCOL.md).
План: [docs/ROADMAP.md](docs/ROADMAP.md).
Первая задача: [tasks/DEV-001.json](tasks/DEV-001.json).

Ни одного рабочего секрета в репозиторий. Перед выполнением задач создать отдельную ветку; main защищается ручной проверкой и политикой GitHub.

