"""
API JSON panelu administracyjnego (/admin/api/...).
"""

from __future__ import annotations

import os
import sqlite3
import tempfile

from flask import Blueprint, current_app, request, jsonify

from database import (
    RankingNotFoundError,
    get_match,
    get_ranking,
    update_competitor_name,
    delete_competitor_from_match,
    set_division_mapping,
    get_all_division_mappings,
    copy_division_mappings,
    get_imported_divisions,
    get_standard_divisions,
    get_standard_division,
    add_standard_division,
    update_standard_division,
    delete_standard_division,
    is_valid_color,
    get_ranking_identities,
    save_ranking_identity,
    delete_ranking_identity,
    MatchNotFoundError,
    TemplateNameError,
    TemplateNotFoundError,
    reassign_divisions,
    list_import_templates,
    save_import_template,
    delete_import_template,
    get_division_aliases,
    delete_division_alias,
)
import region_list
from division_import import MAX_DIVISION_LENGTH, apply_assignment, name_key
from match_import import prepare_match
from winmss_results import CabError
from ranking import group_persons, plan_identity

from routes.common import (
    MAX_TEMPLATE_NAME_LENGTH,
    InputError,
    _import_plan,
    _remember_choices,
    _template_name_field,
    _error_response,
    _id_field,
    _json_object,
    _load_ranking_matches,
    _text_field,
    admin_required,
)

bp = Blueprint("admin_api", __name__)


# ---------------------------------------------------------------------------
# Competitors (Admin API)
# ---------------------------------------------------------------------------

@bp.route("/admin/api/competitors/<int:match_id>", methods=["GET"])
@admin_required
def admin_get_competitors(match_id):
    """Get all competitors for a match."""
    match_data = get_match(match_id)
    if match_data is None:
        return _error_response("Nie znaleziono zawodów", "not_found", 404)
    
    competitors = match_data.get("competitors", [])
    # Zwróć tylko potrzebne pola
    result = []
    for c in competitors:
        # Jeśli firstname/lastname są puste, rozbij name
        firstname = c.get("firstname", "").strip()
        lastname = c.get("lastname", "").strip()
        
        if not firstname or not lastname:
            # Rozbij name "Lastname Firstname" na części
            name = c.get("name", "").strip()
            if name and not firstname and not lastname:
                parts = name.rsplit(" ", 1)  # Rozbij na ostatnią spację
                if len(parts) == 2:
                    lastname, firstname = parts
                else:
                    lastname = parts[0]
        
        result.append({
            "comp_id": c.get("comp_id"),
            "firstname": firstname,
            "lastname": lastname,
            "name": c.get("name", ""),
            "division": c.get("division", ""),
            "category": c.get("category", ""),
        })
    return jsonify({"competitors": result, "region_list": _mark_region_list(result)})


def _mark_region_list(competitors: list[dict]) -> dict:
    """Dopisuje `on_region_list` (None = nie sprawdzono) i zwraca stan listy."""
    config = region_list.load_config()
    keys, error = None, None
    if config["enabled"]:
        try:
            keys = region_list.fetch_keys(config["url"])
        except region_list.RegionListError as exc:
            error = str(exc)
    for c in competitors:
        name = f"{c['lastname']} {c['firstname']}"
        c["on_region_list"] = None if keys is None else name_key(name) in keys
    return {"enabled": config["enabled"], "count": len(keys or ()), "error": error}


@bp.route("/admin/api/competitors/<int:match_id>", methods=["POST"])
@admin_required
def admin_update_competitor(match_id):
    """Update competitor's first name, last name, and optionally category."""
    data = _json_object()

    comp_id = data.get("comp_id")
    if not isinstance(comp_id, (int, str)) or isinstance(comp_id, bool) or comp_id == "":
        raise InputError("Pole comp_id jest wymagane i musi być liczbą lub tekstem")
    firstname = _text_field(data, "firstname", required=True)
    lastname = _text_field(data, "lastname", required=True)
    # Brak pola (lub null) — bez zmian; pusty tekst usuwa kategorię
    category = _text_field(data, "category") if data.get("category") is not None else None

    if update_competitor_name(match_id, comp_id, firstname, lastname, category):
        return jsonify({"ok": True, "message": "Zawodnik zaktualizowany"})
    return _error_response("Nie znaleziono zawodnika", "not_found", 404)


@bp.route("/admin/api/competitors/<int:match_id>/<comp_id>", methods=["DELETE"])
@admin_required
def admin_delete_competitor(match_id, comp_id):
    """Delete a competitor from a match."""
    if delete_competitor_from_match(match_id, comp_id):
        return jsonify({"ok": True, "message": "Zawodnik usunięty"})
    else:
        return _error_response("Nie znaleziono zawodnika", "not_found", 404)


