"""Szablony importu i przypisanie dywizji z wklejonych wyników."""
import io
import json

import pytest

import database as db
from cab_builder import build_cab
from division_import import apply_assignment, build_plan, parse_results, resolve_names

STANDARD = [d["name"] for d in db.DEFAULT_DIVISIONS]

# (nazwisko, imię, DivId, punkty, czas) — zmyślone osoby
SHOOTERS = [
    ("Zieliński", "Łukasz", "1", 60, "10.00"),
    ("Nowak", "Anna", "1", 60, "20.00"),
    ("Kowal", "Piotr", "1", 60, "12.00"),
    ("Lis", "Ewa", "29", 60, "15.00"),
]


def _cab(shooters=SHOOTERS, firearm="1") -> bytes:
    def rows(items):
        body = "\n".join(f"<z:row {item}/>" for item in items)
        return f"<xml xmlns:z='#RowsetSchema'>\n{body}\n</xml>\n".encode("utf-8")

    numbered = list(enumerate(shooters, start=1))
    return build_cab({
        "THEMATCH.XML": rows([f"MatchName='Liga' MatchDt='2026-01-15' FirearmId='{firearm}'"]),
        "MEMBER.XML": rows([f"MemberId='{n}' Lastname='{s[0]}' Firstname='{s[1]}'" for n, s in numbered]),
        "ENROLLED.XML": rows([f"MemberId='{n}' CompId='{n}' DivId='{s[2]}' CatId='0'" for n, s in numbered]),
        "STAGE.XML": rows(["StageId='1' StageName='Tor 1' MaxPoints='60'"]),
        "SCORE.XML": rows([f"MemberId='{n}' StageId='1' ShootTime='{s[4]}' FinalScore='{s[3]}'"
                           for n, s in numbered]),
    })


def _pasted(rows) -> str:
    """Zaznaczona cała strona: menu, nagłówek tabeli i wiersze."""
    header = "Name\t%\tPts\tTime\t% psbl\tDiv\tClass"
    lines = ["Menu", "Wyniki\tzawodów", header]
    lines += [f"{place} - {name} 2\t100\t60\t{time}\t100\t{division}\t-"
              for place, (name, division, time) in enumerate(rows, start=1)]
    return "\r\n".join(lines)


RESULTS = _pasted([
    ("Lukasz Zielinski", "Mini Rifle", "10.00"),
    ("NOWAK Anna", "Open", "20.00"),
    ("Piotr Kowal", "Mini Rifle", "12,00"),
    ("Ewa Lis", "PC Optic", "15.00"),
])


def _upload(client, ranking_id, cab=None, **fields):
    return client.post("/admin/upload", data={
        "ranking_id": str(ranking_id),
        "file": (io.BytesIO(cab or _cab()), "a.cab"),
        **fields,
    }, content_type="multipart/form-data")


def _template_id(name):
    return next(t["id"] for t in db.list_import_templates() if t["name"] == name)


def _stored():
    data = db.get_match(db.list_matches()[0]["id"])
    return data, {c["lastname"]: c for c in data["competitors"]}


def test_parse_results_skips_menu_and_edit_counter():
    rows = parse_results("Coś\tinnego\n" + RESULTS)

    assert [r["name"] for r in rows][:2] == ["Lukasz Zielinski", "NOWAK Anna"]
    assert rows[2] == {"name": "Piotr Kowal", "division": "Mini Rifle", "time": 12.0}
    assert parse_results("tekst bez tabeli") == []


@pytest.mark.parametrize("sources,expected", [
    ({"PC Optic"}, {"PC Optic": "PCC Optics"}),
    ({"Mini Rifle Standard", "Open"}, {"Mini Rifle Standard": "Mini Rifle", "Open": "Open"}),
    ({"Mini Rifle Open", "Mini Rifle Standard"},
     {"Mini Rifle Open": "Mini Rifle Open", "Mini Rifle Standard": "Mini Rifle Standard"}),
    ({"production optics", "Nowość"}, {"production optics": "Production Optics", "Nowość": "Nowość"}),
])
def test_resolve_names(app, sources, expected):
    assert resolve_names(sources, db.get_division_aliases(), STANDARD) == expected


