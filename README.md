# cs2-demo-analyzer

Análise de dados das minhas partidas de Counter-Strike 2 a partir das demos (GamersClub e Premier).

O script lê arquivos `.dem` depois da partida e calcula, por jogador, as métricas que sites como Leetify e HLTV mostram: ADR, KAST, trocas, duelos de abertura, dano de utilitária e assistências de flash. Com várias demos, ele monta o meu histórico, a média por mapa e gráficos de evolução.

Nada roda junto com o jogo e nenhum arquivo do CS2 é alterado: é só leitura de um arquivo de replay, então não tem risco com VAC nem com o anticheat da GC.

## Como usar

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt

# coloque as demos em demos/
python analisar.py demos/ --steamid SEU_STEAMID64
```

Saídas em `resultados/`:

- `partidas.csv`: todos os jogadores de todas as demos (serve de cache: demo já lida não é relida)
- `meu_historico.csv`: só as minhas linhas, em ordem de data
- `resumo.md`: médias gerais e por mapa
- `adr_por_partida.png` e `media_por_mapa.png`

Onde achar as demos:

- **GamersClub:** página da partida, botão de download da demo (vem compactada; extraia o `.dem`).
- **Premier:** no jogo, aba *Assistir > Suas partidas*, baixe a partida; o arquivo fica em `...\Counter-Strike Global Offensive\game\csgo\replays`.

O SteamID64 é o número de 17 dígitos que aparece no seu perfil da Steam ou em sites como steamid.io.

## Métricas

| Métrica | Como é calculada |
|---|---|
| ADR | dano em inimigos por round, com cada acerto limitado a 100 |
| KAST % | rounds em que teve kill, assistência, sobreviveu ou foi trocado |
| Trade kill | matou, até 5 s depois, quem tinha acabado de matar um companheiro |
| Abertura | primeira kill ou primeira morte do round |
| Dano de utilitária | dano de HE e molotov/incendiária |

Teamkills, suicídios e o aquecimento são ignorados.

## Estrutura

```
analisar.py          linha de comando
cs2stats/parse.py    leitura da demo com demoparser2
cs2stats/metrics.py  métricas (funções puras, testadas)
cs2stats/report.py   histórico, resumo e gráficos
tests/               pytest
```

## Próximos passos

- Placar e vitória/derrota por partida
- Clutches (1vX) e mortes por posição no mapa (heatmap)
- Notebook ou painel (Streamlit) para o portfólio

Feito com [demoparser2](https://github.com/LaihoE/demoparser).