# ---------------------------------------------------------------------------
# Łączenie zawodników w rankingu
# ---------------------------------------------------------------------------

def _ranking_persons(ranking: dict) -> list[dict]:
    return group_persons(_load_ranking_matches(ranking), get_ranking_identities(ranking["id"]))


@bp.route("/admin/api/rankings/<int:ranking_id>/identities", methods=["GET"])
@admin_required
def admin_api_get_identities(ranking_id):
    """Osoby w rankingu wraz ze startami, z których się składają."""
    ranking = get_ranking(ranking_id)
    if ranking is None:
        return _error_response("Nie znaleziono rankingu", "not_found", 404)
    persons = [
        {
            "name": person["name"],
            "division": person["division"],
            "group_id": person["group_id"],
            "needs_review": person["needs_review"],
            "entries": [
                {
                    "match_id": entry["id"][0],
                    "comp_id": entry["id"][1],
                    "match_name": entry["match"].get("name", ""),
                    "name": entry["comp"]["name"],
                    "division": entry["division"],
                    "category": entry["comp"].get("category", ""),
                }
                for entry in person["entries"]
            ],
        }
        for person in _ranking_persons(ranking)
    ]
    persons.sort(key=lambda p: (p["name"].casefold(), p["division"]))
    return jsonify({"persons": persons})


@bp.route("/admin/api/rankings/<int:ranking_id>/identities", methods=["POST"])
@admin_required
def admin_api_set_identity(ranking_id):
    """Zaznaczone starty to jedna osoba — i nikt poza nimi."""
    data = _json_object()
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        raise InputError("Pole entries musi być niepustą listą")
    selected = []
    for item in entries:
        if not isinstance(item, dict):
            raise InputError("Każdy element entries musi być obiektem")
        comp_id = item.get("comp_id")
        if not isinstance(comp_id, (int, str)) or isinstance(comp_id, bool):
            raise InputError("Pole comp_id musi być liczbą lub tekstem")
        selected.append((_id_field(item, "match_id"), str(comp_id)))
    selected = list(dict.fromkeys(selected))
    if len({match_id for match_id, _ in selected}) != len(selected):
        raise InputError("Jedna osoba może mieć w rankingu tylko jeden start z danych zawodów")

    ranking = get_ranking(ranking_id)
    if ranking is None:
        return _error_response("Nie znaleziono rankingu", "not_found", 404)
    persons = _ranking_persons(ranking)
    known = {entry["id"] for person in persons for entry in person["entries"]}
    if not known.issuperset(selected):
        raise InputError("Wskazany start nie należy do tego rankingu")

    absorbed, remainders = plan_identity(persons, set(selected))
    try:
        group_id = save_ranking_identity(ranking_id, selected, absorbed, remainders)
    except (RankingNotFoundError, sqlite3.IntegrityError):
        # Ranking albo zawody usunięte w międzyczasie
        return _error_response("Ranking lub zawody już nie istnieją", "not_found", 404)
    return jsonify({"ok": True, "group_id": group_id})


@bp.route("/admin/api/rankings/<int:ranking_id>/identities/<int:group_id>", methods=["DELETE"])
@admin_required
def admin_api_delete_identity(ranking_id, group_id):
    """Cofa ręczne ustawienie dla grupy."""
    if delete_ranking_identity(ranking_id, group_id):
        return jsonify({"ok": True})
    return _error_response("Nie ma takiego ustawienia", "not_found", 404)


# ---------------------------------------------------------------------------
# Division Mappings API
# ---------------------------------------------------------------------------

@bp.route("/admin/api/divisions-mapping", methods=["GET"])
@admin_required
def admin_api_get_divisions_mapping():
    """Get all division mappings and available standard divisions."""
    match_id = request.args.get("match_id", type=int)

    # Pobierz dywizje z bazy
    standard_divs = get_standard_divisions()
    
    mappings = get_all_division_mappings(match_id) if match_id is not None else {}
    imported_divisions = get_imported_divisions(match_id)
    
    result = {
        "standard_divisions": standard_divs,
        "mappings": mappings,
        "imported_divisions": imported_divisions,
    }
    return jsonify(result)


