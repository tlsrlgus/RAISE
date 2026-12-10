"""Browser checks for the static chat demo. Run directly with Playwright installed."""
from pathlib import Path
import os

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]


def run(page):
    page.goto((ROOT / "demo/index.html").as_uri())
    entry = page.locator("#message")
    last = page.locator(".reply").last

    def ask(text):
        entry.fill(text)
        entry.press("Enter")

    expect(page.locator("#thread")).to_be_empty()
    expect(page.locator(".prompt")).to_have_count(3)
    page.locator(".prompt").first.click()
    expect(last).to_contain_text("285,000원")
    expect(last).to_contain_text("115,000원")
    last.locator("[data-pc=PC001]").click()
    expect(last.locator("h3")).to_have_text("PC001 구성 분석")
    last.get_by_role("button", name="부품 구성", exact=True).click()
    expect(last).to_contain_text("MSI MAG A500DN")
    ask("그럼 파워는 그대로 써")
    expect(last).to_contain_text("Fortnite 권장 · 예산 400,000원 · 파워 유지")
    expect(last.locator("[data-pc=PC001]")).to_have_count(0)
    ask("예산을 28만원으로 낮추면?")
    expect(last).to_contain_text("현재 조건을 충족하는 시연 구성이 없어요")
    ask("예산을 5만원 더 늘려줘")
    expect(last).to_contain_text("예산 330,000원")
    ask("본체 가격이 저렴한 매물 3개 보여줘")
    expect(last.locator(".item")).to_have_count(3)
    page.locator("#new").click()
    page.locator(".prompt").nth(1).click()
    expect(last).to_contain_text("GPU 길이 조건 미충족")
    ask("같은 매물에 RTX 4060 Ti는?")
    expect(last).to_contain_text("데모 데이터가 없어요")
    page.locator("#new").click()
    ask("발로란트 추천해줘")
    expect(last).to_contain_text("얼마까지")
    ask("30만원")
    expect(last).to_contain_text("245,000원")
    ask("검증 근거 보여줘")
    expect(last.locator("[data-tab=checks]")).to_have_attribute("aria-pressed", "true")
    last.locator("summary").filter(has_text="검사 기준").click()
    expect(last.get_by_role("link", name="Riot VALORANT PC specs")).to_be_visible()
    ask("무관한 질문")
    expect(last).to_contain_text("게임 구성, 본체 가격")
    page.locator("#new").click()
    page.locator(".prompt").nth(2).click()
    expect(last).to_contain_text("VALORANT 권장 · 예산 300,000원 · 파워 유지")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("[data-open=guide]").click()
    expect(page.locator("dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("dialog")).not_to_be_visible()


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=os.environ.get("DEMO_BROWSER"))
        for viewport in ({"width": 1440, "height": 900}, {"width": 390, "height": 844}):
            page = browser.new_page(viewport=viewport)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            run(page)
            assert not errors, errors
            print(f"PASS chat demo at {viewport['width']}px")
            page.close()
        browser.close()
