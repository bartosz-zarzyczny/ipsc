"""
Testy stron w przeglądarce (PLAN.md P1). Wymagają pakietu playwright oraz
przeglądarki Edge albo Chromium i dostępu do CDN; bez nich są pomijane.
"""
import csv
import threading

import pytest
from cab_builder import build_cab, winmss_files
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
    # Strona logowania nie ma skryptów
    if not page.evaluate("!document.querySelector('script[src]') || typeof bootstrap !== 'undefined' || typeof html2pdf !== 'undefined'"):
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
        _open(page, f"{server}/klasyczny?{query}")
        page.wait_for_selector("#overall-body tr")
        assert page.eval_on_selector_all(
            "#f-div-options input", "els => els.map(e => e.value).sort()"
        ) == sorted([XSS, quoted])
        page.wait_for_timeout(300)
        assert page.evaluate("window.__xss") is None
    assert page.errors == []


# --- P1.6 / P1.10 -----------------------------------------------------------

def _log_in(page, server):
    db.add_user("przegladarka", "haslo-testowe")
    _open(page, f"{server}/admin/login")
    page.fill("input[name=username]", "przegladarka")
    page.fill("input[name=password]", "haslo-testowe")
    page.click("button[type=submit]")
    page.wait_for_url(f"{server}/admin")


def test_delete_confirmation_survives_quotes_and_messages_show(server, page):
    from app import limiter
    limiter.reset()
    name = "Men's \\ \"Cup\""
    db.add_ranking(name, [])
    db.add_user(name, "haslo-testowe")
    _log_in(page, server)

    questions = []
    page.on("dialog", lambda d: (questions.append(d.message), d.dismiss()))
    for tab in ("rankings", "users"):
        _open(page, f"{server}/admin?tab={tab}")
        row = page.locator(f"#{tab} tbody tr", has_text=name)
        row.locator("button[title=\"Usuń\"]").click()
    assert len(questions) == 2 and all(name in q for q in questions)

    page.click("#rankings-tab")
    page.fill("#rankings input[name=name]", "Nowa liga")
    page.click("#rankings button[type=submit]:has-text(\"Dodaj ranking\")")
    page.wait_for_selector(".alert-success:has-text(\"Ranking dodany\")")
    page.wait_for_selector("#rankings.active")
    assert page.errors == []


# --- P1.11 ------------------------------------------------------------------