def test_namesakes_are_told_apart_by_time():
    data = {"match": {}, "competitors": [
        {"name": "Nowak Jan", "div_id": "1", "division": "Open", "total_time": 30.0},
        {"name": "Nowak Jan", "div_id": "2", "division": "Standard", "total_time": 40.0},
    ]}
    text = _pasted([("Jan Nowak", "Classic", "40.00"), ("Jan Nowak", "Optics", "30.00")])

    plan = build_plan(data, None, text, {}, {}, STANDARD)

    assert plan["assignment"] == ["Optics", "Classic"]


def test_split_division_gets_its_own_leader():
    data = {
        "match": {},
        "stages": [{"max_points": 100, "max_hf_by_div": {"Open": 6.0}}],
        "competitors": [
            {"division": "Open", "is_disq": False, "stage_scores": [{"hf": 6.0, "pts": 100.0, "disq": False}]},
            {"division": "Open", "is_disq": False, "stage_scores": [{"hf": 3.0, "pts": 50.0, "disq": False}]},
        ],
    }

    assert apply_assignment(data, ["Open", "Mini Rifle"]) == 1
    assert data["competitors"][1]["total_points_in_division"] == 100.0
    assert data["stages"][0]["max_hf_by_div"] == {"Open": 6.0, "Mini Rifle": 3.0}
    assert data["competitors"][1]["parser_division"] == "Open"


def test_import_with_pasted_results(admin_client):
    ranking_id = db.add_ranking("R")

    assert _upload(admin_client, ranking_id, results=RESULTS).status_code == 302

    data, by_name = _stored()
    assert {n: c["division"] for n, c in by_name.items()} == {
        "Zieliński": "Mini Rifle", "Nowak": "Open", "Kowal": "Mini Rifle", "Lis": "PCC Optics"}
    # Po rozdzieleniu DivId 1 zawodnik Open jest liderem własnej dywizji
    assert by_name["Nowak"]["total_points_in_division"] == 60
    assert data["stages"][0]["max_hf_by_div"] == {"Mini Rifle": 6.0, "Open": 3.0, "PCC Optics": 4.0}


def test_import_with_template(admin_client):
    ranking_id = db.add_ranking("R")

    _upload(admin_client, ranking_id, template_id=str(_template_id("Pistolet / PCC / Mini Rifle")))

    _, by_name = _stored()
    assert by_name["Lis"]["division"] == "PCC Optics"
    assert by_name["Nowak"]["division"] == "Open"


def test_shotgun_template_warns_but_does_not_block(admin_client):
    ranking_id = db.add_ranking("R")

    response = _upload(admin_client, ranking_id, template_id=str(_template_id("Strzelba")))

    assert response.status_code == 302
    assert len(db.list_matches()) == 1
    with admin_client.session_transaction() as sess:
        category, message = sess["_flashes"][-1]
    assert category == "warning"
    assert "strzelba" in message


def test_preview_saves_nothing(admin_client):
    response = admin_client.post("/admin/api/import/preview", data={
        "file": (io.BytesIO(_cab()), "a.cab"),
        "template_id": str(_template_id("Strzelba")),
        "results": "",
    }, content_type="multipart/form-data")

    plan = response.get_json()
    assert response.status_code == 200
    assert [d["div_id"] for d in plan["divisions"]] == ["1", "29"]
    assert all(d["choosable"] and d["source"] == "parser" for d in plan["divisions"])
    assert plan["warnings"]
    assert "assignment" not in plan
    assert db.list_matches() == []


def test_choices_are_remembered_and_saved_as_template(admin_client):
    ranking_id = db.add_ranking("R")
    choices = json.dumps({"names": {"Mini Rifle": "Mini Rifle Open"}})

    _upload(admin_client, ranking_id, results=RESULTS, choices=choices, save_template="Liga")

    assert db.get_division_aliases()["mini rifle"] == "Mini Rifle Open"
    template = db.get_import_template(_template_id("Liga"))
    assert template["firearm_id"] == 1
    assert template["divisions"] == [
        {"div_id": "1", "division": "Mini Rifle Open", "ambiguous": True},
        {"div_id": "29", "division": "PCC Optics", "ambiguous": False},
    ]


