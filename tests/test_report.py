import pandas as pd

from cs2stats.report import by_map, player_history, save_charts, summary_markdown


def _all_stats():
    base = {"name": "Gabriel", "kd": 1.0, "hs_pct": 50.0, "opening_kills": 1, "opening_deaths": 1,
            "trade_kills": 1, "utility_damage": 20}
    rows = [
        {**base, "steamid": "1", "demo": "c.dem", "map_name": "de_mirage", "played_at": "2026-12-03", "adr": 90, "kast_pct": 80},
        {**base, "steamid": "1", "demo": "a.dem", "map_name": "de_mirage", "played_at": "2026-12-01", "adr": 70, "kast_pct": 60},
        {**base, "steamid": "1", "demo": "b.dem", "map_name": "de_inferno", "played_at": "2026-12-02", "adr": 80, "kast_pct": 70},
        {**base, "steamid": "2", "demo": "a.dem", "map_name": "de_mirage", "played_at": "2026-12-01", "adr": 10, "kast_pct": 10},
    ]
    return pd.DataFrame(rows)


def test_history_is_mine_and_ordered():
    hist = player_history(_all_stats(), "1")
    assert list(hist["demo"]) == ["a.dem", "b.dem", "c.dem"]


def test_by_map_means():
    maps = by_map(player_history(_all_stats(), "1"))
    assert maps.loc["de_mirage", "partidas"] == 2
    assert maps.loc["de_mirage", "adr"] == 80.0


def test_summary_and_charts(tmp_path):
    hist = player_history(_all_stats(), "1")
    md = summary_markdown(hist)
    assert "Partidas analisadas: 3" in md and "de_inferno" in md
    files = save_charts(hist, tmp_path)
    assert all(f.exists() and f.stat().st_size > 0 for f in files)
