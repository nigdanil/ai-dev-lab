# Coffee Lab — «Тёплый глоток»

Учебная кофейня с демонстрационными товарами, без реальных платежей.
Отдельный модуль не меняет пилот DEV-001. На первом этапе доступен API healthcheck и PostgreSQL.

```bash
docker compose -f coffee/compose.yaml up -d --build
curl http://127.0.0.1:8082/api/healthz
python coffee/tests/smoke.py
docker compose -f coffee/compose.yaml down
```

База не публикуется наружу. Пароль по умолчанию предназначен исключительно для локального демо.
В дальнейшем frontend будет доступен на том же loopback-порту. Не размещать в интернете без TLS и отдельной конфигурации.

План: Issues #7–#12; инфраструктура автоматизации #13.
