"""Optional local acceptance test: ECG_TEST_URL, ECG_BROWSER_CHANNEL, ECG_SCREEN_DIR."""

import os
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

base = os.getenv("ECG_TEST_URL") or os.getenv("PULSE_TEST_URL", "http://127.0.0.1:5173")
screens = os.getenv("ECG_SCREEN_DIR") or os.getenv("PULSE_SCREEN_DIR")


def verify(page, width):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))

    def layout(name):
        assert page.evaluate(
            "document.documentElement.scrollWidth <= window.innerWidth"
        ), name
        if screens:
            Path(screens).mkdir(parents=True, exist_ok=True)
            page.screenshot(
                path=str(Path(screens) / f"{name}-{width}.png"), full_page=True
            )

    page.goto(base + "/?market=CN", wait_until="domcontentloaded")
    expect(page.locator(".spark polyline")).to_be_visible(timeout=30000)
    expect(page.locator(".rank").first).to_be_visible(timeout=30000)
    layout("overview")
    page.locator(".rank").first.click()
    expect(page.locator(".price-hero h1")).to_be_visible(timeout=25000)
    page.go_back()
    page.goto(base + "/markets?market=HK&sort=gainers&page=2")
    expect(page.locator("tbody tr").first).to_be_visible(timeout=25000)
    layout("markets")
    page.locator("tbody tr a").first.click()
    page.go_back()
    assert "page=2" in page.url
    page.goto(base + "/markets")
    field = page.get_by_role("combobox", name="搜索全部市场")
    field.fill("贵州茅苔")
    expect(page.get_by_role("option").first).to_contain_text("贵州茅台")
    field.press("Enter")
    expect(page.locator(".quote-symbol")).to_have_text("SH600519", timeout=25000)
    page.get_by_role("button", name="1M", exact=True).click()
    chart = page.locator(".stock-chart__canvas")
    expect(page.locator(".stock-chart__readout time")).to_be_visible(timeout=25000)
    chart.hover(position={"x": 90, "y": 100})
    expect(page.locator(".stock-chart__readout dd").first).to_be_visible()
    page.get_by_role("button", name="加入自选", exact=False).click()
    page.reload()
    expect(page.get_by_role("button", name="已加自选", exact=False)).to_be_visible()
    layout("stock")
    page.goto(base + "/news")
    headline = page.locator(".stories a").first
    expect(headline).to_be_visible(timeout=30000)
    assert urlsplit(headline.get_attribute("href")).scheme in ("https", "http")
    with page.expect_popup() as event:
        headline.click()
    article = event.value
    article.wait_for_load_state("commit")
    print("article", article.url)
    article.close()
    layout("news")
    if width == 1440:
        page.clock.install()
        page.goto(base + "/stocks/US/MSFT")
        expect(page.locator(".quote-symbol")).to_have_text("MSFT", timeout=25000)
        quote_path = "**/stocks/MSFT/quote*"
        page.route(quote_path, lambda route: route.abort("internetdisconnected"))
        page.clock.fast_forward(181000)
        retry = page.get_by_role("button", name="重试", exact=True).first
        expect(retry).to_be_visible()
        expect(page.locator(".quote-symbol")).to_have_text("MSFT")
        page.unroute(quote_path)
        retry.click()
        expect(retry).not_to_be_visible(timeout=25000)
        print("automatic quote refresh, offline indication and recovery OK")
    assert not errors, errors
    print(
        width,
        "px, four pages, overflow, search, stock, chart, watchlist, news, back navigation OK",
    )


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel=os.getenv("ECG_BROWSER_CHANNEL") or os.getenv("PULSE_BROWSER_CHANNEL", "msedge"), headless=True
        )
        for width in (1440, 390):
            page = browser.new_page(viewport={"width": width, "height": 900})
            verify(page, width)
            page.context.close()
        browser.close()