def _download_csv(page):
    with page.expect_download() as info:
        page.evaluate("downloadCSV()")
    with open(info.value.path(), encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def _download_csv_button(page, selector):
    with page.expect_download() as info:
        page.click(selector)
    with open(info.value.path(), encoding="utf-8-sig", newline="") as f:
        return list(csv.reader(f))


def test_csv_export_neutralises_formulas(server, page):
    formulas = ["=HYPERLINK(\"http://example.com\")", "+1+1", "-2+3", "@SUM(A1)"]
    match_id = _save_match(
        [_competitor(i, name, name) for i, name in enumerate(formulas, 1)]
    )
    ranking_id = db.add_ranking("Liga", [match_id])

    for query in (f"match={match_id}", f"ranking={ranking_id}"):
        _open(page, f"{server}/klasyczny?{query}")
        page.wait_for_selector("#overall-body tr")
        header, *rows = _download_csv(page)
        for column in ("Zawodnik", "Dywizja"):
            values = sorted(row[header.index(column)] for row in rows)
            assert values == sorted("'" + name for name in formulas)


# --- P1.12 ------------------------------------------------------------------

def test_pages_work_under_csp(server, page):
    from app import limiter
    limiter.reset()
    match_id = _save_match([_competitor(1, "Kowalski Jan", "Open")])
    ranking_id = db.add_ranking("Liga", [match_id])

    for query in (f"match={match_id}", f"ranking={ranking_id}"):
        _open(page, f"{server}/klasyczny?{query}")
        page.wait_for_selector("#overall-body tr")
        page.evaluate("document.fonts.load('16px bootstrap-icons')")
        with page.expect_download() as download:
            page.click("button[data-action='download-pdf']")
        with open(download.value.path(), "rb") as f:
            assert f.read(5) == b"%PDF-"

    _log_in(page, server)
    page.click("#competitors-tab")
    page.select_option("#competitorsMatchSelect", str(match_id))
    page.wait_for_selector("#competitorsList input")
    page.click("#divisions-tab")
    page.select_option("#divisionsMatchSelect", str(match_id))
    page.wait_for_selector("#divisionsMappingList tr")
    page.click("#standard-divisions-tab")
    page.wait_for_selector("#standardDivisionsTable button")
    assert page.errors == []


# --- P0.5 -------------------------------------------------------------------

def test_admin_can_link_competitors_and_undo(server, page):
    from app import limiter
    limiter.reset()
    first = _save_match([_competitor(1, "Kowalski Jan", "Open")], name=XSS)
    second = _save_match([_competitor(1, XSS, "Open")], name="Drugie")
    ranking_id = db.add_ranking("Liga", [first, second])
    _log_in(page, server)
    _open(page, f"{server}/admin?tab=rankings")

    page.select_option("#identityRanking", str(ranking_id))
    page.wait_for_selector("#identityRows tr >> nth=1")
    for box in page.locator(".identity-entry").all():
        box.check()
    page.click("#identitySave")
    page.wait_for_selector("#identityRows .identity-undo")
    assert page.locator("#identityRows tr").count() == 1
    assert len(db.get_ranking_identities(ranking_id)) == 2

    page.click("#identityRows .identity-undo")
    page.wait_for_selector("#identityRows tr >> nth=1")
    assert db.get_ranking_identities(ranking_id) == {}
    assert page.evaluate("window.__xss") is None
    assert page.errors == []


# --- Nowa strona z wynikami -------------------------------------------------

def test_new_page_escapes_hostile_names_and_neutralises_formulas(server, page):
    formula = "=HYPERLINK(\"http://example.com\")"
    match_id = _save_match(
        [_competitor(1, XSS, XSS), _competitor(2, formula, formula)], name=XSS
    )
    ranking_id = db.add_ranking(XSS, [match_id])

    for query in (f"match={match_id}&div=*", f"ranking={ranking_id}&div=*"):
        _open(page, f"{server}/?{query}")
        page.wait_for_selector("#table tbody tr")
        page.locator("#table tbody tr.pick td.name").first.click()
        page.wait_for_selector("#chart circle")
        header, *rows = _download_csv_button(page, "#csv")
        assert "'" + formula in [row[header.index("Zawodnik")] for row in rows]
        assert page.evaluate("window.__xss") is None
    page.click("#back")
    page.wait_for_selector("#home-list button")
    assert page.errors == []


def test_new_ranking_marks_dropped_results_and_compares_three(server, page):
    matches = []
    for number, points in enumerate((50.0, 40.0, 30.0), start=1):
        competitors = [_competitor(1, "Lider Jan", "Open")]
        competitors += [
            _competitor(i, f"Zawodnik {i}", "Open", total_points_in_division=points)
            for i in (2, 3, 4)
        ]
        matches.append(_save_match(competitors, name=f"Mecz {number}"))
    ranking_id = db.add_ranking("Liga", matches, top_matches_count=2)

    _open(page, f"{server}/?ranking={ranking_id}")
    page.wait_for_selector("#table tbody tr")
    row = page.locator("#table tbody tr", has_text="Zawodnik 2")
    assert row.locator("td.out").all_inner_texts() == ["60.0"]
    assert row.locator("td.sum").inner_text() == "180.0"

    for row_number in range(4):
        page.locator("#table tbody tr td.name").nth(row_number).click()
    assert page.locator("#legend button").count() == 3
    page.locator("#legend button").first.click()
    assert page.locator("#chart path").count() == 2
    assert page.errors == []


def test_new_match_view_shows_stages_and_exports_pdf(server, page):
    match_id = _save_match([_competitor(1, "Kowalski Jan", "Open")])

    _open(page, f"{server}/?match={match_id}")
    page.click("[data-expand]")
    page.wait_for_selector("tr.detail table")
    page.click("[data-mode=stages]")
    page.wait_for_selector("#stages button")
    assert "view=stages" in page.url
    with page.expect_download() as download:
        page.click("#pdf")
    with open(download.value.path(), "rb") as f:
        assert f.read(5) == b"%PDF-"
    assert page.errors == []


# --- Nazwy zawodów w kolumnach i import w 3 krokach --------------------------

def test_ranking_columns_show_match_names(server, page):
    name = "Bardzo długa nazwa zawodów, która nie mieści się w trzech liniach nagłówka tabeli"
    match_id = _save_match([_competitor(1, "Kowalski Jan", "Open")], name=name)
    ranking_id = db.add_ranking("Liga", [match_id])

    _open(page, f"{server}/?ranking={ranking_id}")
    header = page.locator("#table th.match")
    header.wait_for()

    assert header.get_attribute("title") == name
    assert header.inner_text().startswith("Bardzo długa")
    assert header.bounding_box()["width"] <= 140
    assert page.errors == []


def test_import_wizard_goes_through_three_steps(server, page, tmp_path):
    from app import limiter
    limiter.reset()
    db.add_ranking("Liga", [])
    cab = tmp_path / "zawody.cab"
    cab.write_bytes(build_cab(winmss_files()))
    _log_in(page, server)
    _open(page, f"{server}/admin")
    step = lambda: page.get_attribute("#uploadForm", "data-current")

    assert step() == "1" and not page.is_visible("#uploadResults")
    page.set_input_files("#uploadFile", str(cab))
    page.select_option("#uploadRanking", label="Liga")
    page.click("#uploadForm button:has-text('Dalej'):visible")
    page.locator("#uploadNext:enabled").click()
    assert step() == "3" and "Testowe zawody L2" in page.inner_text("#uploadSummary")
    page.click("#uploadConfirm")
    page.wait_for_selector(".alert:has-text('zaimportowane')")

    assert [m["name"] for m in db.list_matches()] == ["Testowe zawody L2"]
    assert page.errors == []
