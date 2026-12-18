"""Stage 1 independent HTTP/DB contract; run against the Compose stack."""
import json
import subprocess
import time
import urllib.request

BASE = "http://127.0.0.1:8082"
for attempt in range(60):
    try:
        with urllib.request.urlopen(BASE + "/api/healthz", timeout=3) as response:
            assert response.status == 200
            assert json.load(response) == {"status": "ok"}
        break
    except (OSError, ValueError):
        if attempt == 59:
            raise
        time.sleep(2)

def sql(query):
    return subprocess.check_output(
        ["docker", "compose", "-f", "coffee/compose.yaml", "exec", "-T",
         "db", "psql", "-U", "coffee", "-d", "coffee", "-Atc", query],
        text=True,
    ).strip()

assert sql("SELECT count(*) FROM products") == "6"
assert sql("SELECT count(*) FROM schema_migrations WHERE name='001_catalog.sql'") == "1"
print("PASS: DB connection, migration, seed and HTTP health")
