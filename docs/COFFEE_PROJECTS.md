# Coffee Project — штатная доска GitHub

На Windows в Git Bash один раз добавьте scope Projects в **уже существующую локальную** сессию gh:

```bash
gh auth refresh -s project
```

Авторизацию подтверждает владелец, токен не передаётся ChatGPT.

Для настройки из текущей ветки проекта:

```bash
python scripts/coffee_projects.py --watch
```

Скрипт находит или создаёт только приватный проект `AI Dev Lab — Coffee Shop`,
связывает его с `nigdanil/ai-dev-lab`, добавляет issues #7–#13 и синхронизирует стандартный Status и поле Lab stage.
В интерфейсе GitHub Projects создайте Board view и сгруппируйте по `Lab stage` для пяти колонок (Queue, In progress, In review, Done, Blocked).
Без --watch — разовая синхронизация. Ctrl+C останавливает наблюдение, не удаляет доску.
План и результаты видны в самих Issues/PR даже без запущенного скрипта.
Смена статуса хранится в теле фиксированной issue в маркере `<!-- coffee-status: In review -->`.
Для Done требуется проверка текущего head и CI; статус этапа не означает merge.
Скрипт не выполняет код из GitHub, не читает токены и не объединяет PR.
