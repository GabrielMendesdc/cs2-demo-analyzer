import pandas as pd

from cs2stats.advanced import TICKRATE, clutch_size, flag_shots, mark_trades


def test_trade_within_window_marks_both_sides():
    kills = pd.DataFrame([
        {"tick": 100, "round": 1, "attacker": "b1", "victim": "a1"},
        {"tick": 100 + 5 * TICKRATE, "round": 1, "attacker": "a2", "victim": "b1"},  # exatamente 5 s: vale
    ])
    res = mark_trades(kills)
    assert bool(res.loc[0, "traded"])
    assert bool(res.loc[1, "is_trade"])
    assert not bool(res.loc[1, "traded"])


def test_revenge_after_window_or_in_other_round_does_not_count():
    kills = pd.DataFrame([
        {"tick": 100, "round": 1, "attacker": "b1", "victim": "a1"},
        {"tick": 100 + 6 * TICKRATE, "round": 1, "attacker": "a2", "victim": "b1"},  # 6 s: tarde demais
        {"tick": 5000, "round": 2, "attacker": "b2", "victim": "a3"},
        {"tick": 5010, "round": 3, "attacker": "a4", "victim": "b2"},  # outro round
    ])
    res = mark_trades(kills)
    assert not res["traded"].any()
    assert not res["is_trade"].any()


def test_opening_is_first_kill_of_each_round_even_unsorted():
    kills = pd.DataFrame([
        {"tick": 200, "round": 1, "attacker": "a2", "victim": "b2"},
        {"tick": 50, "round": 1, "attacker": "a1", "victim": "b1"},
        {"tick": 30, "round": 2, "attacker": "b1", "victim": "a1"},
        {"tick": 10, "round": 2, "attacker": "b2", "victim": "a2"},
    ])
    res = mark_trades(kills).set_index("tick")
    assert res["opening"].to_dict() == {10: True, 30: False, 50: True, 200: False}


def test_moving_threshold_depends_on_weapon_and_scope():
    shots = pd.DataFrame([
        {"tick": 10, "shooter": "a1", "weapon": "ak47", "speed": 70.0, "scoped": False},   # limite 73,1
        {"tick": 11, "shooter": "a1", "weapon": "ak47", "speed": 80.0, "scoped": False},
        {"tick": 12, "shooter": "a1", "weapon": "awp", "speed": 40.0, "scoped": True},     # limite 34
        {"tick": 13, "shooter": "a1", "weapon": "awp", "speed": 40.0, "scoped": False},    # limite 68
        {"tick": 14, "shooter": "a1", "weapon": "xyz", "speed": 81.0, "scoped": False},    # limite 81,6
        {"tick": 15, "shooter": "a1", "weapon": "xyz", "speed": 82.0, "scoped": False},
    ])
    assert flag_shots(shots)["moving"].tolist() == [False, True, True, False, False, True]


def test_first_shot_of_burst_is_per_shooter():
    shots = pd.DataFrame([
        {"tick": 0, "shooter": "a1", "weapon": "ak47", "speed": 0.0, "scoped": False},
        {"tick": 10, "shooter": "a1", "weapon": "ak47", "speed": 0.0, "scoped": False},
        {"tick": 12, "shooter": "b1", "weapon": "ak47", "speed": 0.0, "scoped": False},
        {"tick": 50, "shooter": "a1", "weapon": "ak47", "speed": 0.0, "scoped": False},
    ])
    res = flag_shots(shots).set_index("tick")
    assert res["first"].to_dict() == {0: True, 10: False, 12: True, 50: True}


def _deaths(*rows):
    return pd.DataFrame([{"tick": t, "victim": v, "victim_side": s} for t, v, s in rows])


def test_clutch_counts_enemies_alive_when_last_teammate_dies():
    rk = _deaths((10, "e1", "T"), (20, "m1", "CT"), (30, "m2", "CT"), (40, "m3", "CT"), (50, "m4", "CT"))
    assert clutch_size(rk, "me", "CT", 5, 5) == 4


def test_no_clutch_if_player_dies_first_or_enemies_are_gone():
    assert clutch_size(_deaths((5, "me", "CT"), (10, "m1", "CT")), "me", "CT", 5, 5) is None
    gone = _deaths(*[(10 + i, f"e{i}", "T") for i in range(5)], (20, "m1", "CT"))
    assert clutch_size(gone, "me", "CT", 5, 5) is None