@bp.route("/admin/api/divisions-mapping", methods=["POST"])
@admin_required
def admin_api_set_divisions_mapping():
    """Set or update a division mapping."""
    data = _json_object()
    match_id = _id_field(data, "match_id")
    source_division = _text_field(data, "source_division", required=True)
    color = _text_field(data, "mapped_division_color") or None
    if color is not None and not is_valid_color(color):
        return _error_response("Kolor musi mieć format #RRGGBB", "invalid_color", 400)

    # null lub 0: usuń mapowanie / zachowaj tylko kolor
    mapped_division_id = data.get("mapped_division_id")
    if mapped_division_id in (None, 0, "0"):
        mapped_division_id = None
    else:
        mapped_division_id = _id_field(data, "mapped_division_id")
        if get_standard_division(mapped_division_id) is None:
            return _error_response("Nie ma takiej dywizji standardowej", "invalid_input", 400)

    if get_match(match_id) is None:
        return _error_response("Nie znaleziono zawodów", "not_found", 404)

    if set_division_mapping(match_id, source_division, mapped_division_id, color):
        return jsonify({
            "ok": True,
            "message": f"Mapowanie dla '{source_division}' w zawodach {match_id} zaktualizowane"
        })
    return _error_response("Nie udało się zapisać mapowania", "server_error", 500)


@bp.route("/admin/api/divisions-mapping/copy", methods=["POST"])
@admin_required
def admin_api_copy_divisions_mapping():
    """Copy all division mapping from source_match_id to target_match_id."""
    data = _json_object()
    source_match_id = _id_field(data, "source_match_id")
    target_match_id = _id_field(data, "target_match_id")

    if source_match_id == target_match_id:
        return _error_response("source_match_id i target_match_id nie mogą być takie same", "invalid_input", 400)
    if get_match(source_match_id) is None or get_match(target_match_id) is None:
        return _error_response("Nie znaleziono zawodów", "not_found", 404)

    if copy_division_mappings(source_match_id, target_match_id):
        return jsonify({"ok": True, "message": f"Mapowania skopiowane z {source_match_id} do {target_match_id}"})
    return _error_response("Nie udało się skopiować mapowania", "server_error", 500)


@bp.route("/admin/api/standard-divisions", methods=["GET"])
@admin_required
def admin_api_get_standard_divisions():
    """Get all standard divisions."""
    divisions = get_standard_divisions()
    return jsonify({"standard_divisions": divisions})


@bp.route("/admin/api/standard-divisions", methods=["POST"])
@admin_required
def admin_api_add_standard_division():
    """Add a new standard division."""
    data = _json_object()
    division_id = _id_field(data, "id")
    name = _text_field(data, "name", required=True)
    description = _text_field(data, "description")

    if add_standard_division(division_id, name, description):
        return jsonify({
            "ok": True,
            "message": f"Dywizja '{name}' dodana",
            "division": {"id": division_id, "name": name, "description": description}
        })
    return _error_response("Nie udało się dodać dywizji (ID może już istnieć lub nazwa zajęta)",
                           "constraint_violation", 400)


@bp.route("/admin/api/standard-divisions/<int:division_id>", methods=["PUT"])
@admin_required
def admin_api_update_standard_division(division_id):
    """Update an existing standard division."""
    data = _json_object()
    name = _text_field(data, "name", required=True)
    description = _text_field(data, "description")

    if get_standard_division(division_id) is None:
        return _error_response("Nie ma takiej dywizji", "not_found", 404)
    if update_standard_division(division_id, name, description):
        return jsonify({"ok": True, "message": f"Dywizja #{division_id} zaktualizowana"})
    return _error_response("Nie udało się zaktualizować dywizji (nazwa może być zajęta)",
                           "constraint_violation", 400)


@bp.route("/admin/api/standard-divisions/<int:division_id>", methods=["DELETE"])
@admin_required
def admin_api_delete_standard_division(division_id):
    """Delete a standard division."""
    if get_standard_division(division_id) is None:
        return _error_response("Nie ma takiej dywizji", "not_found", 404)
    if delete_standard_division(division_id):
        return jsonify({"ok": True, "message": f"Dywizja #{division_id} usunięta"})
    return _error_response("Nie udało się usunąć dywizji (być może jest używana w mapowaniach)",
                           "constraint_violation", 400)


# ---------------------------------------------------------------------------
# Import: podgląd, szablony i wyniki wklejone jako tekst
# ---------------------------------------------------------------------------

def _public_plan(plan: dict) -> dict:
    return {key: value for key, value in plan.items() if key != "assignment"}


