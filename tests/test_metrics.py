import pandas as pd
import pytest

from cs2stats.metrics import player_stats

TICK = 64  # CS2 demos run at 64 ticks per second


def kill(tick, rnd, att, att_team, vic, vic_team, hs=False, assister=None, flash=False, weapon="ak47"):
    return {
        "tick": tick, "round": rnd,
        "attacker_steamid": att, "attacker_name": att.upper() if att else None, "attacker_team": att_team,
        "user_steamid": vic, "user_name": vic.upper(), "user_team": vic_team,
        "assister_steamid": assister, "headshot": hs, "assistedflash": flash, "weapon": weapon,
    }


def hurt(tick, rnd, att, att_team, vic, vic_team, dmg, weapon="ak47"):
    return {
        "tick": tick, "round": rnd,
        "attacker_steamid": att, "attacker_team": att_team,
        "user_steamid": vic, "user_team": vic_team,
        "dmg_health": dmg, "weapon": weapon,
    }


ROSTER = pd.DataFrame([
    {"steamid": "a1", "name": "A1", "team": "CT"},
    {"steamid": "a2", "name": "A2", "team": "CT"},
    {"steamid": "b1", "name": "B1", "team": "TERRORIST"},
    {"steamid": "b2", "name": "B2", "team": "TERRORIST"},
])


@pytest.fixture
def match():
    kills = pd.DataFrame([
        # round 1: a1 opens on b1 (hs), b2 kills a1, a2 trades b2 within 2s
        kill(100, 1, "a1", "CT", "b1", "TERRORIST", hs=True),
        kill(200, 1, "b2", "TERRORIST", "a1", "CT"),
        kill(200 + 2 * TICK, 1, "a2", "CT", "b2", "TERRORIST", assister="a1", flash=True),
        # round 2: b1 opens on a2, nobody trades; teamkill must be ignored
        kill(5000, 2, "b1", "TERRORIST", "a2", "CT"),
        kill(5100, 2, "b2", "TERRORIST", "b1", "TERRORIST"),
    ])
    hurts = pd.DataFrame([
        hurt(90, 1, "a1", "CT", "b1", "TERRORIST", 100),
        hurt(150, 1, "a1", "CT", "b2", "TERRORIST", 40, weapon="hegrenade"),
        hurt(190, 1, "b2", "TERRORIST", "a1", "CT", 100),
        hurt(320, 1, "a2", "CT", "b2", "TERRORIST", 60),
        hurt(4990, 2, "b1", "TERRORIST", "a2", "CT", 100),
        hurt(5090, 2, "b2", "TERRORIST", "b1", "TERRORIST", 100),  # team damage, ignored
        hurt(5095, 2, "a1", "CT", "b2", "TERRORIST", 250),  # capped at 100
    ])
    return kills, hurts


def stats_for(df, sid):
    return df.set_index("steamid").loc[sid]


def test_basic_counts(match):
    kills, hurts = match
    df = player_stats(kills, hurts, ROSTER, rounds=2)
    a1 = stats_for(df, "a1")
    assert (a1["kills"], a1["deaths"], a1["assists"]) == (1, 1, 1)
    assert a1["hs_pct"] == 100.0
    assert a1["flash_assists"] == 1
    # teamkill does not count as a kill for b2 nor a death for b1 in round 2
    assert stats_for(df, "b2")["kills"] == 1
    assert stats_for(df, "b1")["deaths"] == 1


def test_adr_ignores_team_damage_and_caps_hits(match):
    kills, hurts = match
    df = player_stats(kills, hurts, ROSTER, rounds=2)
    # a1: 100 + 40 + min(250, 100) = 240 over 2 rounds
    assert stats_for(df, "a1")["adr"] == 120.0
    assert stats_for(df, "a1")["utility_damage"] == 40
    assert stats_for(df, "b2")["adr"] == 50.0


def test_opening_duels(match):
    kills, hurts = match
    df = player_stats(kills, hurts, ROSTER, rounds=2)
    assert stats_for(df, "a1")["opening_kills"] == 1
    assert stats_for(df, "b1")["opening_kills"] == 1
    assert stats_for(df, "b1")["opening_deaths"] == 1
    assert stats_for(df, "a2")["opening_deaths"] == 1


def test_trades(match):
    kills, hurts = match
    df = player_stats(kills, hurts, ROSTER, rounds=2)
    assert stats_for(df, "a2")["trade_kills"] == 1
    assert stats_for(df, "a1")["deaths_traded"] == 1
    assert stats_for(df, "a2")["deaths_traded"] == 0


def test_kast(match):
    kills, hurts = match
    df = player_stats(kills, hurts, ROSTER, rounds=2)
    # a1: round 1 kill, round 2 survived -> 100%
    assert stats_for(df, "a1")["kast_pct"] == 100.0
    # a2: round 1 kill, round 2 died untraded with no kill/assist -> 50%
    assert stats_for(df, "a2")["kast_pct"] == 50.0
