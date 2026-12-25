"""
Droga od pliku .cab do wyników (PLAN.md P3.8): extract_cab(), load_data(),
prepare_match() i CLI na syntetycznym archiwum z kilkoma zawodnikami i torami.
"""
import csv
import shutil
import subprocess
import sys

import pytest

import winmss_results as wr
from cab_builder import build_cab

needs_extractor = pytest.mark.skipif(
    not (shutil.which("cabextract") or wr._find_expand()),
    reason="brak cabextract i expand.exe",
)

# MemberId, nazwisko, DivId, DSQ, wyniki {tor: (punkty, czas)}
SHOOTERS = (
    ("1", "Alfa",  "1", "False", {"1": (60, 10), "2": (40, 10)}),
    ("2", "Bravo", "1", "False", {"1": (30, 10), "2": (40, 5)}),
    ("3", "Celny", "2", "False", {"1": (40, 10)}),
    ("4", "Delta", "1", "True",  {"1": (60, 1), "2": (40, 1)}),
)


def _xml(rows) -> bytes:
    body = "\n".join(f"<z:row {row}/>" for row in rows)
    return f"<xml xmlns:z='#RowsetSchema'>\n{body}\n</xml>\n".encode("utf-8")


def _files(match_name="Puchar testowy", match_level="1") -> dict[str, bytes]:
    return {
        "THEMATCH.XML": _xml([f"MatchName='{match_name}' MatchDt='2026-03-05T00:00:00' "
                              f"MatchLevel='{match_level}'"]),
        "MEMBER.XML": _xml(f"MemberId='{m}' Firstname='Jan' Lastname='{name}' Female='False'"
                           for m, name, *_ in SHOOTERS),
        "ENROLLED.XML": _xml(f"MemberId='{m}' CompId='{m}' DivId='{div}' CatId='0' IsDisq='{dq}' SquadId='7'"
                             for m, _, div, dq, _ in SHOOTERS),
        # Celowo w odwrotnej kolejności: tory sortowane są po StageId
        "STAGE.XML": _xml(["StageId='2' StageName='Drugi' MaxPoints='40'",
                           "StageId='1' StageName='Pierwszy' MaxPoints='60'"]),
        "SCORE.XML": _xml(f"MemberId='{m}' StageId='{s}' ScoreA='1' ShootTime='{t}' FinalScore='{p}'"
                          for m, _, _, _, scores in SHOOTERS for s, (p, t) in scores.items()),
    }


def _cab(tmp_path, files=None) -> str:
    path = tmp_path / "match.cab"
    path.write_bytes(build_cab(files or _files()))
    return str(path)


@needs_extractor
def test_extract_cab_writes_the_original_bytes(tmp_path):
    out = tmp_path / "out"
    out.mkdir()

    wr.extract_cab(_cab(tmp_path), str(out))

    extracted = {p.name.upper(): p.read_bytes() for p in out.iterdir()}
    assert extracted == _files()


def test_extract_cab_without_any_tool_says_what_to_install(tmp_path, monkeypatch):
    monkeypatch.setattr(wr.shutil, "which", lambda name: None)
    monkeypatch.setattr(wr, "_find_expand", lambda: None)

    with pytest.raises(RuntimeError, match="cabextract"):
        wr.extract_cab(_cab(tmp_path), str(tmp_path))


def test_extract_cab_reports_tool_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(wr.shutil, "which", lambda name: "/usr/bin/cabextract")
    commands = []

    def fail(command, **kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 1, "", "zepsute dane")

    monkeypatch.setattr(wr.subprocess, "run", fail)
    cab = _cab(tmp_path)

    with pytest.raises(wr.CabError, match="zepsute dane"):
        wr.extract_cab(cab, "katalog")
    assert commands == [["/usr/bin/cabextract", "-d", "katalog", cab]]


@needs_extractor
def test_prepare_computes_places_percentages_and_stage_leaders(tmp_path):
    from match_import import prepare_match

    result = prepare_match(_cab(tmp_path))

    assert result["match"] == {"name": "Puchar testowy", "date": "2026-03-05", "level": 1}
    assert [s["name"] for s in result["stages"]] == ["Pierwszy", "Drugi"]
    competitors = result["competitors"]
    assert [c["lastname"] for c in competitors] == ["Alfa", "Bravo", "Celny", "Delta"]
    assert [c["rank"] for c in competitors] == [1, 2, 3, "DSQ"]
    # Zdyskwalifikowany nie wyznacza najlepszego HF na torze
    assert [c["total_points"] for c in competitors[:3]] == [80.0, 70.0, 40.0]
    assert [c["pct"] for c in competitors] == [100.0, 87.5, 50.0, 0.0]
    assert [c["total_points_in_division"] for c in competitors[:3]] == [80.0, 70.0, 60.0]
    open_div, other_div = competitors[0]["division"], competitors[2]["division"]
    assert result["stages"][0]["max_hf_by_div"] == {open_div: 6.0, other_div: 4.0}
    assert competitors[2]["stage_scores"][1] is None
    assert competitors[0]["squad"] == "7"


@needs_extractor
@pytest.mark.parametrize("name, expected", [
    ("Zawody Level 3", 3),
    ("Zawody LEVEL IV", 4),
    ("Zawody L2", 2),
    ("Zawody L III", 3),
    ("Zawody", 1),
])
def test_prepare_reads_level_from_name_and_ignores_the_field(tmp_path, name, expected):
    from match_import import prepare_match

    result = prepare_match(_cab(tmp_path, _files(match_name=name, match_level="4")))

    assert result["match"]["level"] == expected


@needs_extractor
def test_cli_prints_tables_and_exports_csv(tmp_path, monkeypatch, capsys):
    out = tmp_path / "wyniki.csv"
    monkeypatch.setattr(sys, "argv", ["winmss_results.py", _cab(tmp_path), "--stages",
                                      "--stage-detail", "--csv", str(out)])

    wr.main()

    printed = capsys.readouterr().out
    assert "Puchar testowy" in printed
    assert "Pierwszy" in printed
    with open(out, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["Nazwisko"] for r in rows] == ["Alfa", "Bravo", "Celny", "Delta"]
    assert rows[0]["Pkt_lacznie"] == "80.0"
    assert rows[2]["Drugi_Pkt"] == ""
    assert rows[3]["Pkt_lacznie"] == "DSQ"


@pytest.mark.parametrize("content, message", [
    (None, "nie znaleziono"),
    (b"to nie jest archiwum" * 10, "nie jest archiwum"),
])
def test_cli_rejects_missing_and_invalid_file(tmp_path, monkeypatch, capsys, content, message):
    path = tmp_path / "zly.cab"
    if content is not None:
        path.write_bytes(content)
    monkeypatch.setattr(sys, "argv", ["winmss_results.py", str(path)])

    with pytest.raises(SystemExit) as exit_info:
        wr.main()

    assert exit_info.value.code == 1
    assert message in capsys.readouterr().err
