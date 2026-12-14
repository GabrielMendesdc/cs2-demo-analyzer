"""Métricas por jogador calculadas a partir dos eventos de uma partida.

Funções puras sobre DataFrames: não dependem do parser, o que facilita testar.

Entradas esperadas
------------------
kills  : tick, round, attacker_steamid, attacker_team, user_steamid, user_team,
         assister_steamid, headshot, assistedflash, weapon
hurts  : tick, round, attacker_steamid, attacker_team, user_steamid, user_team,
         dmg_health, weapon
roster : steamid, name, team
"""
from __future__ import annotations

import pandas as pd

TICKRATE = 64
TRADE_WINDOW_S = 5  # janela padrão usada por Leetify/HLTV para considerar troca
MAX_HIT_DAMAGE = 100  # um jogador só tem 100 de vida; acima disso é dano "inflado"
UTILITY_WEAPONS = {"hegrenade", "inferno", "molotov", "incgrenade"}


def _valid_kills(kills: pd.DataFrame) -> pd.DataFrame:
    """Remove suicídios, mortes pelo mundo e teamkills."""
    k = kills.dropna(subset=["attacker_steamid"])
    k = k[k["attacker_steamid"] != k["user_steamid"]]
    k = k[k["attacker_team"] != k["user_team"]]
    return k.sort_values("tick").reset_index(drop=True)


def _valid_damage(hurts: pd.DataFrame) -> pd.DataFrame:
    h = hurts.dropna(subset=["attacker_steamid"])
    h = h[(h["attacker_steamid"] != h["user_steamid"]) & (h["attacker_team"] != h["user_team"])]
    h = h.copy()
    h["dmg"] = h["dmg_health"].clip(upper=MAX_HIT_DAMAGE)
    return h


def _trades(k: pd.DataFrame) -> pd.DataFrame:
    """Marca, para cada kill, se ela vingou um companheiro (trade) dentro da janela.

    Uma kill de X em V é trade se V matou um companheiro de X nos últimos
    TRADE_WINDOW_S segundos da mesma rodada. A morte vingada fica marcada como
    `traded`.
    """
    k = k.copy()
    k["is_trade"] = False
    k["traded"] = False
    window = TRADE_WINDOW_S * TICKRATE
    for i, row in k.iterrows():
        prior = k[
            (k["round"] == row["round"])
            & (k["tick"] < row["tick"])
            & (k["tick"] >= row["tick"] - window)
            & (k["attacker_steamid"] == row["user_steamid"])
            & (k["user_team"] == row["attacker_team"])
        ]
        if not prior.empty:
            k.at[i, "is_trade"] = True
            k.loc[prior.index, "traded"] = True
    return k


def player_stats(kills: pd.DataFrame, hurts: pd.DataFrame, roster: pd.DataFrame, rounds: int) -> pd.DataFrame:
    """Uma linha por jogador com as métricas da partida."""
    k = _trades(_valid_kills(kills))
    h = _valid_damage(hurts)
    rounds = max(int(rounds), 1)

    first = k.groupby("round").head(1)
    rows = []
    for _, p in roster.iterrows():
        sid = p["steamid"]
        my_kills = k[k["attacker_steamid"] == sid]
        my_deaths = k[k["user_steamid"] == sid]
        my_assists = k[k["assister_steamid"] == sid]
        my_dmg = h[h["attacker_steamid"] == sid]

        kast_rounds = 0
        for r in range(1, rounds + 1):
            died = my_deaths[my_deaths["round"] == r]
            if (
                (my_kills["round"] == r).any()
                or (my_assists["round"] == r).any()
                or died.empty
                or died["traded"].any()
            ):
                kast_rounds += 1

        n_kills = len(my_kills)
        rows.append({
            "steamid": sid,
            "name": p["name"],
            "team": p["team"],
            "kills": n_kills,
            "deaths": len(my_deaths),
            "assists": len(my_assists),
            "kd": round(n_kills / max(len(my_deaths), 1), 2),
            "hs_pct": round(100 * my_kills["headshot"].sum() / n_kills, 1) if n_kills else 0.0,
            "adr": round(my_dmg["dmg"].sum() / rounds, 1),
            "utility_damage": int(my_dmg[my_dmg["weapon"].isin(UTILITY_WEAPONS)]["dmg"].sum()),
            "flash_assists": int(my_assists["assistedflash"].sum()),
            "opening_kills": int((first["attacker_steamid"] == sid).sum()),
            "opening_deaths": int((first["user_steamid"] == sid).sum()),
            "trade_kills": int(my_kills["is_trade"].sum()),
            "deaths_traded": int(my_deaths["traded"].sum()),
            "kast_pct": round(100 * kast_rounds / rounds, 1),
            "multikills_3plus": int((my_kills.groupby("round").size() >= 3).sum()),
        })
    return pd.DataFrame(rows).sort_values("adr", ascending=False).reset_index(drop=True)
