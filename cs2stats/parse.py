"""Leitura de uma demo de CS2 (.dem) com o demoparser2.

Só lê o arquivo da demo depois da partida: nada roda junto com o jogo.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from demoparser2 import DemoParser

SIDES = {2: "TERRORIST", 3: "CT"}
EVENT_COLS = {"attacker_team_name": "attacker_team", "user_team_name": "user_team"}


@dataclass
class Match:
    demo: str
    map_name: str
    rounds: int
    kills: pd.DataFrame
    hurts: pd.DataFrame
    roster: pd.DataFrame


def _event(parser: DemoParser, name: str) -> pd.DataFrame:
    df = parser.parse_event(name, player=["team_name"], other=["total_rounds_played", "is_warmup_period"])
    if df.empty:
        return df
    df = df.rename(columns=EVENT_COLS)
    if "is_warmup_period" in df:
        df = df[~df["is_warmup_period"].fillna(False).astype(bool)]
    df = df.copy()
    df["round"] = df["total_rounds_played"].fillna(0).astype(int) + 1
    for col in ("attacker_steamid", "user_steamid", "assister_steamid"):
        if col in df:
            df[col] = df[col].map(lambda v: None if pd.isna(v) else str(v))
    return df


def load_match(path: str | Path) -> Match:
    path = Path(path)
    parser = DemoParser(str(path))
    header = parser.parse_header()

    kills = _event(parser, "player_death")
    hurts = _event(parser, "player_hurt")
    for col, default in (("assister_steamid", None), ("assistedflash", False), ("headshot", False)):
        if col not in kills:
            kills[col] = default

    ends = parser.parse_event("round_end", other=["is_warmup_period"])
    if "is_warmup_period" in ends:
        ends = ends[~ends["is_warmup_period"].fillna(False).astype(bool)]
    rounds = int(ends["tick"].nunique()) if not ends.empty else int(kills["round"].max())

    info = parser.parse_player_info()
    roster = pd.DataFrame({
        "steamid": info["steamid"].astype(str),
        "name": info["name"],
        "team": info["team_number"].map(SIDES).fillna("?"),
    })
    roster = roster[roster["steamid"].isin(set(kills["attacker_steamid"]) | set(kills["user_steamid"]))]

    return Match(
        demo=path.name,
        map_name=header.get("map_name", "?"),
        rounds=rounds,
        kills=kills,
        hurts=hurts,
        roster=roster.drop_duplicates("steamid").reset_index(drop=True),
    )
