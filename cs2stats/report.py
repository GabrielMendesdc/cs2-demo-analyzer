"""Histórico de um jogador ao longo de várias partidas: tabela, resumo e gráficos."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

KEY_METRICS = ["kd", "adr", "hs_pct", "kast_pct", "opening_kills", "opening_deaths", "trade_kills", "utility_damage"]


def player_history(all_stats: pd.DataFrame, steamid: str) -> pd.DataFrame:
    """Linhas de um jogador, uma por partida, em ordem de data."""
    me = all_stats[all_stats["steamid"].astype(str) == str(steamid)]
    return me.sort_values("played_at").reset_index(drop=True)


def by_map(history: pd.DataFrame) -> pd.DataFrame:
    agg = history.groupby("map_name").agg(
        partidas=("demo", "count"),
        adr=("adr", "mean"),
        kd=("kd", "mean"),
        kast_pct=("kast_pct", "mean"),
        hs_pct=("hs_pct", "mean"),
    )
    return agg.round(1).sort_values("partidas", ascending=False)


def summary_markdown(history: pd.DataFrame) -> str:
    name = history["name"].iloc[-1]
    means = history[KEY_METRICS].mean().round(1)
    maps = by_map(history)
    map_table = [
        "| Mapa | " + " | ".join(maps.columns) + " |",
        "|---" * (len(maps.columns) + 1) + "|",
        *[f"| {m} | " + " | ".join(str(v) for v in row) + " |" for m, row in maps.iterrows()],
    ]
    lines = [
        f"# Resumo de {name}",
        "",
        f"Partidas analisadas: {len(history)}",
        "",
        "| Métrica | Média |",
        "|---|---|",
        *[f"| {m} | {means[m]} |" for m in KEY_METRICS],
        "",
        "## Por mapa",
        "",
        *map_table,
        "",
    ]
    return "\n".join(lines)


def save_charts(history: pd.DataFrame, out: Path) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    files = []

    fig, ax = plt.subplots(figsize=(9, 4))
    x = range(1, len(history) + 1)
    ax.plot(x, history["adr"], marker="o", label="ADR")
    ax.plot(x, history["adr"].rolling(5, min_periods=1).mean(), linestyle="--", label="média móvel (5)")
    ax.set_xlabel("partida")
    ax.set_ylabel("ADR")
    ax.set_title("ADR por partida")
    ax.legend()
    fig.tight_layout()
    files.append(out / "adr_por_partida.png")
    fig.savefig(files[-1], dpi=120)
    plt.close(fig)

    maps = by_map(history)
    fig, ax = plt.subplots(figsize=(9, 4))
    maps[["adr", "kast_pct"]].plot.bar(ax=ax)
    ax.set_title("Média por mapa")
    ax.set_xlabel("")
    fig.tight_layout()
    files.append(out / "media_por_mapa.png")
    fig.savefig(files[-1], dpi=120)
    plt.close(fig)

    return files
