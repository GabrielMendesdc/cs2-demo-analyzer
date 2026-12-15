"""Extração detalhada de uma demo: kills com contexto, economia, tiros e utilitária.

Gera tabelas que não dependem de qual jogador vai ser analisado (dá para cachear por
demo e depois olhar qualquer SteamID). As agregações ficam em `coach.py`.

Tabelas (todas com a coluna `demo`):
    kills     uma linha por kill válida (sem teamkill/suicídio/mundo), com contexto
    players   contadores por jogador na partida (tiros, utilitária, mortes...)
    shots     por jogador e arma: tiros, primeiros tiros e primeiros tiros andando
    rounds    vencedor e motivo de cada round
    economy   lado e valor do equipamento de cada jogador ao fim do freeze time
    damage    dano causado por jogador em cada round
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

TICKRATE = 64
TRADE_WINDOW_S = 5
EARLY_DEATH_S = 25          # morte "cedo": antes de 25 s após o fim do freeze time
BURST_GAP_TICKS = 32        # 0,5 s sem atirar: o próximo tiro é o 1º de uma rajada
ACCURATE_SPEED_FRAC = 0.34  # acima de 34% da velocidade máxima da arma o tiro perde precisão
BLIND_MIN_S = 1.0           # cegueira que conta como flash útil

SIDES = {2: "T", 3: "CT"}
GRENADE_WEAPONS = {"weapon_flashbang", "weapon_hegrenade", "weapon_smokegrenade", "weapon_molotov",
                   "weapon_incgrenade", "weapon_decoy"}
NON_GUNS = GRENADE_WEAPONS | {"weapon_knife", "weapon_knife_t", "weapon_c4", "weapon_taser", "weapon_bayonet"}
SHOTGUNS = {"nova", "xm1014", "mag7", "sawedoff"}
RIFLES = {"ak47", "m4a1", "m4a1_silencer", "galilar", "famas", "aug", "sg556"}
UTILITY_DAMAGE = {"hegrenade", "inferno", "molotov", "incgrenade"}
NOT_BULLET_DAMAGE = UTILITY_DAMAGE | {"knife", "knife_t", "taser", "world", "flashbang", "smokegrenade", "decoy"}
GRENADE_ITEMS = {"Flashbang", "Smoke Grenade", "High Explosive Grenade", "Molotov", "Incendiary Grenade",
                 "Decoy Grenade"}
MAX_SPEED = {  # unidades/s; arma fora da lista usa DEFAULT_MAX_SPEED
    "ak47": 215, "m4a1": 225, "m4a1_silencer": 225, "galilar": 215, "famas": 220, "aug": 220,
    "sg556": 210, "awp": 200, "ssg08": 230, "deagle": 230, "revolver": 220, "negev": 150,
    "m249": 195, "ump45": 230, "p90": 230, "mp7": 220, "mp5sd": 235, "g3sg1": 215, "scar20": 215,
}
DEFAULT_MAX_SPEED = 240
AWP_SCOPED_MAX_SPEED = 100


# ---------------------------------------------------------------- funções puras

def mark_trades(kills: pd.DataFrame, window_ticks: int = TRADE_WINDOW_S * TICKRATE) -> pd.DataFrame:
    """Marca `traded` (a morte foi vingada), `is_trade` (a kill vingou alguém) e `opening`.

    Uma morte é trocada se quem matou morre na mesma rodada até `window_ticks` depois.
    Espera colunas tick, round, attacker, victim (ordem qualquer).
    """
    k = kills.sort_values("tick").reset_index(drop=True).copy()
    k["traded"] = False
    k["is_trade"] = False
    for i, row in k.iterrows():
        later = k[(k["round"] == row["round"]) & (k["tick"] > row["tick"])
                  & (k["tick"] <= row["tick"] + window_ticks) & (k["victim"] == row["attacker"])]
        if not later.empty:
            k.at[i, "traded"] = True
            k.at[later.index[0], "is_trade"] = True
    k["opening"] = k.index.isin(k.groupby("round").head(1).index)
    return k


def flag_shots(shots: pd.DataFrame) -> pd.DataFrame:
    """Marca em cada tiro se foi andando (`moving`) e se abriu uma rajada (`first`).

    Espera colunas tick, shooter, weapon (sem o prefixo weapon_), speed, scoped.
    """
    s = shots.sort_values("tick").copy()
    max_speed = s["weapon"].map(MAX_SPEED).fillna(DEFAULT_MAX_SPEED)
    max_speed = max_speed.where(~((s["weapon"] == "awp") & s["scoped"].astype(bool)), AWP_SCOPED_MAX_SPEED)
    s["moving"] = s["speed"] > ACCURATE_SPEED_FRAC * max_speed
    prev = s.groupby("shooter")["tick"].shift(1)
    s["first"] = prev.isna() | (s["tick"] - prev > BURST_GAP_TICKS)
    return s


def clutch_size(round_kills: pd.DataFrame, me: str, my_side: str, team_size: int, enemy_size: int) -> int | None:
    """Quantos inimigos vivos havia quando `me` ficou sozinho vivo no time (None = não houve clutch).

    `round_kills`: kills de um round, com tick, victim e victim_side.
    """
    team_dead = enemy_dead = 0
    for row in round_kills.sort_values("tick").itertuples():
        if row.victim == me:
            return None
        if row.victim_side == my_side:
            team_dead += 1
        else:
            enemy_dead += 1
        if team_dead == team_size - 1 and enemy_size - enemy_dead > 0:
            return enemy_size - enemy_dead
    return None


# ---------------------------------------------------------------- leitura da demo

def _sid(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    return str(v)


def _event(parser, name: str, player: list[str] | None = None) -> pd.DataFrame:
    df = parser.parse_event(name, player=player or [], other=["total_rounds_played", "is_warmup_period"])
    if df.empty:
        return df
    if "is_warmup_period" in df:
        df = df[~df["is_warmup_period"].fillna(False).astype(bool)]
    df = df.copy()
    if "round" in df:  # round_end traz o próprio número (total_rounds_played já foi incrementado)
        df["round"] = df["round"].astype(int)
    else:
        df["round"] = df["total_rounds_played"].fillna(0).astype(int) + 1
    for col in df.columns:
        if col.endswith("steamid"):
            df[col] = df[col].map(_sid)
    return df


def extract(path: str | Path) -> dict[str, pd.DataFrame]:
    """Lê a demo e devolve as tabelas descritas no topo do módulo."""
    from demoparser2 import DemoParser

    path = Path(path)
    demo = path.name
    parser = DemoParser(str(path))
    map_name = parser.parse_header().get("map_name", "?")

    ends = _event(parser, "round_end").sort_values("tick").drop_duplicates("round", keep="last")
    ends = ends[ends["winner"].isin(["T", "CT"])]
    freeze = _event(parser, "round_freeze_end").sort_values("tick").drop_duplicates("round", keep="last")
    freeze = freeze[freeze["round"].isin(ends["round"])]
    freeze_tick = dict(zip(freeze["round"], freeze["tick"]))
    rounds = sorted(set(ends["round"]) & set(freeze_tick))
    ends = ends[ends["round"].isin(rounds)]

    eco = parser.parse_ticks(["team_num", "current_equip_value"], ticks=[int(freeze_tick[r]) for r in rounds])
    eco["steamid"] = eco["steamid"].map(_sid)
    eco["round"] = eco["tick"].map({int(t): r for r, t in freeze_tick.items()})
    eco = eco[eco["team_num"].isin(list(SIDES))].copy()
    eco["side"] = eco["team_num"].map(SIDES)
    side_of = {(r, s): side for r, s, side in zip(eco["round"], eco["steamid"], eco["side"])}
    names = dict(zip(eco["steamid"], eco["name"]))

    def sides(df, who):
        return [side_of.get((r, s)) for r, s in zip(df["round"], df[who])]

    # kills
    props = ["last_place_name", "flash_duration", "velocity_X", "velocity_Y", "active_weapon_name", "health"]
    raw = _event(parser, "player_death", player=props)
    raw = raw.dropna(subset=["attacker_steamid"])
    raw = raw[(raw["attacker_steamid"] != raw["user_steamid"]) & raw["round"].isin(rounds)].copy()
    raw["attacker_side"] = sides(raw, "attacker_steamid")
    raw["victim_side"] = sides(raw, "user_steamid")
    raw = raw[raw["attacker_side"].notna() & (raw["attacker_side"] != raw["victim_side"])]
    kills = pd.DataFrame({
        "demo": demo, "map": map_name, "round": raw["round"], "tick": raw["tick"],
        "t_s": [round((t - freeze_tick[r]) / TICKRATE, 2) for t, r in zip(raw["tick"], raw["round"])],
        "attacker": raw["attacker_steamid"], "attacker_side": raw["attacker_side"],
        "victim": raw["user_steamid"], "victim_side": raw["victim_side"],
        "assister": raw["assister_steamid"] if "assister_steamid" in raw else None,
        "weapon": raw["weapon"], "headshot": raw["headshot"].fillna(False).astype(bool),
        "distance": raw["distance"].round(1),
        "attacker_place": raw["attacker_last_place_name"], "victim_place": raw["user_last_place_name"],
        "victim_weapon": raw["user_active_weapon_name"], "attacker_hp": raw["attacker_health"],
        "victim_blind": raw["user_flash_duration"].fillna(0) > 0,
        "victim_speed": np.hypot(raw["user_velocity_X"].fillna(0), raw["user_velocity_Y"].fillna(0)).round(0),
    })
    kills = mark_trades(kills) if len(kills) else kills.assign(traded=False, is_trade=False, opening=False)

    nades_left = {}
    if len(kills):
        inv = parser.parse_ticks(["inventory"], ticks=sorted({int(t) - 1 for t in kills["tick"]}))
        inv["steamid"] = inv["steamid"].map(_sid)
        for tick, sid, items in zip(inv["tick"], inv["steamid"], inv["inventory"]):
            items = items if isinstance(items, (list, tuple, np.ndarray)) else []
            nades_left[(int(tick) + 1, sid)] = sum(1 for x in items if x in GRENADE_ITEMS)
    kills["victim_nades"] = [nades_left.get((int(t), v), 0) for t, v in zip(kills["tick"], kills["victim"])]

    # dano
    hurts = _event(parser, "player_hurt")
    hurts = hurts.dropna(subset=["attacker_steamid"])
    hurts = hurts[hurts["round"].isin(rounds)].copy()
    hurts["att_side"] = sides(hurts, "attacker_steamid")
    hurts["vic_side"] = sides(hurts, "user_steamid")
    hurts = hurts[hurts["att_side"].notna() & (hurts["att_side"] != hurts["vic_side"])].copy()
    hurts["dmg"] = hurts["dmg_health"].clip(upper=100)

    # tiros e granadas
    fire = _event(parser, "weapon_fire", player=["velocity_X", "velocity_Y", "is_scoped"])
    fire = fire[fire["round"].isin(rounds)]
    nades = fire[fire["weapon"].isin(GRENADE_WEAPONS)]
    guns = fire[~fire["weapon"].isin(NON_GUNS)]
    shots = flag_shots(pd.DataFrame({
        "tick": guns["tick"], "shooter": guns["user_steamid"],
        "weapon": guns["weapon"].str.replace("weapon_", "", regex=False),
        "speed": np.hypot(guns["user_velocity_X"].fillna(0), guns["user_velocity_Y"].fillna(0)),
        "scoped": guns["user_is_scoped"].fillna(False).astype(bool),
    }))

    blinds = _event(parser, "player_blind").dropna(subset=["attacker_steamid"])
    blinds = blinds[blinds["round"].isin(rounds)].copy()
    blinds["att_side"] = sides(blinds, "attacker_steamid")
    blinds["vic_side"] = sides(blinds, "user_steamid")
    strong = blinds[blinds["blind_duration"] >= BLIND_MIN_S]

    # por jogador
    rows = []
    for sid in sorted({s for (_, s) in side_of}):
        my_shots = shots[(shots["shooter"] == sid) & ~shots["weapon"].isin(SHOTGUNS)]
        rifle_first = my_shots[my_shots["first"] & my_shots["weapon"].isin(RIFLES)]
        hits = hurts[(hurts["attacker_steamid"] == sid) & ~hurts["weapon"].isin(SHOTGUNS | NOT_BULLET_DAMAGE)]
        died = kills[kills["victim"] == sid]
        killed = kills[kills["attacker"] == sid]
        opening = kills[kills["opening"]]
        mine_blind = strong[strong["attacker_steamid"] == sid]
        rows.append({
            "demo": demo, "map": map_name, "steamid": sid, "name": names.get(sid, sid), "rounds": len(rounds),
            "kills": len(killed), "deaths": len(died),
            "damage": int(hurts.loc[hurts["attacker_steamid"] == sid, "dmg"].sum()),
            "util_dmg": int(hurts.loc[(hurts["attacker_steamid"] == sid)
                                      & hurts["weapon"].isin(UTILITY_DAMAGE), "dmg"].sum()),
            "gun_shots": len(my_shots), "gun_hits": len(hits), "head_hits": int((hits["hitgroup"] == "head").sum()),
            "rifle_first_shots": len(rifle_first), "rifle_first_moving": int(rifle_first["moving"].sum()),
            "deaths_traded": int(died["traded"].sum()), "deaths_early": int((died["t_s"] < EARLY_DEATH_S).sum()),
            "deaths_blind": int(died["victim_blind"].sum()), "nades_left_at_death": int(died["victim_nades"].sum()),
            "opening_won": int((opening["attacker"] == sid).sum()), "opening_lost": int((opening["victim"] == sid).sum()),
            "trade_kills": int(killed["is_trade"].sum()),
            "flashes": int(((nades["user_steamid"] == sid) & (nades["weapon"] == "weapon_flashbang")).sum()),
            "nades_thrown": int((nades["user_steamid"] == sid).sum()),
            "enemies_flashed": int((mine_blind["vic_side"] != mine_blind["att_side"]).sum()),
            "team_flashed": int(((mine_blind["vic_side"] == mine_blind["att_side"])
                                 & (mine_blind["user_steamid"] != sid)).sum()),
        })
    players = pd.DataFrame(rows)

    shot_table = (shots.assign(first_moving=shots["first"] & shots["moving"])
                  .groupby(["shooter", "weapon"])
                  .agg(shots=("tick", "size"), first_shots=("first", "sum"), first_moving=("first_moving", "sum"))
                  .reset_index().rename(columns={"shooter": "steamid"}))
    shot_table.insert(0, "demo", demo)

    damage = (hurts.groupby(["round", "attacker_steamid"])["dmg"].sum().reset_index()
              .rename(columns={"attacker_steamid": "steamid", "dmg": "damage"}))
    damage.insert(0, "demo", demo)

    return {
        "kills": kills,
        "players": players,
        "shots": shot_table,
        "rounds": pd.DataFrame({"demo": demo, "map": map_name, "round": ends["round"],
                                "winner": ends["winner"], "reason": ends["reason"]}),
        "economy": pd.DataFrame({"demo": demo, "round": eco["round"], "steamid": eco["steamid"],
                                 "side": eco["side"], "equip": eco["current_equip_value"]}),
        "damage": damage,
    }
