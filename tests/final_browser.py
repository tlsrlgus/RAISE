"""Actual Streamlit browser check with Playwright, against a supplied local server."""
from argparse import ArgumentParser
import csv
import json
from pathlib import Path
import re
from time import monotonic

from playwright.sync_api import sync_playwright, expect

from test_testlist import LOW, NORMAL, SAVE


ROOT = Path(__file__).resolve().parents[1]
FAILURE_PROBE = "보유품 없이 발로란트 권장 50만원 견적."


def serve_fixture():
    """Only used by the test server. The app still handles tools, session and rendering."""
    from copy import deepcopy
    import app
    import streamlit as st
    from rescue_agent import ProviderError
    from test_decisions import Scripted
    from test_testlist import SCENARIOS

    decisions = {raw["intent"]["quote"]: raw for raw in SCENARIOS.values()}

    class BrowserModel(Scripted):
        def __init__(self, *_args, **_options):
            super().__init__({})

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def __call__(self, instructions, state, timeout, phase):
            if phase == "goal":
                if state["question"] == FAILURE_PROBE:
                    if not st.session_state.get("stress_quota_injected"):
                        st.session_state.stress_quota_injected = True
                        raise ProviderError("검증용 Gemini HTTP 429")
                    raw = deepcopy(SCENARIOS["save"])
                    raw["intent"]["quote"] = FAILURE_PROBE
                    raw["change_quotes"] = {"game_id": FAILURE_PROBE, "budget_krw": FAILURE_PROBE}
                    return raw
                raw = deepcopy(decisions[state["question"]])
                if state["question"] == SAVE:
                    raw["change_quotes"] = {"game_id": SAVE}
                return raw
            return super().__call__(instructions, state, timeout, phase)

    app.Gemini = BrowserModel
    app.main()


def ask(page, text):
    field = page.locator('[data-testid="stChatInput"] textarea')
    expect(field).to_be_enabled()
    field.fill(text)
    field.press("Enter")


def assert_quote(page, offers):
    quote = page.locator(".st-key-quote_page")
    expect(quote.get_by_role("heading", name="내 PC 견적서")).to_be_visible()
    cards = quote.get_by_text(re.compile("^시연 매물 번호 "))
    expect(cards).to_have_count(8)
    total = 0
    for item in cards.all():
        ref = item.inner_text().split()[-1]
        record = offers[ref]
        total += int(record["price_krw"])
        card = item.locator('xpath=ancestor::div[.//article][1]')
        expect(card.get_by_role("article")).to_have_count(1)
        expect(card).to_contain_text(record["seller"])
        expect(card).to_contain_text(record["platform"])
        expect(card).to_contain_text(f"{int(record['price_krw']):,}원")
    expect(quote.get_by_test_id("stMetricValue")).to_have_text(f"{total:,}원")
    return total


def inspect_build(page):
    panel = page.locator(".st-key-market_offers")
    recommendation = panel.get_by_role("heading", name="추천 매물")
    failed = page.get_by_role("button", name="같은 질문 다시 보내기")
    expect(recommendation.or_(failed).first).to_be_visible()
    assert recommendation.is_visible(), "Streamlit did not finish the quote. Check its API result."
    total = int(re.sub(r"\D", "", panel.get_by_test_id("stMetricValue").first.inner_text()))
    page.get_by_text("PC 구성별 비용 비교", exact=True).click()
    graph = page.locator('.st-key-market_offers .js-plotly-plot')
    expect(graph).to_be_visible()
    graph.wait_for()
    plotted = graph.evaluate("el => ({first: el.data.reduce((s,d) => s + Number(d.x[0]), 0), budget: el.layout.shapes[0].x0})")
    assert plotted["first"] == total and plotted["budget"] == 500000, plotted
    work = page.get_by_text(re.compile(r"하네스 실행 기록 · 도구 완료 [5-9]회")).last
    expect(work).to_be_visible()
    work.click()
    expect(page.locator(".st-key-workspace").get_by_text("Python의 실제 실행 및 검증 기록입니다.", exact=False)).to_be_visible()
    return total, work.inner_text()


