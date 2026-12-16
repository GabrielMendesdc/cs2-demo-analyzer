"""Analisa demos de CS2 e gera estatísticas por jogador.

Uso:
    python analisar.py demos/                       # tabela de cada partida
    python analisar.py demos/ --steamid 7656119...  # + histórico, resumo, gráficos e evolução (o que treinar)
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

from cs2stats import coach
from cs2stats.advanced import extract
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


def update_advanced_cache(demos: list[Path], folder: Path) -> None:
    """Extrai as tabelas detalhadas das demos que ainda não estão no cache `folder`."""
    folder.mkdir(parents=True, exist_ok=True)
    tables = coach.load_tables(folder)
    done = set(tables["players"]["demo"]) if not tables["players"].empty else set()
    new = [d for d in demos if d.name not in done]
    if not new:
        return
    acc: dict[str, list[pd.DataFrame]] = {name: [tables[name]] if not tables[name].empty else [] for name in coach.TABLES}
    for demo in new:
        print(f"[detalhes] {demo.name}")
        try:
            for name, df in extract(demo).items():
                acc[name].append(df)
        except Exception as exc:  # uma demo ruim não derruba o lote
            print(f"[erro] detalhes de {demo.name}: {exc}", file=sys.stderr)
    for name, frames in acc.items():
        if frames:
            pd.concat(frames, ignore_index=True).to_csv(folder / f"{name}.csv", index=False)


def demos_seguras_para_apagar(demos: list[Path], partidas: pd.DataFrame,
                              detalhes_players: pd.DataFrame) -> list[Path]:
    """Demos que já estão nos dois caches (`partidas.csv` e `detalhes/players.csv`): apagá-las não perde nada."""
    if (partidas.empty or detalhes_players.empty
            or "demo" not in partidas.columns or "demo" not in detalhes_players.columns):
        return []
    feitas = set(partidas["demo"].dropna()) & set(detalhes_players["demo"].dropna())
    return [demo for demo in demos if demo.name in feitas]


def write_coach_report(all_stats: pd.DataFrame, folder: Path, steamid: str, goals_path: Path,
                       recent: int, out: Path) -> Path | None:
    """Gera `evolucao.md` (metas, o que treinar, comparação com o lobby) e o gráfico das metas."""
    tables = coach.load_tables(folder)
    players = tables["players"]
    if players.empty or not (players["steamid"] == steamid).any():
        return None
    played_at = dict(zip(all_stats["demo"], all_stats["played_at"].astype(str)))
    goals = coach.load_goals(goals_path)
    by_match = coach.kpis_by_match(players, steamid, played_at)
    rounds_df = coach.player_rounds(tables, steamid)
    sides = coach.side_summary(rounds_df)
    map_sides = coach.map_side_summary(rounds_df)
    comparison = coach.lobby_comparison(players, steamid)
    spots = coach.death_spots(tables["kills"], steamid)
    weapons = coach.shots_by_weapon(tables["shots"], steamid)
    goals_df = coach.goals_table(players, rounds_df, steamid, goals, list(by_match["demo"]), recent)
    mine = players[players["steamid"] == steamid]
    text = coach.coach_markdown(
        name=str(mine["name"].iloc[-1]), n_matches=len(by_match), n_rounds=len(rounds_df),
        comparison=comparison, goals_df=goals_df,
        tips_list=coach.tips(comparison, sides, map_sides, spots, weapons),
        sides=sides, map_sides=map_sides, types=coach.round_type_summary(rounds_df),
        impact_dict=coach.impact(rounds_df), clutches=coach.clutch_summary(rounds_df), spots=spots,
        kspots=coach.kill_spots(tables["kills"], steamid), weapons=weapons, recent=recent,
    )
    path = out / "evolucao.md"
    path.write_text(text, encoding="utf-8")
    by_match.round(2).to_csv(out / "evolucao_por_partida.csv", index=False)
    coach.save_kpi_chart(by_match, rounds_df, goals, out)
    return path


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # nomes de jogador com emoji quebram o console do Windows
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("entrada", type=Path, help="arquivo .dem ou pasta com demos")
    ap.add_argument("--steamid", help="seu SteamID64, para gerar o histórico")
    ap.add_argument("--saida", type=Path, default=Path("resultados"))
    ap.add_argument("--metas", type=Path, default=Path("metas.json"), help="arquivo de metas (padrão: metas.json)")
    ap.add_argument("--recentes", type=int, default=5, help="quantas partidas contam como 'recentes' nas metas")
    ap.add_argument("--sem-detalhes", action="store_true", help="não extrai tiros/economia/utilitária (mais rápido)")
    ap.add_argument("--apagar-depois", action="store_true",
                    help="apaga cada .dem que já está salvo nos dois caches (partidas e detalhes)")
    args = ap.parse_args(argv)
    if args.apagar_depois and args.sem_detalhes:
        ap.error("--apagar-depois não combina com --sem-detalhes: os detalhes dessas demos se perderiam")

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
        print("Nenhuma demo pôde ser lida.", file=sys.stderr)
        return 1
    all_stats = pd.concat(frames, ignore_index=True)
    if len(all_stats) == len(known):
        print("Nenhuma demo nova; usando o que já está em cache.")
    else:
        all_stats.to_csv(cache, index=False)
        print(f"\nTabela salva em {cache}")

    details = args.saida / "detalhes"
    if not args.sem_detalhes:
        update_advanced_cache(demos, details)

    if args.apagar_depois:
        players = coach.load_tables(details)["players"]
        seguras = demos_seguras_para_apagar(demos, all_stats, players)
        for demo in seguras:
            demo.unlink()
        mantidas = len(demos) - len(seguras)
        print(f"Apagadas {len(seguras)} demos já salvas no cache"
              + (f"; {mantidas} mantidas (com erro na leitura)" if mantidas else ""))

    if args.steamid:
        hist = player_history(all_stats, args.steamid)
        if hist.empty:
            print(f"SteamID {args.steamid} não aparece nessas demos.", file=sys.stderr)
            return 1
        hist.to_csv(args.saida / "meu_historico.csv", index=False)
        (args.saida / "resumo.md").write_text(summary_markdown(hist), encoding="utf-8")
        charts = save_charts(hist, args.saida)
        print(f"Histórico, resumo.md e {len(charts)} gráficos salvos em {args.saida}")
        report = write_coach_report(all_stats, details, args.steamid, args.metas, args.recentes, args.saida)
        if report:
            print(f"O que treinar e metas: {report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
