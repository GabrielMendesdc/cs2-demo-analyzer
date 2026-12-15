import numpy as np
import pandas as pd
import pytest

from cs2stats.coach import _md_table, goals_table, kpi_values, lobby_comparison, player_rounds, round_type, tips

PLAYER_COLS = ["rounds", "kills", "deaths", "damage", "util_dmg", "gun_shots", "gun_hits", "head_hits",
               "rifle_first_shots", "rifle_first_moving", "deaths_traded", "deaths_early", "deaths_blind",
               "nades_left_at_death", "opening_won", "opening_lost", "trade_kills", "flashes", "nades_thrown",
               "enemies_flashed", "team_flashed"]


def prow(demo="d1", steamid="a1", **kw):
    row = {"demo": demo, "map": "de_dust2", "steamid": steamid, "name": steamid.upper(), **dict.fromkeys(PLAYER_COLS, 0)}
    row.update(kw)
    return row


def test_kpis_are_ratios_of_sums():
    df = pd.DataFrame([
        prow(rounds=10, damage=1000, gun_shots=100, gun_hits=40, deaths=10, deaths_early=2, opening_won=3, opening_lost=1),
        prow(rounds=10, damage=1000, gun_shots=100, gun_hits=40, deaths=0, opening_won=3, opening_lost=1),
    ])
    k = kpi_values(df)
    assert k["adr"] == pytest.approx(100)
    assert k["precisao"] == pytest.approx(40)
    assert k["aberturas_ganhas"] == pytest.approx(75)
    assert k["mortes_cedo"] == pytest.approx(20)
    assert np.isnan(kpi_values(pd.DataFrame([prow(rounds=10)]))["mortes_cedo"])


def test_lobby_percentile_respects_direction_and_ignores_other_demos():
    players = pd.DataFrame([
        prow(steamid="a1", rounds=10, damage=1000, deaths=10, deaths_early=1),   # ADR 100, 10% cedo
        prow(steamid="b1", rounds=10, damage=800, deaths=10, deaths_early=2),    # 80, 20%
        prow(steamid="b2", rounds=10, damage=900, deaths=10, deaths_early=3),    # 90, 30%
        prow(steamid="b3", rounds=10, damage=1200, deaths=20, deaths_early=1),   # 120, 5%
        prow(demo="d2", steamid="c1", rounds=10, damage=5000),                    # partida sem a1
    ])
    cmp = lobby_comparison(players, "a1")
    assert cmp.loc["ADR", "Você"] == 100
    assert cmp.loc["ADR", "Percentil"] == 67
    assert cmp.loc["Mortes antes de 25 s %", "Percentil"] == 67  # menor é melhor
    assert cmp.loc["ADR", "Mediana do lobby"] == 90


@pytest.mark.parametrize("rnd,equip,expected", [
    (1, 5000, "pistol"), (13, 5000, "pistol"), (2, 1499, "eco"), (2, 1500, "force"), (2, 3799, "force"), (2, 3800, "full"),
])
def test_round_type(rnd, equip, expected):
    assert round_type(rnd, equip) == expected


def test_player_rounds_combines_tables():
    eco = [{"demo": "d1", "round": r, "steamid": s, "side": side, "equip": eq}
           for r, eq in ((1, 800), (2, 4500)) for s, side in (("a1", "CT"), ("a2", "CT"), ("b1", "T"), ("b2", "T"))]
    tables = {
        "economy": pd.DataFrame(eco),
        "rounds": pd.DataFrame([{"demo": "d1", "map": "de_x", "round": 1, "winner": "CT", "reason": "t_killed"},
                                {"demo": "d1", "map": "de_x", "round": 2, "winner": "T", "reason": "ct_killed"}]),
        "kills": pd.DataFrame([
            {"demo": "d1", "round": 1, "tick": 100, "attacker": "a1", "victim": "b1", "victim_side": "T", "traded": False, "opening": True},
            {"demo": "d1", "round": 2, "tick": 100, "attacker": "b1", "victim": "a1", "victim_side": "CT", "traded": False, "opening": True},
        ]),
        "damage": pd.DataFrame([{"demo": "d1", "round": 1, "steamid": "a1", "damage": 120}]),
    }
    r = player_rounds(tables, "a1").set_index("round")
    assert r.loc[1, ["won", "kills", "died", "opening_kill", "opening_death", "type", "damage", "map"]].tolist() == \
        [True, 1, False, True, False, "pistol", 120, "de_x"]
    assert r.loc[2, ["won", "kills", "died", "traded", "opening_death", "type", "damage"]].tolist() == \
        [False, 0, True, False, True, "full", 0]


def test_goals_compare_recent_matches_with_previous():
    order = [f"d{i}" for i in range(1, 7)]
    players = pd.DataFrame([prow(demo=d, deaths=10, deaths_early=5 if d == "d1" else 2) for d in order])
    g = goals_table(players, pd.DataFrame(), "a1", {"mortes_cedo": {"meta": 22}, "inexistente": {"meta": 1}}, order, recent=5)
    row = g.loc["Mortes antes de 25 s %"]
    assert list(g.index) == ["Mortes antes de 25 s %"]
    assert (row["Antes"], row["Recente"], row["Situação"], row["Tendência"]) == (50, 20, "✅ atingida", "melhorou")

    short = goals_table(players, pd.DataFrame(), "a1", {"mortes_cedo": {"meta": 10}}, order[:3], recent=5)
    assert np.isnan(short.loc["Mortes antes de 25 s %", "Antes"])
    assert short.loc["Mortes antes de 25 s %", "Tendência"] == "—"
    assert short.loc["Mortes antes de 25 s %", "Situação"] == "❌ falta"


def test_tips_flag_t_side_openings_and_strengths():
    cmp = pd.DataFrame({"Você": [100.0], "Lobby": [80.0], "Mediana do lobby": [80.0], "Percentil": [90.0]},
                       index=pd.Index(["ADR"], name="Métrica"))
    sides = pd.DataFrame({"rounds": [10, 10], "adr": [100.0, 100.0], "aberturas_ganhas": [2, 2],
                          "aberturas_perdidas": [1, 6]}, index=pd.Index(["CT", "T"], name="side"))
    out = tips(cmp, sides, pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
    assert any("TR" in t and "2" in t and "6" in t for t in out)
    assert any("Pontos fortes" in t and "ADR" in t for t in out)


def test_md_table():
    assert _md_table(pd.DataFrame()) == "_sem dados_"
    text = _md_table(pd.DataFrame({"x": [1.5, np.nan]}, index=pd.Index(["a", "b"], name="k")))
    assert text.splitlines() == ["| k | x |", "|---|---|", "| a | 1.5 |", "| b | — |"]
