# AI Dev Lab

Приватная лаборатория автономной разработки: ChatGPT как архитектор и ревьюер, локальный Qwen как необязательный исполнитель, GitHub Issues/Projects, CI и подтверждение владельцем перед merge.

## Готовые эксперименты

- **DEV-001** — минимальный Go HTTP-сервис с независимым контрактом `GET /healthz`, локальная генерация через Qwen и проверяемый патч архитектора. PR [#5](https://github.com/nigdanil/ai-dev-lab/pull/5) и [#6](https://github.com/nigdanil/ai-dev-lab/pull/6) объединены.
- **«Тёплый глоток»** — законченный учебный MVP кофейни: Go/pgx, PostgreSQL, React/TypeScript/Vite, Nginx и Docker Compose. Шесть этапов [#7–#12](https://github.com/nigdanil/ai-dev-lab/issues?q=COFFEE) приняты; PR [#14](https://github.com/nigdanil/ai-dev-lab/pull/14) объединён после зелёной CI и локальной проверки владельцем 18.12.2026.
- **LAB-02** — [GitHub Projects](https://github.com/users/nigdanil/projects/15), синхронизация семи задач через локальный `gh` CLI, PR [#15](https://github.com/nigdanil/ai-dev-lab/pull/15).

## Запустить кофейню

Из корня актуального `main`, с запущенным Docker Desktop / Docker Engine:

```bash
docker compose -f coffee/compose.yaml up -d --build
```

Откройте http://127.0.0.1:8082. PostgreSQL и API не публикуются наружу; данные сохраняются в именованном томе. Это локальное учебное приложение без онлайн-платежей и production-аудита.

[Полная инструкция, API и ограничения](coffee/README.md).

## Проверки и работа лаборатории

Python 3.11+:

```bash
python -m orchestrator validate
python -m orchestrator list
python -m unittest discover -s tests -p "test_*.py" -v
```

CI: Bootstrap checks и Coffee integration (сборка, Go/TS, HTTP/SQL, Chromium, сохранность данных и сессий при пересоздании). [GitHub Actions](https://github.com/nigdanil/ai-dev-lab/actions).

- [Локальный runner и патчи](docs/LOCAL_RUN.md)
- [Архитектура](docs/ARCHITECTURE.md)
- [Протокол и правила работы](docs/AGENT_PROTOCOL.md)
- [План и результаты](docs/ROADMAP.md)
- [Синхронизация Projects](docs/COFFEE_PROJECTS.md)

Никаких рабочих секретов в Git. Изменения проходят через ветки и проверяемые PR; merge — только по разрешению владельца.
