"""Independent real-browser test of the user-visible storefront."""
import json
import time
import urllib.request
import uuid
from playwright.sync_api import sync_playwright, expect

BASE = "http://127.0.0.1:8082"
for attempt in range(60):
    try:
        with urllib.request.urlopen(BASE + "/api/healthz", timeout=3) as response:
            assert json.load(response) == {"status": "ok"}
        break
    except (OSError, ValueError):
        if attempt == 59:
            raise
        time.sleep(2)

password = "browser-fixture-password"
first_email = "browser-" + uuid.uuid4().hex + "@example.test"
second_email = "browser-" + uuid.uuid4().hex + "@example.test"

def register(page, email):
    page.get_by_role("button", name="Регистрация", exact=True).click()
    page.get_by_label("Email", exact=True).fill(email)
    page.get_by_label("Пароль", exact=True).fill(password)
    page.get_by_role("button", name="Создать аккаунт", exact=True).click()
    expect(page.get_by_text(email, exact=True)).to_be_visible()

with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    external = []
    errors = []
    def track(page):
        page.on("request", lambda r: external.append(r.url) if not r.url.startswith(BASE + "/") else None)
        page.on("pageerror", lambda e: errors.append(str(e)))

    first = browser.new_context(viewport={"width": 1440, "height": 1000})
    page = first.new_page()
    track(page)
    page.goto(BASE + "/")
    expect(page.get_by_role("heading", name="Наше меню")).to_be_visible()
    expect(page.locator(".product")).to_have_count(6)
    page.get_by_role("button", name="Десерты", exact=True).click()
    expect(page.locator(".product")).to_have_count(2)
    page.get_by_role("button", name="Добавить Круассан", exact=True).click()
    page.get_by_role("button", name="Кофе", exact=True).click()
    expect(page.locator(".product")).to_have_count(4)
    page.get_by_role("button", name="Добавить Эспрессо", exact=True).click()
    page.get_by_role("button", name="Увеличить Эспрессо", exact=True).click()
    page.get_by_role("button", name="Уменьшить Эспрессо", exact=True).click()
    page.get_by_role("button", name="Увеличить Эспрессо", exact=True).click()
    expect(page.locator("#cart .cart-list > li")).to_have_count(2)
    expect(page.locator("#cart .total strong")).to_contain_text("530")
    expect(page.get_by_role("link", name="Войти для заказа")).to_be_visible()
    register(page, first_email)
    expect(page.get_by_text("У вас пока нет заказов.")).to_be_visible()
    page.get_by_role("button", name="Оформить заказ", exact=True).click()
    expect(page.locator("#cart .success")).to_contain_text("оформлен")
    expect(page.locator("#cart .success")).to_contain_text("530")
    expect(page.locator("#history .history-list > li")).to_have_count(1)
    expect(page.locator("#history .history-list")).to_contain_text("Эспрессо × 2")
    expect(page.locator("#history .history-list")).to_contain_text("Круассан × 1")
    assert any(c["name"] == "coffee_session" and c["httpOnly"] for c in first.cookies())
    assert "coffee_session" not in page.evaluate("document.cookie")
    page.reload()
    expect(page.get_by_text(first_email, exact=True)).to_be_visible()
    expect(page.locator("#history .history-list > li")).to_have_count(1)
    page.get_by_role("button", name="Выйти", exact=True).click()
    expect(page.locator("#history")).to_have_count(0)
    expect(page.get_by_role("button", name="Войти", exact=True)).to_be_visible()
    page.get_by_label("Email", exact=True).fill(first_email)
    page.get_by_label("Пароль", exact=True).fill(password)
    page.get_by_role("button", name="Войти", exact=True).click()
    expect(page.locator("#history .history-list > li")).to_have_count(1)

    second = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    mobile = second.new_page()
    track(mobile)
    mobile.goto(BASE + "/")
    expect(mobile.locator(".product")).to_have_count(6)
    assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    expect(mobile.get_by_role("button", name="Войти", exact=True)).to_be_visible()
    register(mobile, second_email)
    expect(mobile.get_by_text("У вас пока нет заказов.")).to_be_visible()
    expect(mobile.locator("#history .history-list > li")).to_have_count(0)
    assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    expect(page.locator("#history .history-list > li")).to_have_count(1)
    second.close()
    first.close()
    browser.close()
    assert not external, "unexpected external network requests"
    assert not errors, "browser runtime errors: " + repr(errors)
print("PASS: desktop/mobile storefront, real login/registration, cookie, cart, checkout, history and isolation")