@pytest.mark.parametrize("fields", [
    {"choices": "[]"},
    {"choices": "{"},
    {"choices": '{"div_ids": {"1": 5}}'},
    {"template_id": "999"},
    {"save_template": "x" * 61},
])
def test_invalid_import_fields_save_nothing(admin_client, fields):
    _upload(admin_client, db.add_ranking("R"), **fields)

    assert db.list_matches() == []


def test_results_applied_to_saved_match(admin_client):
    _upload(admin_client, db.add_ranking("R"))
    match_id = db.list_matches()[0]["id"]
    db.set_division_mapping(match_id, "Open", 5, "#112233")
    url = f"/admin/api/matches/{match_id}/divisions"

    preview = admin_client.post(url, data={"results": RESULTS}).get_json()
    assert preview["results"]["matched"] == 4 and preview["changed"] == 0
    assert _stored()[1]["Lis"]["division"] == "Div29"

    saved = admin_client.post(url, data={"results": RESULTS, "apply": "1"}).get_json()

    assert saved["changed"] == 3
    assert _stored()[1]["Lis"]["division"] == "PCC Optics"
    # Ręczne przypisanie dotyczyło starych nazw — zostaje tylko kolor
    assert db.get_all_division_mappings(match_id) == {
        "Open": {"mapped_division_id": None, "color": "#112233"}}


def test_divisions_of_missing_match(admin_client):
    assert admin_client.post("/admin/api/matches/7/divisions", data={"apply": "1"}).status_code == 404
    assert admin_client.post("/admin/api/matches/7/divisions", data={}).status_code == 404


def test_template_editor(admin_client):
    body = {"name": "Karabin", "firearm_id": "2", "divisions": [{"div_id": "1", "division": "Karabin Open"}]}

    created = admin_client.post("/admin/api/import-templates", json=body)
    assert created.status_code == 201
    assert admin_client.post("/admin/api/import-templates", json=body).status_code == 409

    url = f"/admin/api/import-templates/{created.get_json()['id']}"
    body["divisions"] = [{"div_id": 2, "division": "Karabin Standard", "ambiguous": True}]
    assert admin_client.put(url, json=body).status_code == 200
    assert db.get_import_template(created.get_json()["id"])["divisions"] == [
        {"div_id": "2", "division": "Karabin Standard", "ambiguous": True}]

    body["divisions"] *= 2
    assert admin_client.put(url, json=body).status_code == 400
    assert admin_client.delete(url).status_code == 200
    assert admin_client.delete(url).status_code == 404
    assert admin_client.put(url, json={**body, "divisions": []}).status_code == 404


def test_alias_can_be_removed(admin_client):
    listed = admin_client.get("/admin/api/import-templates").get_json()
    assert listed["aliases"] == {"pc optic": "PCC Optics"}

    assert admin_client.delete("/admin/api/division-aliases", json={"source": "pc optic"}).status_code == 200
    assert db.get_division_aliases() == {}


@pytest.mark.parametrize("method,url", [
    ("post", "/admin/api/import/preview"),
    ("post", "/admin/api/matches/1/divisions"),
    ("get", "/admin/api/import-templates"),
    ("post", "/admin/api/import-templates"),
    ("delete", "/admin/api/import-templates/1"),
    ("delete", "/admin/api/division-aliases"),
])
def test_endpoints_require_login(client, method, url):
    response = getattr(client, method)(url, headers={"X-Requested-With": "XMLHttpRequest"})

    assert response.status_code == 401


def test_migration_adds_templates_and_pc_iron_once(app):
    db.init_db()

    assert [t["name"] for t in db.list_import_templates()] == ["Strzelba", "Pistolet / PCC / Mini Rifle"]
    assert [d["name"] for d in db.get_standard_divisions()].count("PC Iron") == 1


def test_ranking_does_not_split_pc_optic_and_pcc_optics():
    from ranking import _division_labels

    matches = [{"match": {}, "competitors": [{"division": name}]} for name in ("PC Optic", "PCC Optics")]
    label = _division_labels(matches)

    assert {label(m, m["competitors"][0]) for m in matches} == {"PCC Optics"}
