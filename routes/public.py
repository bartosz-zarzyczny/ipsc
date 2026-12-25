"""
Strona z wynikami i publiczne API (/, /api/...).
"""

from __future__ import annotations

from flask import Blueprint, render_template, request, jsonify

from database import (
    list_matches,
    get_match,
    delete_match,
    list_rankings,
    get_ranking,
    apply_division_mappings,
    get_ranking_identities,
)
from ranking import build_standings

from routes.common import _error_response, _load_ranking_matches, admin_required

bp = Blueprint("public", __name__)


@bp.route("/")
def index():
    return render_template("wyniki.html")


@bp.route("/klasyczny")
def classic():
    """Poprzedni wygląd strony z wynikami — na czas przejściowy."""
    return render_template("index.html")


@bp.route("/api/matches")
def api_list_matches():
    """Zwraca listę zapisanych zawodów."""
    return jsonify(list_matches())


@bp.route("/api/matches/<int:match_id>")
def api_get_match(match_id):
    """Zwraca dane zapisanych zawodów (z aplikowanymi mapowaniami dywizji)."""
    result = get_match(match_id)
    if result is None:
        return _error_response("Nie znaleziono zawodów", "not_found", 404)
    result["match"]["id"] = match_id
    
    # Aplikuj mapowania dywizji
    result = apply_division_mappings(result, match_id)
    
    return jsonify(result)


@bp.route("/api/matches/<int:match_id>", methods=["DELETE"])
@admin_required
def api_delete_match(match_id):
    """Usuwa zapisane zawody."""
    if delete_match(match_id):
        return jsonify({"ok": True})
    return _error_response("Nie znaleziono zawodów", "not_found", 404)


@bp.route("/api/rankings")
def api_list_rankings():
    """Zwraca listę zapisanych rankingów."""
    return jsonify(list_rankings())


@bp.route("/api/rankings/<int:ranking_id>/standings")
def api_get_ranking_standings(ranking_id):
    """Klasyfikacja rankingu, opcjonalnie dla dywizji (?div=) i kategorii (?category=)."""
    ranking = get_ranking(ranking_id)
    if ranking is None:
        return _error_response("Nie znaleziono rankingu", "not_found", 404)
    standings = build_standings(
        _load_ranking_matches(ranking),
        top_matches_count=ranking.get("top_matches_count") or 0,
        divisions=request.args.getlist("div"),
        category=request.args.get("category", ""),
        overrides=get_ranking_identities(ranking_id),
    )
    return jsonify({"standings": standings})


@bp.route("/api/rankings/<int:ranking_id>")
def api_get_ranking(ranking_id):
    """Zwraca dane zapisanego rankingu wraz z zawodami (z mnożnikami)."""
    result = get_ranking(ranking_id)
    if result is None:
        return _error_response("Nie znaleziono rankingu", "not_found", 404)
    
    result["matches"] = _load_ranking_matches(result)
    return jsonify(result)
