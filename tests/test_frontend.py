"""
Testy stron w przeglądarce (PLAN.md P1). Wymagają pakietu playwright oraz
przeglądarki Edge albo Chromium i dostępu do CDN; bez nich są pomijane.
"""
import threading

import pytest
from werkzeug.serving import make_server

import database as db

sync_api = pytest.importorskip("playwright.sync_api")

XSS = '"><img src=x onerror="window.__xss=1">'


@pytest.fixture()
def server(app):
    srv = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()
    thread.join()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as p:
        for options in ({"channel": "msedge"}, {}):
            try:
                instance = p.chromium.launch(**options)
                break
            except sync_api.Error:
                continue
        else:
            pytest.skip("brak przeglądarki Edge/Chromium")
        yield instance
        instance.close()


@pytest.fixture()
def page(browser):
    context = browser.new_context(accept_downloads=True)
    tab = context.new_page()
    tab.errors = []
    tab.on("pageerror", lambda error: tab.errors.append(str(error)))
    tab.on("console", lambda m: m.type == "error"
           and not m.location.get("url", "").endswith("/favicon.ico")
           and tab.errors.append(m.text))
    yield tab
    context.close()


def _open(page, url):
    page.goto(url, wait_until="load")
    if not page.evaluate("typeof bootstrap !== 'undefined'"):
        if any("integrity" in error for error in page.errors):
            pytest.fail(f"zasób z CDN odrzucony przez SRI: {page.errors}")
        pytest.skip("brak dostępu do CDN")


def _competitor(comp_id, name, division, **extra):
    return {
        "comp_id": comp_id, "name": name, "firstname": "", "lastname": name,
        "division": division, "category": "Senior", "female": False, "squad": "1",
        "rank": comp_id, "is_disq": False, "total_points": 50.0,
        "total_points_overall": 50.0, "total_points_in_division": 50.0,
        "total_time": 10.0, "overall_hf": 5.0, "pct": 100.0,
        "stage_scores": [{"pts": 50.0, "time": 10.0, "hf": 5.0, "A": 10, "B": 0,
                          "C": 0, "D": 0, "M": 0, "PE": 0, "NS": 0, "disq": False}],
        **extra,
    }


def _save_match(competitors, name="Zawody"):
    divisions = {c["division"] for c in competitors}
    return db.save_match({
        "match": {"name": name, "date": "2026-01-01", "level": 1},
        "stages": [{"id": "1", "name": XSS, "max_points": 50,
                    "max_hf_by_div": {d: 5.0 for d in divisions}}],
        "competitors": competitors,
    })


# --- P1.1 -------------------------------------------------------------------

def test_hostile_names_do_not_execute(server, page):
    quoted = "Open's \"best\""
    match_id = _save_match(
        [_competitor(1, XSS, XSS), _competitor(2, XSS, quoted)], name=XSS
    )
    ranking_id = db.add_ranking(XSS, [match_id])

    for query in (f"match={match_id}", f"ranking={ranking_id}"):
        _open(page, f"{server}/?{query}")
        page.wait_for_selector("#overall-body tr")
        assert page.eval_on_selector_all(
            "#f-div-options input", "els => els.map(e => e.value).sort()"
        ) == sorted([XSS, quoted])
        page.wait_for_timeout(300)
        assert page.evaluate("window.__xss") is None
    assert page.errors == []
