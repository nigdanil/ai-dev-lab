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

# COFFEE-02: exercise HTTP auth against the real service and PostgreSQL.
import urllib.error
import uuid

def request(path, method="GET", payload=None, cookie=None, origin=BASE):
    headers = {}
    if method == "POST" and origin is not None:
        headers["Origin"] = origin
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if cookie:
        headers["Cookie"] = cookie
    req = urllib.request.Request(BASE + path, method=method, headers=headers,
                                 data=json.dumps(payload).encode() if payload is not None else None)
    try:
        response = urllib.request.urlopen(req, timeout=10)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        return response.status, json.load(response), response.headers

def expect(status, path, **kwargs):
    actual, body, headers = request(path, **kwargs)
    assert actual == status, (path, actual, status)
    return body, headers

email = "smoke-" + uuid.uuid4().hex + "@example.test"
password = "demo-test-password-only"
data = {"email": email.upper(), "password": password}
expect(401, "/api/me")
expect(403, "/api/register", method="POST", payload=data, origin="http://foreign.test")
expect(403, "/api/register", method="POST", payload=data, origin=None)
expect(400, "/api/register", method="POST", payload={"email": email, "password":"short"})
first, headers = expect(201, "/api/register", method="POST", payload=data)
assert first["email"] == email and isinstance(first["id"], int)
assert set(first) == {"id", "email"}
set_cookie = headers["Set-Cookie"]
assert "HttpOnly" in set_cookie and "SameSite=Lax" in set_cookie and "Max-Age=43200" in set_cookie
cookie = set_cookie.split(";",1)[0]
assert cookie.startswith("coffee_session=")
assert expect(200, "/api/me", cookie=cookie)[0] == first
expect(409, "/api/register", method="POST", payload=data)
expect(401, "/api/login", method="POST", payload={"email": email, "password":"incorrect-password"})
expect(403, "/api/logout", method="POST", cookie=cookie, origin="http://foreign.test")
assert expect(200, "/api/me", cookie=cookie)[0] == first
expect(200, "/api/logout", method="POST", cookie=cookie)
expect(401, "/api/me", cookie=cookie)
logged_in, headers = expect(200, "/api/login", method="POST", payload=data)
assert logged_in == first
new_cookie = headers["Set-Cookie"].split(";",1)[0]
assert new_cookie != cookie
second_email = "smoke-" + uuid.uuid4().hex + "@example.test"
second, headers = expect(201, "/api/register", method="POST",
                         payload={"email":second_email,"password":password})
second_cookie = headers["Set-Cookie"].split(";",1)[0]
assert second["id"] != first["id"]
assert expect(200, "/api/me", cookie=second_cookie)[0] == second
assert expect(200, "/api/me", cookie=new_cookie)[0] == first
# Test only the randomly created demo accounts; no actual secrets or token values printed.
assert sql("SELECT count(*) FROM users WHERE email='"+email+"' AND password_hash <> '"+password+"'") == "1"
assert sql("SELECT count(*) FROM sessions WHERE user_id="+str(first["id"])+" AND octet_length(token_hash)=32") == "1"
sql("UPDATE sessions SET expires_at=now()-interval '1 second' WHERE user_id="+str(first["id"]))
expect(401, "/api/me", cookie=new_cookie)
expect(200, "/api/logout", method="POST", cookie=second_cookie)
print("PASS: registration, login, session cookies, expiry, logout, CSRF and user isolation")

# COFFEE-03: a public catalog, authoritative prices, category filtering,
# and exclusion of inactive products. Only test fixture data is changed.
products, _ = expect(200, "/api/products")
assert isinstance(products, list) and len(products) == 6
assert {p["slug"] for p in products} == {"espresso","cappuccino","latte","flat-white","croissant","cheesecake"}
assert all(set(p) == {"id","slug","name","category","description","price_cents"} for p in products)
assert all(isinstance(p["price_cents"], int) and p["price_cents"] > 0 for p in products)
assert len({p["id"] for p in products}) == 6
coffee, _ = expect(200, "/api/products?category=coffee")
dessert, _ = expect(200, "/api/products?category=dessert")
assert len(coffee) == 4 and all(p["category"] == "coffee" for p in coffee)
assert len(dessert) == 2 and all(p["category"] == "dessert" for p in dessert)
expect(400, "/api/products?category=invalid")
expect(400, "/api/products?category=coffee&category=dessert")
expect(400, "/api/products?category=%27")
espresso = next(p for p in products if p["slug"] == "espresso")
assert espresso["price_cents"] == 16000
try:
    sql("UPDATE products SET active=false WHERE slug='espresso'")
    remaining, _ = expect(200, "/api/products")
    assert len(remaining) == 5 and not any(p["slug"] == "espresso" for p in remaining)
finally:
    sql("UPDATE products SET active=true WHERE slug='espresso'")
print("PASS: public catalog, real DB prices, categories and inactive exclusion")

# COFFEE-04: checkout and history through same-origin HTTP, real DB
# transactions, snapshot prices, rejected requests and cross-user isolation.
first_auth, headers = expect(200, "/api/login", method="POST", payload=data)
first_order_cookie = headers["Set-Cookie"].split(";",1)[0]
second_auth, headers = expect(200, "/api/login", method="POST",
                              payload={"email": second_email, "password": password})
second_order_cookie = headers["Set-Cookie"].split(";",1)[0]
assert first_auth == first and second_auth == second
assert expect(200, "/api/orders", cookie=first_order_cookie)[0] == []
assert expect(200, "/api/orders", cookie=second_order_cookie)[0] == []
expect(401, "/api/orders")
croissant = next(p for p in products if p["slug"] == "croissant")
order_payload = {"items": [{"product_id": espresso["id"], "quantity": 2},
                           {"product_id": croissant["id"], "quantity": 1}]}

