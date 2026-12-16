# cs2-demo-analyzer

**Descubra o que treinar no Counter-Strike 2 a partir das suas próprias demos.**

O script lê os arquivos `.dem` das suas partidas (Premier, competitivo ou GamersClub) e calcula as métricas que sites
como Leetify e HLTV mostram: ADR, KAST, trocas, duelos de abertura, dano de utilitária. Depois ele vai além dos
números: compara você com os outros jogadores dos mesmos lobbies, aponta onde está perdendo rounds e acompanha
metas partida a partida.

Tudo roda no seu computador, com as suas demos. Nada roda junto com o jogo e nenhum arquivo do CS2 é alterado:
é só a leitura de um arquivo de replay, sem risco com VAC ou com o anticheat da GC.

---

## O que você recebe

Um relatório `resultados/evolucao.md` como este (números de exemplo):

> ## O que treinar
>
> - **TR: pare de abrir round seco.** Você ganhou 11 e perdeu 17 duelos de abertura no TR. Só tome o primeiro
>   duelo com flash ou com um aliado perto para trocar.
> - **Morre cedo demais:** 29% das suas mortes são nos primeiros 25 s (mediana do lobby: 22%).
> - **Use a utilitária antes do duelo:** você morre com 1,10 granadas em média (lobby: 0,89).
> - **Contra-strafe:** 41% dos seus primeiros tiros de rifle saem andando. Piores armas: elite 80%, mac10 73%.
> - **Ponto fraco: de_cache T.** ADR 59 contra 106 no geral.
> - **Pontos fortes (acima de 75% do lobby):** ADR, Acertos na cabeça %.
>
> ## Metas (últimas 5 partidas × anteriores)
>
> | Métrica | Antes | Recente | Meta | Situação | Tendência |
> |---|---|---|---|---|---|
> | Mortes antes de 25 s % | 36.5 | 23.4 | 22 | ❌ falta | melhorou |
> | Flashes por round | 0.33 | 0.24 | 0.4 | ❌ falta | piorou |

E ainda, no mesmo relatório:

- **Você × lobby**: cada métrica com a média e a mediana dos outros jogadores das mesmas partidas e o seu percentil
- **Por lado e por mapa**: CT × TR, rounds ganhos, ADR, aberturas ganhas e perdidas
- **Tipo de round**: pistol, eco, force e full
- **Impacto**: quanto o time ganha quando você abre o round, quando morre trocado, quando morre sozinho
- **Clutches**: 1v1, 1v2... e quantos você ganhou
- **Onde você morre e onde você mata**: lugar do mapa, lado e momento do round
- **Primeiro tiro andando por arma**: se você para antes de atirar

Também saem gráficos (`evolucao_metas.png`, `adr_por_partida.png`, `media_por_mapa.png`) e tabelas em CSV para
quem quiser abrir no Excel.

---

## Instalação

