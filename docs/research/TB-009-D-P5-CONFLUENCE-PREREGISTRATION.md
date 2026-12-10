# TB-009-D — Pré-registro P5: funil de decisão por confluência

**Estado: DOCUMENTED, aprovado pelo Owner em 2026-12-06 (comentário no PR #36: "aprovo o pré-registro P5 com stop e meta de 3%"), ANTES de qualquer dado.** Vale com o merge. Nenhum preço real foi lido para escrever este documento. Não autoriza conexão, credenciais, ordens nem capital. 2025 continua selado.

**Base:** `develop` @ `90ae5a5` + código da TB-009-B/C ([doc](../implementation/TB-009-BC-CONFLUENCE-ENGINE.md)). Arquitetura: [TB-ARCH-002](../architecture/TB-ARCH-002-CONFLUENCE-DECISION-FUNNEL.md) (D-021).

## 1. Hipótese

Em BTCUSDT e ETHUSDT Spot, entrar **só** quando um gatilho objetivo (pullback de Fibonacci ou rompimento de topo) aparece em regime de alta e é confirmado por pelo menos `k` de 4 componentes independentes tem expectativa positiva depois dos custos, **maior** que a de cada componente isolado e maior que entradas aleatórias com a mesma frequência. A plataforma pode ficar dias sem operar; isso não é falha.

Hipótese nula aceita como resultado válido: nenhum tempo gráfico e nenhuma variante passam. Então a plataforma não opera.

## 2. O que é fixo (literatura, sem ajuste)

| Camada | Peça | Parâmetros fixos | Fonte |
| --- | --- | --- | --- |
| C1 Regime (sempre em 1d) | Tharp G1 + DMI G3 | variação de 91 dias; ATR(20); DMI(14); limiares = **mediana** de 2018-01-01 a 2019-12-31 (calibração), congelados antes do teste | Tharp; apostila Didi |
| C2 Setup | `fib_pullback` | pivô k = 3; níveis 0,382 / 0,5 / 0,618; toque a ±0,25×ATR(14) com fechamento acima; invalidação = fundo da perna; alvo = extensão 1,272 | Fibonacci clássico, com definição ponto-no-tempo |
| C2 Setup | `breakout` | pivô k = 3; fechamento cruza o último topo confirmado; invalidação = último fundo confirmado; alvo = movimento medido | Dow |
| C3 Votos | `dow_k3`, `sma50`, `impulse13` (EMA 13, MACD 12/26/9), `dmi14` | como no código | Dow; Brock/Faber; Elder; Wilder |
| C3 R:R | mínimo **1,0** depois dos custos | alvo pelo menos do tamanho do risco; não é otimizado | — |
| C4 Contexto | desligado neste estudo | notícias dependem da Q5 | — |
| C5 Risco | TB-007-A: 2% por operação, stop 2×ATR(20), trava mensal 6%, −20% a cada −10%; TB-009-A: **máximo 2 entradas por dia**; stop e meta do dia ver seção 5 | provisório (D-018, Q3) | Elder, Faith |
| Saída | fechamento abaixo do último fundo confirmado (k = 3) ou stop do risco | — | Dow |
| Janela da decisão | últimas 300 barras do gatilho | — | — |

## 3. Grade (≤ 12 por tempo gráfico)

`setup ∈ {fib_pullback, breakout, ambos}` × `k ∈ {2, 3}` × `regime ∈ {só UP, UP ou SIDEWAYS}` = **12 variantes**.

Tempos gráficos do gatilho: **15m, 1h, 4h, 1d** (TB-ARCH-002 4.3). Total **48 variantes**. Ledger hoje: N = 28; com esta grade, **N = 76**. Controles e ablações também entram no ledger e somam ao N:

- **Placebo de Fibonacci:** `fib_placebo` (0,45 / 0,55) no lugar de `fib_pullback`, mesmas regras, por tempo gráfico (4).
- **Componente isolado:** cada um dos 4 componentes sozinho (`k = 1`) com o mesmo setup da variante comparada.
- **Nulo aleatório:** entradas aleatórias com a mesma frequência e a mesma forma de stop/alvo (`event_study`), semente 20261206, 1.000 sorteios.
- **Ablação:** só para a melhor variante, retirar um componente de cada vez (4).

## 4. Dados, divisão e custos

- **Dados:** BTCUSDT e ETHUSDT Spot, 15m/1h/4h/1d, 2018-01-01 a 2024-12-31, arquivos públicos de `data.binance.vision` pela CLI da D-012 (anônima, fora de `src/`), com CHECKSUM e as regras de qualidade já usadas.
- **Calibração do regime:** 2018–2019, uma vez. **Teste:** 2020-01-01 a 2024-12-31, segmentos de 90 dias, parâmetros fixos (como D-014).
- **Custos:** base 10 bps de taxa + 5 bps de slippage por lado; estresse adverso 20+15 e severo 40+35. Preenchimento na abertura seguinte.
- **Holdouts selados:** 2025 aberto **uma vez**, só para a configuração final; meses fechados de 2026 como segundo holdout, também uma vez.

## 5. Meta e stop do dia

O Owner delegou em 2026-12-06 a escolha provisória ("você pode escolher os valores da meta por enquanto"). Valores fixados **antes dos dados**, sem otimização, e trocáveis pelo Owner a qualquer momento:

| Entrada | Valor provisório | Por quê |
| --- | --- | --- |
| Stop do dia (y) | **3%** do patrimônio do início do dia UTC | acima do risco de uma operação (2%) e metade da trava mensal (6%): respeita a hierarquia exigida pelo motor; na prática, uma perda cheia por dia |
| Meta do dia (x) | **3%** de lucro realizado no dia → pausa novas entradas | simétrica ao stop; com R:R ≥ 1 e risco de 2%, equivale a ~1,5 operação vencedora; só pausa, nunca força operação |
| Entradas por dia | 2 | já fixado na seção 2 |

O estudo principal roda **sem** meta e stop do dia. Depois, a melhor variante roda **uma vez** com y = 3% e x = 3% (e uma vez só com y = 3%), para medir o efeito de cada trava. Não se testa uma série de valores. Se o Owner informar outros valores, eles substituem estes antes da execução, com registro.

## 6. Portões (todos precisam passar)

| # | Portão | Aceite |
| --- | --- | --- |
| 1 | Setup sozinho (estudo de evento) | média de R > 0, percentil ≥ 0,90 contra o nulo, ≥ 100 eventos somando BTC e ETH; abaixo de 100: INCONCLUSIVE |
| 2 | Fibonacci contra placebo | `fib_pullback` com média de R maior que `fib_placebo` no mesmo tempo gráfico; senão Fibonacci só serve para medir alvo |
| 3 | Regime separa comportamentos | diferença estável de retorno futuro entre regimes em ≥ 2 de 3 subperíodos; duração mediana do regime ≥ 5 barras |
| 4 | Soma dos segmentos | > 0 com custo base **e** com estresse adverso |
| 5 | Contra o melhor componente isolado | Sharpe líquido maior, no mesmo tempo gráfico |
| 6 | Contra o nulo aleatório | Sharpe acima do percentil 90 do nulo de mesma frequência |
| 7 | Deflated Sharpe | ≥ 0,95 com N acumulado do ledger |
| 8 | PBO (CSCV) | < 0,25 no conjunto das 48 variantes |
| 9 | Poder | ≥ 100 operações fora da amostra somando BTC e ETH |
| 10 | Ablação | cada componente retirado piora o resultado; o que não piora sai |
| 11 | Holdouts | 2025 e depois 2026 com soma > 0 e drawdown dentro do motor de risco |

Só depois dos 11 portões a variante vira candidata a **paper trading**, que depende de mandato separado (TB-008). Nunca ordem real sem autorização expressa do Owner.

## 7. Engenharia antes dos dados (TB-009-E)

1. Ampliar o limite do estudo (hoje 512 barras por segmento e 10.000 no total) para caber 4h, 1h e 15m em 2020–2024, sem mudar a aritmética.
2. CLI de estudo de evento e de calibração de regime sobre os arquivos coletados.
3. Coleta 15m/1h/4h pela CLI existente.

## 7.1 Adendo operacional (fixado antes de qualquer dado, TB-009-E)

Detalhes que o texto acima não fixava, decididos no código (`tb009_research.py`) antes de ler preços reais:

- **Estudo de evento (portão 1):** sinais só a partir de 2020-01-01; barras anteriores servem só de aquecimento. Saída na primeira de: invalidação, alvo ou **10 dias corridos** (960 barras de 15m, 240 de 1h, 60 de 4h, 10 de 1d). Stop antes do alvo quando a mesma barra toca os dois. Eventos sem sobreposição. BTC e ETH somados.
- **Falhas da corretora:** meses com velas faltando são aceitos e as faltas são contadas, nunca preenchidas; o histórico é dividido em trechos contínuos e nenhum sinal ou operação atravessa uma falha.
- **Portão 3 (regime):** retorno dos 20 dias seguintes, média em UP maior que em DOWN em pelo menos 2 de 3 subperíodos (2020–21, 2022, 2023–24), duração mediana do regime ≥ 5 barras, por símbolo.
- Cada setup × tempo gráfico entra no ledger (12 registros, placebo incluído como controle).

## 8. Avisos que acompanham todo resultado

`UNVERIFIED_SIDECAR_ORIGIN`, `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`, `IDEALIZED_NEXT_OPEN_FILLS`, `SEGMENTS_RESET_CASH_NOT_COMPOUNDED`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