def post_order(status, payload, **kwargs):
    return expect(status, "/api/orders", method="POST", payload=payload, **kwargs)[0]

post_order(401, order_payload)
post_order(403, order_payload, cookie=first_order_cookie, origin="http://foreign.test")
post_order(403, order_payload, cookie=first_order_cookie, origin=None)
post_order(400, {"items":[]}, cookie=first_order_cookie)
post_order(400, {"items":[{"product_id":espresso["id"],"quantity":11}]}, cookie=first_order_cookie)
post_order(400, {"items":[{"product_id":espresso["id"],"quantity":0}]}, cookie=first_order_cookie)
post_order(400, {"items":[{"product_id":espresso["id"],"quantity":1},
                          {"product_id":espresso["id"],"quantity":1}]}, cookie=first_order_cookie)
post_order(400, {"items":[{"product_id":espresso["id"],"quantity":1,"unit_price_cents":1}]}, cookie=first_order_cookie)
post_order(400, dict(order_payload, user_id=second["id"]), cookie=first_order_cookie)
post_order(409, {"items":[{"product_id":espresso["id"],"quantity":1},
                          {"product_id":9223372036854775807,"quantity":1}]}, cookie=first_order_cookie)
try:
    sql("UPDATE products SET active=false WHERE slug='croissant'")
    post_order(409, order_payload, cookie=first_order_cookie)
finally:
    sql("UPDATE products SET active=true WHERE slug='croissant'")
assert expect(200, "/api/orders", cookie=first_order_cookie)[0] == []
assert sql("SELECT count(*) FROM orders WHERE user_id="+str(first["id"])) == "0"

created = post_order(201, order_payload, cookie=first_order_cookie)
assert isinstance(created["id"], int) and created["created_at"]
assert created["total_cents"] == 2*espresso["price_cents"] + croissant["price_cents"]
assert created["items"] == [
    {"product_id":espresso["id"], "name":espresso["name"], "unit_price_cents":espresso["price_cents"], "quantity":2},
    {"product_id":croissant["id"], "name":croissant["name"], "unit_price_cents":croissant["price_cents"], "quantity":1},
]
assert sql("SELECT count(*) FROM order_items WHERE order_id="+str(created["id"])) == "2"
assert sql("SELECT total_cents=sum(i.unit_price_cents::bigint*i.quantity) FROM orders o JOIN order_items i ON i.order_id=o.id WHERE o.id="+str(created["id"])+" GROUP BY o.total_cents") == "t"
assert expect(200, "/api/orders", cookie=first_order_cookie)[0] == [created]
assert expect(200, "/api/orders", cookie=second_order_cookie)[0] == []
# History retains the original item prices after the catalog price changes.
try:
    sql("UPDATE products SET price_cents=price_cents+100 WHERE slug='espresso'")
    assert expect(200, "/api/orders", cookie=first_order_cookie)[0] == [created]
    another = post_order(201, {"items":[{"product_id":espresso["id"],"quantity":1}]}, cookie=second_order_cookie)
    assert another["total_cents"] == espresso["price_cents"] + 100
finally:
    sql("UPDATE products SET price_cents="+str(espresso["price_cents"])+" WHERE slug='espresso'")
assert expect(200, "/api/orders", cookie=first_order_cookie)[0] == [created]
assert expect(200, "/api/orders", cookie=second_order_cookie)[0] == [another]
expect(200, "/api/logout", method="POST", cookie=first_order_cookie)
expect(401, "/api/orders", cookie=first_order_cookie)
post_order(401, order_payload, cookie=first_order_cookie)
expect(200, "/api/logout", method="POST", cookie=second_order_cookie)
print("PASS: authenticated transactional checkout, stored prices, limits, rejection and order isolation")

# COFFEE-05: only the storefront publishes a port, and it serves its
# compiled local assets while API operations above use the same origin.
import re
with urllib.request.urlopen(BASE + "/", timeout=5) as response:
    html = response.read().decode("utf-8")
    assert response.status == 200 and '<div id="root"></div>' in html
    assert "Тёплый глоток" in html
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', html)
    assert any(p.endswith(".js") for p in assets)
    assert any(p.endswith(".css") for p in assets)
for asset in assets:
    with urllib.request.urlopen(BASE + asset, timeout=5) as response:
        assert response.status == 200 and len(response.read()) > 0
config = json.loads(subprocess.check_output(
    ["docker", "compose", "-f", "coffee/compose.yaml", "config", "--format", "json"], text=True))
assert not config["services"]["api"].get("ports")
assert not config["services"]["db"].get("ports")
ports = config["services"]["frontend"]["ports"]
assert len(ports) == 1 and ports[0]["host_ip"] == "127.0.0.1"
assert str(ports[0]["published"]) == "8082" and ports[0]["target"] == 80
print("PASS: compiled local frontend, security headers, single loopback port and same-origin API")

# COFFEE-06: readiness order and named storage are part of the one-command contract.
assert config["services"]["api"]["depends_on"]["db"]["condition"] == "service_healthy"
assert config["services"]["frontend"]["depends_on"]["api"]["condition"] == "service_healthy"
assert config["services"]["api"]["healthcheck"]["test"][-1] == "http://127.0.0.1:8080/api/healthz"
assert config["services"]["frontend"]["healthcheck"]["test"][-1] == "http://127.0.0.1/api/healthz"
assert any(v.get("type") == "volume" and v.get("source") == "coffee-data"
           and v.get("target") == "/var/lib/postgresql/data"
           for v in config["services"]["db"]["volumes"])
assert "coffee-data" in config["volumes"]
print("PASS: Compose startup readiness and durable PostgreSQL volume")
