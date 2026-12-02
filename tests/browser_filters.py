"""Browser checks for page-scoped searches, stars and source-reported news metrics."""
import os

from playwright.sync_api import expect, sync_playwright

BASE = os.getenv("ECG_TEST_URL") or os.getenv("PULSE_TEST_URL", "http://127.0.0.1:5173")


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 900})
    page.set_default_timeout(25000)
    expect.set_options(timeout=15000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    def visit(path):
        page.goto(BASE + path, wait_until="domcontentloaded")

    def fits():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    try:
        for code in ["SZ000725", "AAPL", "00700.HK", "00002.HK", "MSFT", "SZ300750"]:
            visit("/markets?q=" + code)
            row = page.locator("tbody tr").filter(has=page.get_by_text(code, exact=True)).first
            row.get_by_role("button", name="加入自选", exact=False).click()
            expect(row.get_by_role("button")).to_have_attribute("aria-pressed", "true")

        visit("/")
        expect(page.locator(".watch .quote-line")).to_have_count(5)
        expect(page.locator(".watch .quote-line").first).to_contain_text("SZ300750")
        expect(page.locator(".watch")).to_contain_text("最新价")
        expect(page.locator(".index-feature .quote-line")).to_have_count(3)
        fits()
        page.get_by_role("link", name="查看全部 6 只").click()
        expect(page.locator("tbody tr")).to_have_count(6)
        fits()
        field = page.get_by_role("combobox", name="搜索我的自选")
        field.fill("腾讯")
        expect(page.locator("#matches [role=option]").first).to_contain_text("00700.HK")
        field.fill("NVDA")
        expect(page.locator("#matches")).to_contain_text("当前范围内没有匹配结果")
        field.press("Escape")
        page.get_by_role("button", name="港股", exact=True).click()
        expect(page.locator("tbody tr")).to_have_count(2)
        page.get_by_label("排序").select_option("gainers")
        trigger = page.get_by_role("button", name="移出自选 腾讯控股", exact=True)
        trigger.click()
        confirm = page.get_by_role("alertdialog", name="确定要取消自选吗？")
        expect(confirm).to_contain_text("00700.HK")
        keep = confirm.get_by_role("button", name="保留自选")
        remove = confirm.get_by_role("button", name="移出自选")
        expect(keep).to_be_focused()
        bounds = confirm.bounding_box()
        assert abs(bounds["x"] + bounds["width"] / 2 - width / 2) < 12
        assert abs(bounds["y"] + bounds["height"] / 2 - 450) < 2
        assert remove.bounding_box()["height"] >= 44
        keep.press("Shift+Tab")
        expect(remove).to_be_focused()
        remove.press("Tab")
        expect(keep).to_be_focused()
        keep.press("Escape")
        expect(trigger).to_be_focused()
        trigger.click()
        keep.click()
        expect(page.locator("tbody tr")).to_have_count(2)
        page.get_by_role("button", name="重点收藏 腾讯控股").click()
        trigger.click()
        expect(confirm).to_contain_text("也会取消这只股票的重点收藏")
        remove.click()
        expect(page.locator("tbody tr")).to_have_count(1)
        page.reload()
        expect(page.locator("tbody tr")).to_have_count(1)
        visit("/markets?market=HK&saved=1&q=腾讯")
        expect(page.get_by_text("当前港股自选范围内没有匹配结果。", exact=False)).to_be_visible()
        visit("/markets?q=腾讯")
        expect(page.locator("tbody tr").first).to_contain_text("00700.HK")
        expect(page.locator("tbody tr button").first).to_have_attribute("aria-pressed", "false")
        page.get_by_role("button", name="A 股", exact=True).click()
        page.get_by_role("link", name="搜索全部市场").click()
        expect(page.locator("tbody tr").first).to_contain_text("00700.HK")
        visit("/")
        expect(page.get_by_role("link",name="查看全部 5 只")).to_be_visible()
        page.get_by_role("button",name="港股",exact=True).click()
        expect(page.get_by_role("heading",name="港股行情榜")).to_be_visible()
        expect(page.get_by_role("link",name="完整榜单")).to_have_attribute("href","/markets?market=HK&sort=gainers")
        visit("/news")
        expect(page.locator(".stories li").first).to_be_visible(timeout=30000)
        fits()
        for sort, source in [("views","财联社"), ("likes","Bloomberg News")]:
            page.get_by_label("排序").select_option(sort)
            expect(page.locator(".stories li").first).to_contain_text(source,timeout=30000)
        search = page.get_by_role("combobox", name="搜索财经资讯")
        search.fill("财联社")
        expect(page.locator("#matches [role=option]").first).to_contain_text("财联社")
        search.press("Enter")
        expect(page.locator(".stories li").first).to_contain_text("财联社")
        page.get_by_role("link",name="清除关键词").click()
        page.get_by_role("link",name="港股资讯").click()
        expect(page.locator(".stories li").first).to_be_visible(timeout=30000)
        expect(page.get_by_role("heading",name="财经资讯")).to_be_visible()
        # The star is independent of watchlist membership, including after reload.
        visit("/watchlist")
        page.get_by_role("button",name="重点收藏 京东方A",exact=True).click()
        page.get_by_role("button",name="★ 收藏",exact=True).click()
        expect(page.locator("tbody tr")).to_have_count(1)
        expect(page.get_by_role("combobox",name="搜索重点收藏")).to_be_visible()
        fits()
        page.reload()
        page.get_by_role("button",name="取消收藏 京东方A",exact=True).click()
        expect(page.locator("tbody tr")).to_have_count(0)
        page.get_by_role("button",name="全部",exact=True).click()
        expect(page.locator("tbody tr")).to_have_count(5)

        for symbol in ("SZ000725","SZ300750","SZ000725"):
            visit("/markets?q="+symbol)
            page.locator("tbody tr a").first.click()
            page.wait_for_function("s=>JSON.parse(localStorage.getItem('ecg.history')||'[]').at(-1)?.symbol===s",arg=symbol,timeout=45000)
        page.get_by_role("link",name="浏览足迹").click()
        expect(page.locator("tbody tr")).to_have_count(2)
        expect(page.locator("tbody tr").first).to_contain_text("SZ000725")
        page.get_by_label("排序").select_option("earliest")
        expect(page.locator("tbody tr").first).to_contain_text("SZ300750")
        fits()

        visit("/markets")
        pager=page.get_by_role("navigation",name="分页")
        pager.get_by_label("目标页码").fill("3.5")
        pager.get_by_role("button",name="跳转").click()
        expect(pager.get_by_role("alert")).to_be_visible()
        pager.get_by_label("目标页码").fill("12")
        pager.get_by_label("目标页码").press("Enter")
        expect(pager.locator("[aria-current=page]")).to_have_text("12")
        page.reload()
        expect(pager.locator("[aria-current=page]")).to_have_text("12")
        pager.get_by_role("link",name="11",exact=True).click()
        expect(pager.locator("[aria-current=page]")).to_have_text("11")
        page.go_back()
        expect(pager.locator("[aria-current=page]")).to_have_text("12")
        pager.locator("a").last.scroll_into_view_if_needed()
        assert abs(page.locator(".app-header").bounding_box()["y"]) < 1
        fits()
        last=int(pager.locator(".page-number a").last.inner_text())
        pager.get_by_label("目标页码").fill(str(last))
        pager.get_by_label("目标页码").press("Enter")
        expect(pager.get_by_text("下一页",exact=True)).to_have_attribute("aria-disabled","true")
        visit("/news?q=年龄")
        expect(page.locator(".stories")).to_contain_text("年仅37岁")
        visit("/news?q=37岁")
        expect(page.locator(".stories").first).to_contain_text("年仅37岁")
        visit("/news?market=HK&q=2663")
        expect(page.locator(".stories")).to_contain_text("应力控股")
        assert not errors, errors
        print(width, "px: overview, six favorites, scope, star persistence, news sorts and category OK")
    finally:
        page.context.close()


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.getenv("ECG_BROWSER_CHANNEL") or os.getenv("PULSE_BROWSER_CHANNEL", "msedge"), headless=True)
        for width in (1440, 390):
            check(browser, width)
        browser.close()