Precisa do [Python](https://www.python.org/downloads/) 3.11 ou mais novo (testado no 3.13).

```powershell
git clone https://github.com/GabrielMendesdc/cs2-demo-analyzer.git
cd cs2-demo-analyzer
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

No Linux ou macOS, troque a ativação por `source .venv/bin/activate`.

---

## Passo a passo

### 1. Baixe as demos

- **Premier / competitivo:** no jogo, aba **Assistir > Suas partidas**, botão de baixar. Se alguém te mandou um
  link `steam://rungame/730/.../+csgo_download_match%20CSGO-xxxxx-...`, abrir o link faz a mesma coisa.
  O arquivo vai para:
  ```
  C:\Program Files (x86)\Steam\steamapps\common\Counter-Strike Global Offensive\game\csgo\replays
  ```
  A Valve só guarda as demos por algumas semanas: baixe logo depois de jogar.
- **GamersClub:** página da partida, botão de download da demo (vem compactada: extraia o `.dem`).

### 2. Copie para a pasta `demos/`

Crie a pasta `demos/` dentro do projeto e copie os `.dem` para ela.

> **Importante:** a data de cada partida vem da data de modificação do arquivo. Copiar pelo Explorer do Windows
> mantém essa data. Pelo terminal, use `robocopy` ou `cp -p`; senão todas as partidas ficam com a data da cópia
> e os gráficos de evolução saem fora de ordem.

### 3. Descubra o seu SteamID64

É o número de 17 dígitos que começa com `7656119`. Dá para ver em [steamid.io](https://steamid.io) colando o link
do seu perfil. Outro jeito: rode o passo 4 sem `--steamid` e procure o seu nome em `resultados/partidas.csv`.

### 4. Rode a análise

```powershell
python analisar.py demos/ --steamid 76561190000000000
```

A primeira vez leva alguns segundos por demo. Abra `resultados/evolucao.md` (o VS Code e o GitHub mostram a
formatação) e comece pela seção **O que treinar**.

### 5. Jogue, baixe as demos novas e rode de novo

O mesmo comando, sempre. Só as demos novas são lidas: o resto vem do cache em `resultados/`. A tabela de metas
compara as últimas partidas com as anteriores e diz se você está melhorando.

Cada demo tem uns 200 MB, mas o que o programa guarda dela no cache tem uns 70 KB. Com `--apagar-depois`, a
demo é apagada assim que entra nos dois caches (`partidas.csv` e `detalhes/`); se der erro na leitura, ela
fica. Duas coisas a lembrar: faça backup da pasta `resultados/`, que passa a ser o único registro, e métricas
criadas no futuro só valem para as demos que ainda existirem.

---

## Opções

| Opção | O que faz |
|---|---|
| `--steamid N` | jogador a analisar; sem ela, só imprime a tabela de cada partida |
| `--saida pasta` | onde salvar os resultados (padrão: `resultados/`) |
| `--metas arquivo` | arquivo de metas (padrão: `metas.json`) |
| `--recentes N` | quantas partidas contam como "recentes" na tabela de metas (padrão: 5) |
| `--sem-detalhes` | não lê os detalhes das demos novas (mais rápido; o `evolucao.md` usa só o que já estiver no cache) |
| `--apagar-depois` | apaga cada `.dem` que já está salvo nos dois caches; as que deram erro ficam (não combina com `--sem-detalhes`) |

Dá para analisar qualquer jogador que apareça nas demos (um amigo, sua conta smurf): é só trocar o `--steamid`.
Para não misturar os relatórios, use uma `--saida` diferente para cada um.

### Metas

As metas ficam em `metas.json`. Edite os números conforme você evolui:

```json
{
  "aberturas_perdidas_tr": {"meta": 1.2},
  "mortes_cedo": {"meta": 22},
  "mortes_trocadas_tr": {"meta": 30},
  "granadas_sobrando": {"meta": 0.8},
  "flashes_round": {"meta": 0.4},
  "tiro_andando": {"meta": 30}
}
```

Chaves disponíveis: `adr`, `precisao`, `cabeca`, `tiro_andando`, `mortes_cedo`, `mortes_trocadas`,
`aberturas_ganhas`, `granadas_sobrando`, `flashes_round`, `flash_eficiencia`, `flash_aliados`, `util_round`,
`trades_round`, `aberturas_perdidas_tr` e `mortes_trocadas_tr`.

---

## Arquivos gerados

Tudo em `resultados/` (fora do git):

| Arquivo | Conteúdo |
|---|---|
| `evolucao.md` | o relatório: o que treinar, metas, você × lobby, lados, mapas, impacto, clutches, lugares, armas |
| `evolucao_metas.png` | um gráfico por meta, partida a partida, com a linha da meta |
| `evolucao_por_partida.csv` | as métricas de cada partida |
| `resumo.md` | médias gerais e por mapa |
| `adr_por_partida.png`, `media_por_mapa.png` | ADR ao longo do tempo e por mapa |
| `partidas.csv` | todos os jogadores de todas as partidas (cache) |
| `meu_historico.csv` | só as suas linhas, em ordem de data |
| `detalhes/` | cache da extração detalhada de todos os jogadores |

---

## Como as métricas são calculadas

| Métrica | Como é calculada |
|---|---|
| ADR | dano em inimigos por round, com cada acerto limitado a 100 |
| KAST % | rounds em que teve kill, assistência, sobreviveu ou foi trocado |
| Abertura | primeira kill ou primeira morte do round |
| Morte trocada / trade kill | quem te matou morreu para um aliado seu em até 5 s / você vingou um aliado em até 5 s |
| Mortes cedo | mortes nos primeiros 25 s depois do fim do freeze time |
| 1º tiro andando | primeiro tiro de uma rajada (0,5 s sem atirar antes) com velocidade acima de 34% da máxima da arma, quando o CS2 tira a precisão |
| Precisão / cabeça | acertos de bala ÷ tiros (sem escopeta, faca e granadas) / acertos na cabeça ÷ acertos |
| Granadas sobrando | granadas no inventário no momento da morte |
| Flashes | flashes jogadas; inimigos e aliados cegos por mais de 1 s, por flash |
| Dano de utilitária | dano de HE e molotov/incendiária |
| Tipo de round | pistol (rounds 1 e 13), eco (equipamento médio do time < 1500), force (< 3800), full |
| Clutch | você ficou sozinho vivo no time contra N inimigos |
| Lobby / percentil | os outros jogadores das mesmas partidas; percentil = % deles que você supera |

Teamkills, suicídios e o aquecimento são ignorados.

**Limitações:** com poucas partidas, os números de um lugar do mapa (3 a 5 mortes) são pistas, não certezas.
O "lobby" é o nível das suas próprias partidas, não uma média global. As dicas são regras simples sobre os números:
servem para apontar onde olhar, não substituem rever a demo.

---

## Para desenvolver

```powershell
pip install -r requirements.txt
python -m pytest
```

```
analisar.py           linha de comando
cs2stats/parse.py     leitura básica da demo (kills, dano, jogadores)
cs2stats/metrics.py   métricas por partida (funções puras, testadas)
cs2stats/report.py    histórico, resumo e gráficos
cs2stats/advanced.py  extração detalhada: tiros, velocidade, economia, utilitária, contexto das kills
cs2stats/coach.py     comparação com o lobby, metas, dicas e evolucao.md
metas.json            metas (editável)
tests/                pytest
```

As funções de cálculo recebem DataFrames e não dependem do parser, então dá para testar sem nenhuma demo.

## Próximos passos

- Placar e vitória/derrota por partida
- Mapa de calor das mortes por posição
- Painel interativo (Streamlit)

---

Feito com [demoparser2](https://github.com/LaihoE/demoparser), que faz o trabalho pesado de ler as demos.

Licença [MIT](LICENSE): use, modifique e distribua à vontade, mantendo o aviso de copyright.
