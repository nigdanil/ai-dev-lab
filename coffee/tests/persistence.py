"""COFFEE-06: persistence across a full container recreation, on a test stack only."""
import argparse
import json
import os
import subprocess
import time
import urllib.error
import urllib.request
import uuid

BASE = "http://127.0.0.1:8082"
COMPOSE = ["docker", "compose", "-f", "coffee/compose.yaml"]


def compose(*args):
    subprocess.run([*COMPOSE, *args], check=True, timeout=180)


def output(*args):
    return subprocess.check_output([*COMPOSE, *args], text=True, timeout=30).strip()


def request(path, method="GET", body=None, cookie=None, origin=BASE):
    headers = {"Accept": "application/json"}
    if method == "POST" and origin is not None:
        headers["Origin"] = origin
    if body is not None:
        headers["Content-Type"] = "application/json"
    if cookie:
        headers["Cookie"] = cookie
    req = urllib.request.Request(
        BASE + path, method=method, headers=headers,
        data=None if body is None else json.dumps(body).encode("utf-8"),
    )
    try:
        response = urllib.request.urlopen(req, timeout=10)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response), response.headers


def expect(status, path, **kwargs):
    actual, result, headers = request(path, **kwargs)
    assert actual == status, (path, actual, status)
    if path in ("/api/me", "/api/orders", "/api/login", "/api/register", "/api/logout"):
        assert headers.get("Cache-Control") == "no-store"
    return result, headers


def cookie_header(headers):
    raw = headers["Set-Cookie"]
    assert raw and "HttpOnly" in raw and "SameSite=Lax" in raw
    cookie = raw.split(";", 1)[0]
    assert cookie.startswith("coffee_session=") and len(cookie) > 40
    return cookie


def wait_ready():
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            status, body, _ = request("/api/healthz")
            if status == 200 and body == {"status": "ok"}:
                return
        except (OSError, ValueError):
            pass
        time.sleep(2)
    raise RuntimeError("The recreated stack did not become ready")


def migration_snapshot():
    return output("exec", "-T", "db", "psql", "-U", "coffee", "-d", "coffee",
                  "-Atc", "SELECT name, applied_at FROM schema_migrations ORDER BY name")


def container_ids():
    ids = {service: output("ps", "-q", service) for service in ("db", "api", "frontend")}
    assert all(value and "\n" not in value for value in ids.values()), "test stack must already be running"
    return ids


def register(label):
    credentials = {
        "email": "persistence-" + label + "-" + uuid.uuid4().hex + "@example.test",
        "password": "persistence-fixture-" + uuid.uuid4().hex,
    }
    user, headers = expect(201, "/api/register", method="POST", body=credentials)
    assert user["email"] == credentials["email"] and set(user) == {"id", "email"}
    return credentials, user, cookie_header(headers)


def create_order(cookie, product, quantity):
    body = {"items": [{"product_id": product["id"], "quantity": quantity}]}
    result, _ = expect(201, "/api/orders", method="POST", body=body, cookie=cookie)
    assert result["total_cents"] == product["price_cents"] * quantity
    assert result["items"] == [{
        "product_id": product["id"], "name": product["name"],
        "unit_price_cents": product["price_cents"], "quantity": quantity,
    }]
    return body, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recreate-test-stack", action="store_true", required=True,
                        help="Stop and recreate the disposable Compose project (keep its volume).")
    parser.parse_args()
    project = os.environ.get("COMPOSE_PROJECT_NAME", "")
    if not project.startswith("coffee-ci-"):
        parser.error("Use a dedicated coffee-ci-* Compose project, never the default local stack.")

    old_ids = container_ids()
    wait_ready()
    catalog, _ = expect(200, "/api/products")
    assert len(catalog) == 6
    migration_state = migration_snapshot()
    assert {line.split("|")[0] for line in migration_state.splitlines()} == {
        "001_catalog.sql", "002_auth.sql", "003_orders.sql"
    }

    first_credentials, first, first_cookie = register("first")
    _, second, second_cookie = register("second")
    _, revoked, revoked_cookie = register("revoked")
    assert len({first["id"], second["id"], revoked["id"]}) == 3
    first_body, first_order = create_order(first_cookie, catalog[0], 2)
    _, second_order = create_order(second_cookie, catalog[1], 1)
    assert first_order["id"] != second_order["id"]
    assert expect(200, "/api/orders", cookie=first_cookie)[0] == [first_order]
    assert expect(200, "/api/orders", cookie=second_cookie)[0] == [second_order]
    expect(200, "/api/logout", method="POST", cookie=revoked_cookie)
    expect(401, "/api/me", cookie=revoked_cookie)

    # Recreate all containers, including PostgreSQL, but preserve the named
    # volume. No -v, no volume deletion, no new seed or ephemeral test DB.
    compose("down")
    compose("up", "-d", "--no-build")
    wait_ready()
    new_ids = container_ids()
    assert all(new_ids[name] != old_ids[name] for name in old_ids), "containers were not recreated"

    assert expect(200, "/api/products")[0] == catalog
    assert migration_snapshot() == migration_state, "migrations unexpectedly reran"
    assert expect(200, "/api/me", cookie=first_cookie)[0] == first
    assert expect(200, "/api/me", cookie=second_cookie)[0] == second
    assert expect(200, "/api/orders", cookie=first_cookie)[0] == [first_order]
    assert expect(200, "/api/orders", cookie=second_cookie)[0] == [second_order]
    expect(401, "/api/me", cookie=revoked_cookie)
    expect(401, "/api/orders", cookie=revoked_cookie)
    expect(401, "/api/orders")
    expect(401, "/api/orders", method="POST", body=first_body)
    expect(403, "/api/orders", method="POST", body=first_body, cookie=first_cookie,
           origin="https://other.example.test")

    # Persisted password hash permits login; rotating and revoking the
    # first session must not revoke the second user's session.
    logged_in, headers = expect(200, "/api/login", method="POST",
                                body=first_credentials, cookie=first_cookie)
    fresh_cookie = cookie_header(headers)
    assert logged_in == first and fresh_cookie != first_cookie
    expect(401, "/api/me", cookie=first_cookie)
    assert expect(200, "/api/orders", cookie=fresh_cookie)[0] == [first_order]
    expect(200, "/api/logout", method="POST", cookie=fresh_cookie)
    expect(401, "/api/me", cookie=fresh_cookie)
    expect(401, "/api/orders", cookie=fresh_cookie)
    assert expect(200, "/api/orders", cookie=second_cookie)[0] == [second_order]
    expect(200, "/api/logout", method="POST", cookie=second_cookie)
    print("PASS: recreated all three containers, preserved named volume, migrations, catalog, "
          "users, orders, active and revoked sessions, rotation, CSRF and account isolation")


if __name__ == "__main__":
    main()
