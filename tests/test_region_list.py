"""Lista zawodników regionu: odczyt strony, ustawienia i oznaczanie w panelu."""
import json

import pytest

import database as db
import region_list

# Układ jak na ipsc-pl.org/zawodnicy (osoby zmyślone)
PAGE = """<html><body><table>
<thead><tr><th>Lp.</th><th>Nazwisko i imię</th><th>Alias</th><th>Klub</th><th>Nr licencji</th></tr></thead>
<tbody>
<tr><td>1</td><td><span>Zieliński</span> <!-- -->Łukasz</td><td>-</td><td>Klub</td><td>1</td></tr>
<tr><td>2</td><td><span>Nowak</span> <!-- -->Anna Maria</td><td></td><td></td><td></td></tr>
</tbody></table></body></html>"""


@pytest.fixture()
def enabled(app, monkeypatch):
    region_list.save_config(region_list.DEFAULT_URL, True)
    monkeypatch.setattr(region_list, "_download", lambda url: PAGE)


def _match():
    competitors = [
        {"comp_id": i, "name": f"{last} {first}", "firstname": first, "lastname": last,
         "division": "Open", "category": ""}
        for i, (last, first) in enumerate([("Zielinski", "Lukasz"), ("Obcy", "Jan")], start=1)
    ]
    return db.save_match({"match": {"name": "M", "date": "2026-01-01", "level": 1},
                          "stages": [], "competitors": competitors})


def test_parses_combined_and_separate_name_columns():
    assert region_list.parse_names(PAGE) == ["Zieliński Łukasz", "Nowak Anna Maria"]
    separate = ("<table><tr><th>Nazwisko</th><th>Imię</th></tr>"
                "<tr><td>Lis</td><td>Ewa</td></tr></table>")
    assert region_list.parse_names(separate) == ["Lis Ewa"]
    assert region_list.parse_names("<p>Jan Kowalski</p><table><tr><th>Klub</th></tr></table>") == []


@pytest.mark.parametrize("stored,expected", [
    (None, region_list.DEFAULT_URL),
    ("https://ipsc-pl.org/region-polska/lista-zawodnikow-2026", region_list.DEFAULT_URL),
    ("https://example.org/lista", "https://example.org/lista"),
])
def test_old_address_is_replaced(app, stored, expected):
    with open(region_list.CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump({"region_list_url": stored}, f)

    assert region_list.load_config() == {"url": expected, "enabled": True}


def test_competitors_outside_the_list_are_marked(admin_client, enabled):
    body = admin_client.get(f"/admin/api/competitors/{_match()}").get_json()

    assert [c["on_region_list"] for c in body["competitors"]] == [True, False]
    assert body["region_list"] == {"enabled": True, "count": 2, "error": None}


def test_disabled_list_is_not_fetched(admin_client, monkeypatch):
    monkeypatch.setattr(region_list, "_download", lambda url: pytest.fail("pobrano listę"))

    body = admin_client.get(f"/admin/api/competitors/{_match()}").get_json()

    assert [c["on_region_list"] for c in body["competitors"]] == [None, None]


@pytest.mark.parametrize("page", ["<p>nowy układ</p>", None])
def test_broken_list_marks_nobody(admin_client, enabled, monkeypatch, page):
    def download(url):
        if page is None:
            raise OSError("brak sieci")
        return page

    monkeypatch.setattr(region_list, "_download", download)

    body = admin_client.get(f"/admin/api/competitors/{_match()}").get_json()

    assert [c["on_region_list"] for c in body["competitors"]] == [None, None]
    assert body["region_list"]["error"]


def test_settings_form(admin_client):
    admin_client.post("/admin/config/region-list", data={
        "region_list_url": "https://example.org/l", "region_list_enabled": "1"})
    assert region_list.load_config() == {"url": "https://example.org/l", "enabled": True}

    admin_client.post("/admin/config/region-list", data={"region_list_url": "file:///etc/passwd"})
    assert region_list.load_config()["url"] == "https://example.org/l"

    admin_client.post("/admin/config/region-list", data={"region_list_url": "https://example.org/l"})
    assert region_list.load_config()["enabled"] is False


def test_settings_require_login(client):
    response = client.post("/admin/config/region-list", data={"region_list_url": "https://a.pl"})

    assert response.status_code == 302 and "/admin/login" in response.headers["Location"]
