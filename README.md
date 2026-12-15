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
- `evolucao.md`: **o que treinar**: metas (últimas partidas × anteriores), dicas geradas a partir dos números,
  comparação com os outros jogadores dos mesmos lobbies (percentil), lado CT/TR, mapa, tipo de round,
  impacto da abertura e da troca, clutches, onde você morre e mata, primeiro tiro andando por arma
- `evolucao_metas.png` e `evolucao_por_partida.csv`: cada meta partida a partida
- `detalhes/`: cache da extração detalhada (kills com contexto, tiros, economia, utilitária) de **todos** os
  jogadores; trocar o `--steamid` não relê as demos

Para acompanhar a evolução, é só colocar as demos novas em `demos/` e rodar de novo o mesmo comando: só as novas
são lidas. As metas ficam em `metas.json` (edite os números à vontade); `--recentes N` muda quantas partidas
contam como "recentes" (padrão 5) e `--sem-detalhes` pula a extração detalhada.

A data da partida vem da data de modificação do arquivo `.dem`. Copiar pelo Explorer do Windows mantém essa data;
pelo terminal, use `cp -p` (ou `robocopy`), senão todas as demos ficam com a data da cópia.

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

Métricas de evolução (`evolucao.md`):

| Métrica | Como é calculada |
|---|---|
| 1º tiro andando | primeiro tiro de uma rajada (0,5 s sem atirar antes) com velocidade acima de 34% da máxima da arma, quando o CS2 tira a precisão |
| Precisão / acertos na cabeça | acertos de bala ÷ tiros (sem escopeta, faca e granadas) / acertos na cabeça ÷ acertos |
| Mortes cedo | mortes nos primeiros 25 s depois do freeze time |
| Mortes trocadas | o assassino morreu para um aliado em até 5 s |
| Granadas sobrando | granadas no inventário no momento da morte |
| Flashes | flashes jogadas; inimigos e aliados cegos por mais de 1 s por flash |
| Tipo de round | pistol (rounds 1 e 13), eco (< 1500 de equipamento médio do time), force (< 3800), full |
| Clutch | você ficou sozinho vivo no time contra N inimigos |
| Lobby / percentil | os outros jogadores das mesmas partidas; percentil = % deles que você supera |

## Estrutura

```
analisar.py          linha de comando
cs2stats/parse.py    leitura da demo com demoparser2
cs2stats/metrics.py  métricas (funções puras, testadas)
cs2stats/report.py   histórico, resumo e gráficos
cs2stats/advanced.py extração detalhada (tiros, economia, utilitária, contexto das kills)
cs2stats/coach.py    comparação com o lobby, metas, dicas e evolucao.md
metas.json           metas da evolução (editável)
tests/               pytest
```

## Próximos passos

- Placar e vitória/derrota por partida
- Mortes por posição no mapa (heatmap)
- Notebook ou painel (Streamlit) para o portfólio

Feito com [demoparser2](https://github.com/LaihoE/demoparser).
