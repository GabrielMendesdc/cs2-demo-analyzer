"""Analisa demos de CS2 e gera estatísticas por jogador.

Uso:
    python analisar.py demos/                       # tabela de cada partida
    python analisar.py demos/ --steamid 7656119...  # + seu histórico, resumo e gráficos
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from cs2stats.metrics import player_stats
from cs2stats.parse import load_match
from cs2stats.report import player_history, save_charts, summary_markdown

COLS = ["name", "kills", "deaths", "assists", "kd", "adr", "hs_pct", "kast_pct",
        "opening_kills", "opening_deaths", "trade_kills", "utility_damage", "flash_assists"]


def analyze_demo(path: Path) -> pd.DataFrame:
    match = load_match(path)
    stats = player_stats(match.kills, match.hurts, match.roster, match.rounds)
    stats.insert(0, "demo", match.demo)
    stats.insert(1, "map_name", match.map_name)
    stats.insert(2, "rounds", match.rounds)
    stats.insert(3, "played_at", datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="minutes"))
    return stats


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("entrada", type=Path, help="arquivo .dem ou pasta com demos")
    ap.add_argument("--steamid", help="seu SteamID64, para gerar o histórico")
    ap.add_argument("--saida", type=Path, default=Path("resultados"))
    args = ap.parse_args(argv)

    demos = sorted(args.entrada.glob("*.dem")) if args.entrada.is_dir() else [args.entrada]
    if not demos:
        print(f"Nenhuma demo .dem encontrada em {args.entrada}", file=sys.stderr)
        return 1

    args.saida.mkdir(parents=True, exist_ok=True)
    cache = args.saida / "partidas.csv"
    known = pd.read_csv(cache, dtype={"steamid": str}) if cache.exists() else pd.DataFrame(columns=["demo"])
    done = set(known["demo"])

    frames = [known] if not known.empty else []
    for demo in demos:
        if demo.name in done:
            continue
        try:
            stats = analyze_demo(demo)
        except Exception as exc:  # demo corrompida ou de versão antiga não derruba o lote
            print(f"[erro] {demo.name}: {exc}", file=sys.stderr)
            continue
        print(f"\n== {demo.name} · {stats['map_name'].iloc[0]} · {stats['rounds'].iloc[0]} rounds ==")
        print(stats[COLS].to_string(index=False))
        frames.append(stats)

    if not frames:
        print("Nada novo para analisar.")
        return 0
    all_stats = pd.concat(frames, ignore_index=True)
    all_stats.to_csv(cache, index=False)
    print(f"\nTabela salva em {cache}")

    if args.steamid:
        hist = player_history(all_stats, args.steamid)
        if hist.empty:
            print(f"SteamID {args.steamid} não aparece nessas demos.", file=sys.stderr)
            return 1
        hist.to_csv(args.saida / "meu_historico.csv", index=False)
        (args.saida / "resumo.md").write_text(summary_markdown(hist), encoding="utf-8")
        charts = save_charts(hist, args.saida)
        print(f"Histórico, resumo.md e {len(charts)} gráficos salvos em {args.saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