def run(args):
    with (ROOT / "data/assembly/listings.csv").open(encoding="utf-8-sig", newline="") as src:
        offers = {x["listing_id"]: x for x in csv.DictReader(src)}
    answers = []
    expect.set_options(timeout=95_000 if args.live else 8_000)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.browser, args=["--disable-crash-reporter"])
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.set_default_timeout(95_000 if args.live else 25_000)
        errors = []
        page.on("pageerror", lambda error: errors.append(type(error).__name__))
        page.goto(args.url)
        first = monotonic()
        ask(page, NORMAL)
        total, work = inspect_build(page)
        choose = page.get_by_role("button", name="이 구성으로 견적서 만들기")
        choose.click()
        approval = page.locator(".st-key-quote_approval")
        expect(approval).to_be_visible()
        expect(page.get_by_role("button", name="내 PC 견적서", exact=True)).to_have_count(0)
        approval.get_by_role("button", name="아니요").click()
        expect(approval).to_have_count(0)
        expect(page.get_by_role("button", name="내 PC 견적서", exact=True)).to_have_count(0)
        if not args.live:
            ask(page, SAVE)
            expect(page.locator(".st-key-market_offers").get_by_test_id("stMetricValue").first).not_to_have_text(f"{total:,}원")
        choose.click()
        approval.get_by_role("button", name="예, 견적서 확정").click()
        page.get_by_role("button", name="내 PC 견적서", exact=True).click()
        saved = assert_quote(page, offers)
        if args.live:
            assert saved == total
        else:
            assert saved != total
        if args.screenshot:
            page.screenshot(path=str(args.screenshot))
        page.get_by_role("button", name="상담으로 돌아가기").click()
        page.get_by_role("button", name="새 대화").click()
        expect(page.locator(".st-key-market_offers")).to_have_count(0)
        expect(approval).to_have_count(0)
        expect(page.get_by_role("button", name="내 PC 견적서", exact=True)).to_be_visible()
        other = browser.new_context().new_page()
        other.goto(args.url)
        expect(other.locator('[data-testid="stChatInput"]')).to_be_visible()
        expect(other.get_by_role("button", name="내 PC 견적서", exact=True)).to_have_count(0)
        page.reload()
        expect(page.locator('[data-testid="stChatInput"]')).to_be_visible()
        expect(page.locator(".st-key-market_offers")).to_have_count(0)
        answers.append(dict(name="B3" if args.live else "B1", seconds=round(monotonic()-first, 2),
                            input=NORMAL, total=total, saved=saved, work=work, success=True))
        if not args.live:
            start = monotonic()
            ask(page, LOW)
            expect(page.get_by_text("현재 예산보다", exact=False).last).to_be_visible()
            apply = page.get_by_role("button", name="선택 확정 및 재계산")
            expect(apply).to_be_disabled()
            page.locator(".st-key-condition_decision_0_0").get_by_text("현재 조건 유지", exact=True).click()
            expect(apply).to_be_disabled()
            page.locator(".st-key-condition_decision_0_1").get_by_text("승인", exact=True).click()
            expect(apply).to_be_enabled()
            apply.click()
            expect(page.get_by_text("현재 예산보다", exact=False).last).to_be_visible()
            expect(apply).to_have_count(0)
            expect(page.locator(".st-key-market_offers")).to_have_count(0)
            answers.append(dict(name="B2", seconds=round(monotonic()-start, 2), input=LOW, success=True))
            page.get_by_role("button", name="새 대화").click()
            start = monotonic()
            ask(page, FAILURE_PROBE)
            expect(page.get_by_text("검증용 Gemini HTTP 429", exact=False).first).to_be_visible()
            retry = page.get_by_role("button", name="같은 질문 다시 보내기")
            expect(retry).to_be_visible()
            expect(page.locator(".st-key-market_offers")).to_have_count(0)
            retry.click()
            recommended = page.locator(".st-key-market_offers")
            expect(recommended.get_by_role("heading", name="추천 매물")).to_be_visible()
            expect(page.get_by_role("button", name="내 PC 견적서", exact=True)).to_have_count(0)
            answers.append(dict(name="B4", seconds=round(monotonic()-start, 2), input=FAILURE_PROBE, success=True))
        assert not errors, errors
        browser.close()
    args.output.write_text(json.dumps(answers, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(answers, ensure_ascii=False))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--browser", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--screenshot", type=Path)
    parser.add_argument("--live", action="store_true")
    run(parser.parse_args())

