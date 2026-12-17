# План

- [x] BOOTSTRAP: определить архитектуру, протокол, проверяемую схему задачи и стартовую CI-проверку.
- [ ] DEV-001: Go HTTP-сервис с health endpoint и unit-тестами; первый эксперимент локального исполнителя.
- [ ] DEV-002: React/TypeScript/Vite, отображение состояния backend.
- [ ] DEV-003: PostgreSQL, миграции и локальный Docker Compose.
- [ ] DEV-004: CRUD задач, валидация и интеграционные тесты.
- [x] ORCH-001 (pilot): OpenAI-compatible loopback API, строгий JSON file adapter и проверка allowlist DEV-001.
- [ ] ORCH-001 (general): универсальный контекст и unified diff patch handler.
- [x] ORCH-002 (pilot): Docker sandbox, isolated worktree, ограниченный retry loop и локальные журналы DEV-001.
- [ ] ORCH-002 (general): постоянная очередь, возобновление работы, универсальный реестр команд.
- [x] ORCH-003 (pilot): отдельная ветка, commit, push, PR и чтение ревью по текущему SHA.
- [ ] ORCH-003 (general): автоматическая обработка доверенных review и patch, дедупликация и эскалация.
- [ ] ORCH-004: практический тест фонового ревью GitHub и отчёт об эффективности.

Первый эксперимент выполняется по инструкции docs/LOCAL_RUN.md, затем измеряем качество и подтверждаем работу событийного ревью.
