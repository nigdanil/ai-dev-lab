# Первый запуск (Windows, PowerShell)

## Необходимые компоненты
- Git, GitHub CLI (gh), Python 3.11+.
- Docker Desktop с запущенным Linux container engine.
- Ollama для Windows (https://ollama.com/download) или локальный llama.cpp server с OpenAI-compatible API.
- Не нужен OpenAI API key. У Qwen нет доступа к GitHub-токенам.

Проверка из PowerShell:

```powershell
git --version
gh --version
python --version
docker version
ollama --version
nvidia-smi
```

Авторизуй GitHub CLI и клонируй только приватный экспериментальный репозиторий:

```powershell
gh auth login --hostname github.com --web --git-protocol https
gh auth setup-git
gh repo clone nigdanil/ai-dev-lab
cd ai-dev-lab
git pull --ff-only
```

Настрой локальную Git identity, если её ещё нет (используй собственные имя и e-mail GitHub).

## Загрузка модели

```powershell
ollama pull qwen2.5-coder:7b
```

Ollama должен работать как локальный сервер, обычно http://127.0.0.1:11434. Для 8 GB VRAM это разумная первая модель; скорость и качество измеряем. Для другого сервера укажи --base-url и --model; сервер должен быть доступен только на loopback HTTP /v1. Не открывай порт наружу.

## Сборка доверенного тестового образа

```powershell
docker build -t ai-dev-lab-sandbox:go sandbox
python -m orchestrator validate
python -m unittest discover -s tests -p "test_*.py" -v
```

Первый docker build скачивает образ и Python. Сгенерированный Go-код запускается с network none, read-only filesystem, ограниченными CPU, RAM и PIDs; монтируются только три файла backend и неизменяемые проверки. Это дополнительная изоляция, не абсолютная гарантия безопасности.

## Полный первый цикл (исторический пилот DEV-001)

```powershell
python -m orchestrator.runner run DEV-001 --model qwen2.5-coder:7b --publish
```

DEV-001 уже завершён и объединён в main; эти команды приведены для воспроизведения пилота в отдельной тестовой копии. Для нового проекта не переиспользуйте завершённый task ID без нового согласованного контракта.

С --publish скрипт создаёт task branch agent/dev-001, commit, push и открытый PR с заголовком [DEV-001]. Без флага он лишь генерирует и тестирует кандидата, сохраняя файлы в .orchestrator/runs, не меняя Git. Не запускать одновременно два экземпляра. При существующей ветке скрипт откажется перезаписывать её.

Runner запрашивает у модели JSON Schema с тремя точными ключами-файлами (`response_format`). Для серверов без поддержки schema можно явно добавить `--prompt-only`; строгая локальная валидация остаётся включена. Полный необработанный ответ модели и ошибки сохраняются только локально в `.orchestrator/runs/.../model-response-N.json` и `model-error-N.txt`; результаты тестов в `attempt-N/test.log`. Не отправляй эти файлы в Git.  Лишние пути, неподходящие ответы, секретоподобные значения и ошибки тестов отклоняются. Не более трёх модельных запросов. При успешной проверке PR создаётся; если тест не прошёл, ничего не пушится.

## llama.cpp + Qwen3.5-9B (Git Bash)

После запуска локального сервера с alias qwen3.5-9b на порту 8081:

```bash
curl -fsS http://127.0.0.1:8081/health
python -m orchestrator.runner run DEV-001 \
  --base-url http://127.0.0.1:8081/v1 \
  --model qwen3.5-9b --publish
```

Для отдельного эксперимента в thinking-режиме перезапусти llama.cpp с
`--reasoning on --reasoning-format deepseek --reasoning-budget 1536 --ctx-size 8192`
и добавь `--sampling-profile qwen-thinking` к команде runner.
Этот профиль применяет рекомендуемые Qwen3.5 параметры для точного кодинга:
temperature 0.6, top_p 0.95, top_k 20, min_p 0, presence_penalty 0, repeat_penalty 1.
Лимит полного ответа остаётся 4096 токенов. Проверяем фактические ответы и логи;
поддержка режима reasoning + schema зависит от версии llama.cpp.
Без профиля сохранено прежнее поведение.

Сервер должен быть доступен только на loopback. Не использовать секреты в промптах.

## Ревью

После автоматического обзора PR открой его в браузере или, зная номер, выполни:

```powershell
python -m orchestrator.runner review 2
```

Номер 2 здесь пример; подставь фактический номер. CLI отображает комментарии в формате AI_DEV_LAB_REVIEW_V1 для текущего head SHA, но ничего не применяет и не объединяет. Для просмотра только доверенного автора укажи --review-author LOGIN; без него вывод информационный, не доверенный для автоматических действий.

В пилоте поддержаны исправления по тестам и отдельная команда применения точного патча архитектора (ниже); полностью автоматическая общая очередь не реализована. Владелец решает merge вручную после зелёной CI.

## Применение точного патча архитектора (без локального LLM)

После получения отдельного комментария AI_DEV_LAB_PATCH_V1:

```bash
git pull --ff-only
python -m orchestrator.patch 5 --comment-id 123456 --review-author nigdanil --publish
```

Номер PR, ID комментария и login здесь примеры; используй фактические данные из GitHub.
Запускай из чистого и актуального main, с запущенным Docker Desktop и собранным sandbox-образом.
Сервер llama.cpp для этой операции не требуется. Без `--publish` выполняются только проверки, а staged worktree остаётся в локальном каталоге запуска для инспекции.
При ошибке или устаревшем SHA ничего не пушится. Не удаляй worktree до сохранения нужных логов.

## Кофейня

Для запуска готового приложения из main локальная модель не нужна. См. [coffee/README.md](../coffee/README.md). Для обновления уже созданной доски см. [COFFEE_PROJECTS.md](COFFEE_PROJECTS.md).