@bp.route("/admin/api/import/preview", methods=["POST"])
@admin_required
def admin_api_import_preview():
    """Pokazuje, jakie dywizje powstaną z pliku .cab. Niczego nie zapisuje."""
    f = request.files.get("file")
    if not f or not f.filename or not f.filename.lower().endswith(".cab"):
        return _error_response("Wybierz plik .cab", "invalid_input", 400)

    tmp = tempfile.NamedTemporaryFile(suffix=".cab", delete=False)
    try:
        f.save(tmp.name)
        tmp.close()
        result = prepare_match(tmp.name)
        plan = _import_plan(result, request.form)
    except InputError:
        raise
    except CabError as exc:
        return _error_response(f"Nie można odczytać pliku: {exc}", "invalid_file", 400)
    except Exception:
        current_app.logger.exception("Błąd podglądu importu")
        return _error_response("Nie udało się odczytać pliku. Szczegóły w logu serwera.",
                               "invalid_file", 400)
    finally:
        os.unlink(tmp.name)
    return jsonify({"match": result["match"], **_public_plan(plan)})


@bp.route("/admin/api/matches/<int:match_id>/divisions", methods=["POST"])
@admin_required
def admin_api_match_divisions(match_id):
    """Szablon i wklejone wyniki dla zapisanych zawodów: podgląd albo zapis (apply=1)."""
    apply = request.form.get("apply") == "1"
    template_name = _template_name_field(request.form)

    def change(data):
        plan = _import_plan(data, request.form)
        changes = apply_assignment(data, plan["assignment"]) if apply else 0
        return changes, (plan, changes)

    if apply:
        try:
            plan, changes = reassign_divisions(match_id, change)
        except MatchNotFoundError:
            return _error_response("Nie znaleziono zawodów", "not_found", 404)
        _remember_choices(plan, template_name)
    else:
        data = get_match(match_id)
        if data is None:
            return _error_response("Nie znaleziono zawodów", "not_found", 404)
        plan, changes = change(data)[1]
    return jsonify({"match": get_match(match_id)["match"], "changed": changes, **_public_plan(plan)})


def _template_fields(data: dict) -> tuple[str, int | None, list[dict]]:
    name = _text_field(data, "name", required=True)
    if len(name) > MAX_TEMPLATE_NAME_LENGTH:
        raise InputError(f"Nazwa szablonu może mieć najwyżej {MAX_TEMPLATE_NAME_LENGTH} znaków")
    firearm_id = None if data.get("firearm_id") in (None, "") else _id_field(data, "firearm_id")
    rows = data.get("divisions")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise InputError("Pole divisions musi być listą obiektów")
    entries = [
        {
            "div_id": str(_id_field(row, "div_id")),
            "division": _text_field(row, "division", required=True)[:MAX_DIVISION_LENGTH],
            "ambiguous": row.get("ambiguous") is True,
        }
        for row in rows
    ]
    if len({e["div_id"] for e in entries}) != len(entries):
        raise InputError("Każdy DivId może wystąpić w szablonie tylko raz")
    return name, firearm_id, entries


@bp.route("/admin/api/import-templates", methods=["GET"])
@admin_required
def admin_api_get_templates():
    return jsonify({
        "templates": list_import_templates(),
        "aliases": get_division_aliases(),
        "standard_divisions": get_standard_divisions(),
    })


@bp.route("/admin/api/import-templates", methods=["POST"])
@admin_required
def admin_api_add_template():
    try:
        template_id = save_import_template(*_template_fields(_json_object()))
    except TemplateNameError:
        return _error_response("Szablon o tej nazwie już istnieje", "duplicate", 409)
    return jsonify({"ok": True, "id": template_id}), 201


@bp.route("/admin/api/import-templates/<int:template_id>", methods=["PUT"])
@admin_required
def admin_api_update_template(template_id):
    try:
        save_import_template(*_template_fields(_json_object()), template_id=template_id)
    except TemplateNameError:
        return _error_response("Szablon o tej nazwie już istnieje", "duplicate", 409)
    except TemplateNotFoundError:
        return _error_response("Nie ma takiego szablonu", "not_found", 404)
    return jsonify({"ok": True, "id": template_id})


@bp.route("/admin/api/import-templates/<int:template_id>", methods=["DELETE"])
@admin_required
def admin_api_delete_template(template_id):
    if delete_import_template(template_id):
        return jsonify({"ok": True})
    return _error_response("Nie ma takiego szablonu", "not_found", 404)


@bp.route("/admin/api/division-aliases", methods=["DELETE"])
@admin_required
def admin_api_delete_alias():
    source = _text_field(_json_object(), "source", required=True)
    if delete_division_alias(source):
        return jsonify({"ok": True})
    return _error_response("Nie ma takiej zapamiętanej nazwy", "not_found", 404)
