from __future__ import annotations

from pathlib import Path

import pandas as pd

from analisar import demos_seguras_para_apagar


def test_demo_present_in_both_dataframes_is_safe() -> None:
    demos = [Path("demos/a.dem"), Path("demos/b.dem")]
    partidas = pd.DataFrame({"demo": ["a.dem"]})
    detalhes_players = pd.DataFrame({"demo": ["a.dem"]})

    assert demos_seguras_para_apagar(demos, partidas, detalhes_players) == [Path("demos/a.dem")]


def test_demo_present_only_in_partidas_is_not_safe() -> None:
    demos = [Path("demos/a.dem")]
    partidas = pd.DataFrame({"demo": ["a.dem"]})
    detalhes_players = pd.DataFrame({"demo": ["outra.dem"]})

    assert demos_seguras_para_apagar(demos, partidas, detalhes_players) == []


def test_empty_detalhes_players_returns_empty_list() -> None:
    demos = [Path("demos/a.dem")]
    partidas = pd.DataFrame({"demo": ["a.dem"]})

    assert demos_seguras_para_apagar(demos, partidas, pd.DataFrame()) == []


def test_preserves_input_order() -> None:
    demos = [Path("demos/c.dem"), Path("demos/a.dem"), Path("demos/b.dem")]
    partidas = pd.DataFrame({"demo": ["a.dem", "b.dem", "c.dem"]})
    detalhes_players = pd.DataFrame({"demo": ["b.dem", "c.dem"]})

    assert demos_seguras_para_apagar(demos, partidas, detalhes_players) == [
        Path("demos/c.dem"),
        Path("demos/b.dem"),
    ]
