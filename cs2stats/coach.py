"""O que treinar: compara um jogador com os lobbies, acompanha metas e gera dicas.

Trabalha sobre as tabelas de `advanced.extract` (uma linha por demo em cada tabela),
então serve para qualquer SteamID que apareça nas demos.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from cs2stats.advanced import clutch_size

TABLES = ["kills", "players", "shots", "rounds", "economy", "damage"]
ID_COLS = ["steamid", "attacker", "victim", "assister"]

# key, rótulo, direção boa ("higher", "lower" ou None), numerador, denominador, escala
KPIS = [
    ("adr", "ADR", "higher", ["damage"], ["rounds"], 1),
    ("precisao", "Precisão (% dos tiros que acertam)", "higher", ["gun_hits"], ["gun_shots"], 100),
    ("cabeca", "Acertos na cabeça %", "higher", ["head_hits"], ["gun_hits"], 100),
    ("tiro_andando", "1º tiro de rifle andando %", "lower", ["rifle_first_moving"], ["rifle_first_shots"], 100),
    ("mortes_cedo", "Mortes antes de 25 s %", "lower", ["deaths_early"], ["deaths"], 100),
    ("mortes_trocadas", "Mortes trocadas %", "higher", ["deaths_traded"], ["deaths"], 100),
    ("aberturas_ganhas", "Aberturas ganhas %", "higher", ["opening_won"], ["opening_won", "opening_lost"], 100),
    ("aberturas_por_round", "Duelos de abertura por round", None, ["opening_won", "opening_lost"], ["rounds"], 1),
    ("granadas_sobrando", "Granadas sobrando ao morrer", "lower", ["nades_left_at_death"], ["deaths"], 1),
    ("flashes_round", "Flashes por round", "higher", ["flashes"], ["rounds"], 1),
    ("flash_eficiencia", "Inimigos cegos por flash", "higher", ["enemies_flashed"], ["flashes"], 1),
    ("flash_aliados", "Aliados cegos por flash", "lower", ["team_flashed"], ["flashes"], 1),
    ("util_round", "Dano de utilitária por round", "higher", ["util_dmg"], ["rounds"], 1),
    ("trades_round", "Trade kills por round", "higher", ["trade_kills"], ["rounds"], 1),
]
KPI_LABEL = {k[0]: k[1] for k in KPIS}
KPI_BETTER = {k[0]: k[2] for k in KPIS}

# métricas extras, calculadas a partir dos rounds do jogador
EXTRA = {
    "aberturas_perdidas_tr": ("Aberturas perdidas no TR por partida", "lower"),
    "mortes_trocadas_tr": ("Mortes trocadas no TR %", "higher"),
}

DEFAULT_GOALS = {
    "aberturas_perdidas_tr": {"meta": 1.2},
    "mortes_cedo": {"meta": 22},
    "mortes_trocadas_tr": {"meta": 30},
    "granadas_sobrando": {"meta": 0.8},
    "flashes_round": {"meta": 0.4},
    "tiro_andando": {"meta": 30},
}


# ---------------------------------------------------------------- entrada

def load_tables(folder: Path) -> dict[str, pd.DataFrame]:
    tables = {}
    for name in TABLES:
        path = Path(folder) / f"{name}.csv"
        if path.exists():
            df = pd.read_csv(path, dtype={c: "string" for c in ID_COLS}, low_memory=False)
            for c in ID_COLS:
                if c in df:
                    df[c] = df[c].astype(object).where(df[c].notna(), None)
            tables[name] = df
        else:
            tables[name] = pd.DataFrame()
    return tables


def load_goals(path: Path | None) -> dict:
    goals = {k: dict(v) for k, v in DEFAULT_GOALS.items()}
    if path and Path(path).exists():
        goals.update(json.loads(Path(path).read_text(encoding="utf-8")))
    return goals


# ---------------------------------------------------------------- KPIs

def _div(num: float, den: float) -> float:
    return num / den if den else np.nan


def kpi_values(players: pd.DataFrame) -> pd.Series:
    """KPIs a partir das somas das colunas de `players` (uma ou várias linhas)."""
    s = players.sum(numeric_only=True) if len(players) else pd.Series(dtype=float)
    out = {}
    for key, _, _, num, den, scale in KPIS:
        n = sum(float(s.get(c, 0)) for c in num)
        d = sum(float(s.get(c, 0)) for c in den)
        out[key] = scale * _div(n, d)
    return pd.Series(out, dtype=float)


def _percentile(mine: float, others: pd.Series, better: str | None) -> float:
    others = others.dropna()
    if np.isnan(mine) or others.empty:
        return np.nan
    beaten = (others > mine) if better == "lower" else (others < mine)
    return round(100 * beaten.mean())


def lobby_comparison(players: pd.DataFrame, steamid: str) -> pd.DataFrame:
    """Você × outros jogadores das mesmas partidas, com percentil."""
    demos = players.loc[players["steamid"] == steamid, "demo"].unique()
    pool = players[players["demo"].isin(demos)]
    me = pool[pool["steamid"] == steamid]
    others = pool[pool["steamid"] != steamid]
    per_player = pd.DataFrame({sid: kpi_values(g) for sid, g in others.groupby("steamid")}).T
    mine, lobby = kpi_values(me), kpi_values(others)
    rows = []
    for key, label, better, *_ in KPIS:
        col = per_player[key] if key in per_player else pd.Series(dtype=float)
        rows.append({
            "Métrica": label, "Você": mine[key], "Lobby": lobby[key],
            "Mediana do lobby": col.median() if len(col) else np.nan,
            "Percentil": _percentile(mine[key], col, better),
        })
    return pd.DataFrame(rows).set_index("Métrica").round(2)


def kpis_by_match(players: pd.DataFrame, steamid: str, played_at: dict[str, str]) -> pd.DataFrame:
    rows = []
    for demo, g in players[players["steamid"] == steamid].groupby("demo"):
        rows.append({"demo": demo, "map": g["map"].iloc[0], "played_at": played_at.get(demo, ""),
                     **kpi_values(g).to_dict()})
    if not rows:
        return pd.DataFrame(columns=["demo", "map", "played_at", *KPI_LABEL])
    return pd.DataFrame(rows).sort_values(["played_at", "demo"]).reset_index(drop=True)


# ---------------------------------------------------------------- rounds

def round_type(round_no: int, team_equip: float) -> str:
    if round_no in (1, 13):
        return "pistol"
    if team_equip < 1500:
        return "eco"
    if team_equip < 3800:
        return "force"
    return "full"


def player_rounds(tables: dict[str, pd.DataFrame], steamid: str) -> pd.DataFrame:
    """Uma linha por round jogado por `steamid`, com resultado, economia e o que ele fez."""
    eco, kills = tables["economy"], tables["kills"]
    if eco.empty:
        return pd.DataFrame()
    winners = {(d, r): w for d, r, w in zip(tables["rounds"]["demo"], tables["rounds"]["round"], tables["rounds"]["winner"])}
    maps = dict(zip(tables["rounds"]["demo"], tables["rounds"]["map"]))
    dmg = tables["damage"]
    dmg = dmg[dmg["steamid"] == steamid].groupby(["demo", "round"])["damage"].sum().to_dict() if len(dmg) else {}
    kills_by_round = {key: g for key, g in kills.groupby(["demo", "round"])} if len(kills) else {}
    eco_by_round = {key: g for key, g in eco.groupby(["demo", "round"])}

    rows = []
    for (demo, rnd), e in eco_by_round.items():
        mine = e[e["steamid"] == steamid]
        if mine.empty:
            continue
        side = mine["side"].iloc[0]
        team = e[e["side"] == side]
        enemy = e[e["side"] != side]
        rk = kills_by_round.get((demo, rnd), pd.DataFrame(columns=["tick", "attacker", "victim", "victim_side",
                                                                   "traded", "opening"]))
        my_k = rk[rk["attacker"] == steamid]
        my_d = rk[rk["victim"] == steamid]
        rows.append({
            "demo": demo, "map": maps.get(demo, "?"), "round": int(rnd), "side": side,
            "won": winners.get((demo, rnd)) == side,
            "type": round_type(int(rnd), team["equip"].mean()),
            "my_equip": int(mine["equip"].iloc[0]), "team_equip": round(team["equip"].mean()),
            "kills": len(my_k), "died": len(my_d) > 0, "traded": bool(my_d["traded"].any()),
            "damage": int(dmg.get((demo, rnd), 0)),
            "opening_kill": bool(my_k["opening"].any()), "opening_death": bool(my_d["opening"].any()),
            "clutch_vs": clutch_size(rk, steamid, side, len(team), len(enemy)),
        })
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values(["demo", "round"]).reset_index(drop=True)


def _round_agg(g: pd.DataFrame) -> pd.Series:
    return pd.Series({
        "rounds": len(g),
        "vitorias_pct": 100 * g["won"].mean(),
        "adr": g["damage"].mean(),
        "kills_por_round": g["kills"].mean(),
        "sobrevivencia_pct": 100 * (1 - g["died"].mean()),
        "aberturas_ganhas": int(g["opening_kill"].sum()),
        "aberturas_perdidas": int(g["opening_death"].sum()),
    })


def _summary(r: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    if r.empty:
        return pd.DataFrame()
    rows = {(key if len(by) > 1 else key[0]): _round_agg(g) for key, g in r.groupby(by)}
    out = pd.DataFrame(rows).T
    if len(by) > 1:
        out.index.names = by
    else:
        out.index.name = by[0]
    return out.astype({"rounds": int, "aberturas_ganhas": int, "aberturas_perdidas": int}).round(1)


def side_summary(r: pd.DataFrame) -> pd.DataFrame:
    return _summary(r, ["side"])


def map_side_summary(r: pd.DataFrame) -> pd.DataFrame:
    return _summary(r, ["map", "side"])


def round_type_summary(r: pd.DataFrame) -> pd.DataFrame:
    out = _summary(r, ["type"])
    if out.empty:
        return out
    out["equip_medio"] = r.groupby("type")["my_equip"].mean().round(0)
    return out.drop(columns=["aberturas_ganhas", "aberturas_perdidas"])


def impact(r: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """% de vitória do round conforme a abertura e conforme como o round terminou para você."""
    if r.empty:
        return {"abertura": pd.DataFrame(), "fim": pd.DataFrame()}
    opening = np.select([r["opening_kill"], r["opening_death"]], ["você matou", "você morreu"], "outros")
    end = np.select([~r["died"], r["traded"]], ["vivo", "morreu trocado"], "morreu sem troca")

    def table(labels):
        g = r.assign(situacao=labels).groupby("situacao")["won"]
        return pd.DataFrame({"rounds": g.size(), "vitorias_pct": (100 * g.mean()).round(1)})

    return {"abertura": table(opening), "fim": table(end)}


def clutch_summary(r: pd.DataFrame) -> pd.DataFrame:
    if r.empty or r["clutch_vs"].isna().all():
        return pd.DataFrame()
    c = r.dropna(subset=["clutch_vs"]).astype({"clutch_vs": int})
    out = c.groupby("clutch_vs")["won"].agg(situacoes="size", ganhos="sum")
    out.index = [f"1v{n}" for n in out.index]
    return out


def extra_values(r: pd.DataFrame) -> pd.Series:
    if r.empty:
        return pd.Series({k: np.nan for k in EXTRA}, dtype=float)
    t = r[r["side"] == "T"]
    died_t = t[t["died"]]
    return pd.Series({
        "aberturas_perdidas_tr": _div(float(t["opening_death"].sum()), r["demo"].nunique()),
        "mortes_trocadas_tr": 100 * _div(float(died_t["traded"].sum()), len(died_t)),
    }, dtype=float)


# ---------------------------------------------------------------- lugares e armas

def death_spots(kills: pd.DataFrame, steamid: str, top: int = 10) -> pd.DataFrame:
    d = kills[kills["victim"] == steamid]
    if d.empty:
        return pd.DataFrame()
    out = d.groupby(["map", "victim_side", "victim_place"]).agg(
        mortes=("tick", "size"), trocadas=("traded", "sum"), aberturas=("opening", "sum"),
        tempo_mediano=("t_s", "median"))
    out.index.names = ["map", "side", "lugar"]
    return out.sort_values(["mortes", "aberturas"], ascending=False).head(top).round(1)


def kill_spots(kills: pd.DataFrame, steamid: str, top: int = 10) -> pd.DataFrame:
    k = kills[kills["attacker"] == steamid]
    if k.empty:
        return pd.DataFrame()
    out = k.groupby(["map", "attacker_side", "attacker_place"]).agg(kills=("tick", "size"), aberturas=("opening", "sum"))
    out.index.names = ["map", "side", "lugar"]
    return out.sort_values(["kills", "aberturas"], ascending=False).head(top)


def shots_by_weapon(shots: pd.DataFrame, steamid: str, min_first: int = 5) -> pd.DataFrame:
    s = shots[shots["steamid"] == steamid]
    if s.empty:
        return pd.DataFrame()
    g = s.groupby("weapon")[["first_shots", "first_moving"]].sum()
    g = g[g["first_shots"] >= min_first]
    out = pd.DataFrame({"primeiros_tiros": g["first_shots"],
                        "andando_pct": (100 * g["first_moving"] / g["first_shots"]).round(1)})
    return out.sort_values("primeiros_tiros", ascending=False)


# ---------------------------------------------------------------- metas

def _goal_value(key: str, players: pd.DataFrame, rounds_df: pd.DataFrame) -> float:
    if key in KPI_LABEL:
        return float(kpi_values(players)[key])
    return float(extra_values(rounds_df)[key])


def goals_table(players: pd.DataFrame, rounds_df: pd.DataFrame, steamid: str, goals: dict,
                match_order: list[str], recent: int = 5) -> pd.DataFrame:
    """Cada meta: valor nas partidas anteriores, nas últimas `recent`, situação e tendência."""
    mine = players[players["steamid"] == steamid]
    recent_demos = set(match_order[-recent:])
    before_demos = set(match_order[:-recent]) if len(match_order) > recent else set()

    def only(df: pd.DataFrame, demos: set) -> pd.DataFrame:
        return df[df["demo"].isin(demos)] if "demo" in df else df

    rows = []
    for key, cfg in goals.items():
        if key in KPI_LABEL:
            label, better = KPI_LABEL[key], KPI_BETTER[key]
        elif key in EXTRA:
            label, better = EXTRA[key]
        else:
            continue
        meta = float(cfg["meta"])
        now = _goal_value(key, only(mine, recent_demos), only(rounds_df, recent_demos))
        before = _goal_value(key, only(mine, before_demos), only(rounds_df, before_demos)) if before_demos else np.nan
        ok = (now <= meta) if better == "lower" else (now >= meta)
        if np.isnan(before) or np.isnan(now):
            trend = "—"
        elif np.isclose(before, now):
            trend = "igual"
        else:
            improved = (now < before) if better == "lower" else (now > before)
            trend = "melhorou" if improved else "piorou"
        rows.append({"Métrica": label, "Antes": before, "Recente": now, "Meta": meta,
                     "Situação": "—" if np.isnan(now) else ("✅ atingida" if ok else "❌ falta"),
                     "Tendência": trend})
    return pd.DataFrame(rows).set_index("Métrica").round(2) if rows else pd.DataFrame()


# ---------------------------------------------------------------- dicas

def _fmt(v: float, nd: int = 1) -> str:
    return "—" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:.{nd}f}".replace(".", ",")


def tips(comparison: pd.DataFrame, sides: pd.DataFrame, map_sides: pd.DataFrame, spots: pd.DataFrame,
         weapons: pd.DataFrame) -> list[str]:
    """Regras simples que viram frases com os números do jogador."""
    out = []
    cmp = comparison

    def val(label, col="Você"):
        return float(cmp.loc[label, col]) if label in cmp.index else np.nan

    if "T" in sides.index:
        won, lost = int(sides.loc["T", "aberturas_ganhas"]), int(sides.loc["T", "aberturas_perdidas"])
        if won + lost >= 5 and lost > 1.3 * won:
            out.append(f"**TR: pare de abrir round seco.** Você ganhou {won} e perdeu {lost} duelos de abertura no TR. "
                       "Só tome o primeiro duelo com flash ou com um aliado perto para trocar.")
    me, med = val("Mortes antes de 25 s %"), val("Mortes antes de 25 s %", "Mediana do lobby")
    if me > med + 5:
        out.append(f"**Morre cedo demais:** {_fmt(me, 0)}% das suas mortes são nos primeiros 25 s "
                   f"(mediana do lobby: {_fmt(med, 0)}%).")
    me = val("Mortes trocadas %")
    if me < 15:
        out.append(f"**Seja trocável:** só {_fmt(me, 0)}% das suas mortes foram vingadas. "
                   "Jogue a ~1 s de um aliado e avise antes de dar o peek.")
    nades, nades_med = val("Granadas sobrando ao morrer"), val("Granadas sobrando ao morrer", "Mediana do lobby")
    fl, fl_med = val("Flashes por round"), val("Flashes por round", "Mediana do lobby")
    if nades > nades_med and fl < fl_med:
        out.append(f"**Use a utilitária antes do duelo:** você morre com {_fmt(nades, 2)} granadas em média "
                   f"(lobby: {_fmt(nades_med, 2)}) e joga {_fmt(fl, 2)} flash por round (lobby: {_fmt(fl_med, 2)}).")
    me = val("1º tiro de rifle andando %")
    if me > 30:
        bad = [f"{w} {_fmt(p, 0)}%" for w, p in weapons["andando_pct"].items() if p > 50] if len(weapons) else []
        extra = f" Piores armas: {', '.join(bad)}." if bad else ""
        out.append(f"**Contra-strafe:** {_fmt(me, 0)}% dos seus primeiros tiros de rifle saem andando.{extra}")
    if len(sides) and len(map_sides):
        general = (sides["adr"] * sides["rounds"]).sum() / sides["rounds"].sum()
        for (mapa, side), row in map_sides.iterrows():
            if row["rounds"] >= 10 and row["adr"] < 0.7 * general:
                out.append(f"**Ponto fraco: {mapa} {side}.** ADR {_fmt(row['adr'], 0)} contra {_fmt(general, 0)} no geral "
                           f"({int(row['aberturas_ganhas'])} aberturas ganhas × {int(row['aberturas_perdidas'])} perdidas).")
    if len(spots):
        for (mapa, side, lugar), row in spots.iterrows():
            if row["mortes"] >= 3 and row["aberturas"] >= 0.6 * row["mortes"]:
                out.append(f"**{mapa} {side}, {lugar}:** {int(row['mortes'])} mortes, {int(row['aberturas'])} na abertura, "
                           f"por volta de {_fmt(row['tempo_mediano'], 0)} s. Mude o tempo ou o jeito de chegar ali.")
    strong = [label for label in cmp.index if cmp.loc[label, "Percentil"] >= 75]
    if strong:
        out.append("**Pontos fortes (acima de 75% do lobby):** " + ", ".join(strong) + ".")
    return out


# ---------------------------------------------------------------- relatório

def _cell(v) -> str:
    if isinstance(v, (float, np.floating)):
        return "—" if np.isnan(v) else f"{v:.2f}".rstrip("0").rstrip(".")
    return "—" if v is None else str(v)


def _md_table(df: pd.DataFrame) -> str:
    if df is None or df.empty:
        return "_sem dados_"
    idx_names = [n or "" for n in df.index.names]
    head = idx_names + [str(c) for c in df.columns]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for key, row in df.iterrows():
        keys = key if isinstance(key, tuple) else (key,)
        lines.append("| " + " | ".join([_cell(k) for k in keys] + [_cell(v) for v in row]) + " |")
    return "\n".join(lines)


def coach_markdown(name: str, n_matches: int, n_rounds: int, comparison: pd.DataFrame, goals_df: pd.DataFrame,
                   tips_list: list[str], sides: pd.DataFrame, map_sides: pd.DataFrame, types: pd.DataFrame,
                   impact_dict: dict[str, pd.DataFrame], clutches: pd.DataFrame, spots: pd.DataFrame,
                   kspots: pd.DataFrame, weapons: pd.DataFrame, recent: int) -> str:
    parts = [
        f"# Evolução — {name}",
        "",
        f"{n_matches} partidas, {n_rounds} rounds. Lobby = os outros jogadores dessas mesmas partidas. "
        "Percentil = % do lobby que você supera. Números de um lugar do mapa com 3–5 mortes são pistas, não certezas.",
        "",
        f"## Metas (últimas {recent} partidas × anteriores)",
        "",
        "Edite as metas em `metas.json` na raiz do projeto.",
        "",
        _md_table(goals_df),
        "",
        "## O que treinar",
        "",
        *([f"- {t}" for t in tips_list] or ["_nenhum alerta com os dados atuais_"]),
        "",
        "## Você × lobby", "", _md_table(comparison), "",
        "## Por lado", "", _md_table(sides), "",
        "## Por mapa e lado", "", _md_table(map_sides), "",
        "## Tipo de round", "", _md_table(types), "",
        "## Impacto no round", "",
        "Vitória do time conforme a abertura do round:", "", _md_table(impact_dict.get("abertura")), "",
        "Vitória do time conforme como o round acabou para você:", "", _md_table(impact_dict.get("fim")), "",
        "## Clutches", "", _md_table(clutches), "",
        "## Onde você morre", "", _md_table(spots), "",
        "## Onde você mata", "", _md_table(kspots), "",
        "## Primeiro tiro andando por arma", "",
        "Andando = acima de 34% da velocidade máxima da arma (o tiro perde precisão).", "",
        _md_table(weapons), "",
    ]
    return "\n".join(parts)


def save_kpi_chart(by_match: pd.DataFrame, rounds_df: pd.DataFrame, goals: dict, out: Path) -> Path | None:
    """Um gráfico por meta: valor por partida, média móvel de 3 e a linha da meta."""
    series = {}
    for key, cfg in goals.items():
        if key in KPI_LABEL and key in by_match:
            series[key] = (KPI_LABEL[key], by_match[key].astype(float).tolist(), cfg["meta"])
        elif key in EXTRA and len(rounds_df):
            vals = [float(extra_values(rounds_df[rounds_df["demo"] == d])[key]) for d in by_match["demo"]]
            series[key] = (EXTRA[key][0], vals, cfg["meta"])
    if not series:
        return None

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cols = min(3, len(series))
    rows = -(-len(series) // cols)
    fig, axes = plt.subplots(rows, cols, figsize=(4.2 * cols, 3.2 * rows), squeeze=False)
    for ax, (label, vals, meta) in zip(axes.flat, series.values()):
        x = range(1, len(vals) + 1)
        ax.plot(x, vals, marker="o", linewidth=1)
        ax.plot(x, pd.Series(vals).rolling(3, min_periods=1).mean(), linestyle="--")
        ax.axhline(meta, color="gray", linewidth=1, linestyle=":")
        ax.set_title(label, fontsize=9)
        ax.set_xlabel("partida", fontsize=8)
        ax.tick_params(labelsize=8)
    for ax in list(axes.flat)[len(series):]:
        ax.axis("off")
    fig.tight_layout()
    path = Path(out) / "evolucao_metas.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path
