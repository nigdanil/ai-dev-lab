#!/bin/bash
set -euo pipefail

cd /src
go test -timeout 60s ./...
go build -o /tmp/ai-dev-lab-service .
APP_ADDR=127.0.0.1:8080 /tmp/ai-dev-lab-service &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT

python3 - <<'PY'
import socket
import time
for _ in range(100):
    try:
        with socket.create_connection(("127.0.0.1", 8080), timeout=0.2):
            break
    except OSError:
        time.sleep(0.1)
else:
    raise SystemExit("Service did not listen within 10 seconds")
PY
python3 /checks/health_contract.py --base-url http://127.0.0.1:8080
