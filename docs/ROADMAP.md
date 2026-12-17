# План

- [x] BOOTSTRAP: определить архитектуру, протокол, проверяемую схему задачи и стартовую CI-проверку.
- [ ] DEV-001: Go HTTP-сервис с health endpoint и unit-тестами; первый эксперимент локального исполнителя.
- [ ] DEV-002: React/TypeScript/Vite, отображение состояния backend.
- [ ] DEV-003: PostgreSQL, миграции и локальный Docker Compose.
- [ ] DEV-004: CRUD задач, валидация и интеграционные тесты.
- [ ] ORCH-001: local LLM adapter (OpenAI-compatible localhost API), планирование контекста и patch handler.
- [ ] ORCH-002: безопасный runner, isolated worktree, журнал попыток и независимые проверки.
- [ ] ORCH-003: GitHub PR/review, проверка SHA, защита от дублей и ограничение retries.
- [ ] ORCH-004: практический тест фонового ревью GitHub и отчёт об эффективности.

До автоматизации записи в GitHub первый цикл можно выполнить вручную: локальная UI/CLI модель, отдельная ветка, проверки, PR, запрос ревью в ChatGPT.
