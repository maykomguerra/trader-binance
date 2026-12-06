# TB-010-F — Estudo D4 (gestor de exposição BTC/ETH/caixa), 2020–2024

**Estado: EXECUTADO EM RUNTIME OFFLINE NA MÁQUINA DO OWNER (2026-12-06). Resultado NEGATIVO pelos portões: 12 de 12 configurações REJEITADAS. É, porém, a evidência mais forte do programa até aqui.** Não é validação de estratégia nem autorização operacional.

**Regras:** [pré-registro D4](../research/TB-010-F-D4-PREREGISTRATION.md) (D-033), sem mudança. **Código:** `develop@fc7ef7f`, `research/run_tb010_d4.py`. **Relatório:** [`data/TB-010-F-D4-report.json`](../research/data/TB-010-F-D4-report.json), relido por esta sessão. **Ledger:** +12 linhas, N = 73. Conjunto BTCUSDT + ETHUSDT (`0573bd01…`).

## Resultado (2020-01-01 a 2024-12-31, decisão diária)

| Configuração | Sharpe | Retorno | Queda máx. | Adverso | Severo | Exposição | Trocas | DSR | Nulo p | Portões que falharam |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BTC, média 50 | 1,52 | +1.814% | 58% | +1.510% | +1.040% | 57% | 86 | 0,97 | 0,008 | 2, 4, 6a |
| BTC, média 50, vol 50% | 1,48 | +1.026% | 54% | +860% | +600% | 49% | 169 | 0,97 | 0,013 | 2, 4 |
| BTC, média 100 | 1,26 | +992% | 39% | +860% | +630% | 62% | 67 | 0,91 | 0,056 | 3, 4, 5, 6a |
| BTC, média 100, vol 50% | 1,16 | +541% | 37% | +460% | +330% | 54% | 157 | 0,89 | 0,088 | 2, 3, 4, 5 |
| BTC, média 200 | 1,09 | +643% | 64% | +590% | +490% | 62% | 39 | 0,83 | 0,164 | 2, 3, 4, 5, 6a |
| BTC, média 200, vol 50% | 1,10 | +480% | 52% | +440% | +360% | 54% | 132 | 0,86 | 0,172 | 2, 3, 4, 5 |
| BTC+ETH, média 50 | 1,49 | +1.962% | 56% | +1.600% | +1.050% | 58% | 220 | 0,96 | 0,027 | 2, 4 |
| **BTC+ETH, média 50, vol 50%** | **1,49** | **+972%** | **49%** | **+810%** | **+550%** | **46%** | **286** | **0,97** | **0,016** | **2, 4** |
| BTC+ETH, média 100 | 1,10 | +765% | 53% | +640% | +450% | 64% | 175 | 0,81 | 0,286 | 2, 3, 4, 5 |
| BTC+ETH, média 100, vol 50% | 1,19 | +553% | 45% | +470% | +330% | 51% | 254 | 0,90 | 0,144 | 2, 3, 4, 5 |
| BTC+ETH, média 200 | 1,24 | +1.187% | 50% | +1.100% | +950% | 64% | 95 | 0,87 | 0,143 | 2, 3, 4, 5, 6a |
| BTC+ETH, média 200, vol 50% | 1,36 | +823% | 33% | +770% | +660% | 51% | 166 | 0,948 | 0,078 | 3, 4, 5 |
| **BTC comprar-e-manter** | **1,12** | **+1.188%** | **77%** | | | 100% | | | | |

**PBO = 0,49.** Em 2022 (BTC −64%) todas perderam menos: de −51% a 0%.

## Leitura

1. **Primeira família com sinal consistente.** As 12 configurações ficaram positivas até com custo severo (40 + 35 bps), todas caíram menos que o BTC (33% a 64% contra 77%) e todas perderam menos em 2022. As médias de 50 dias tiveram DSR de 0,96 a 0,97 e venceram o nulo aleatório (p de 0,008 a 0,027). Seguir tendência em BTC/ETH é um efeito conhecido e publicado, não algo achado pela busca.
2. **Por que foram rejeitadas.** O portão 2 exige queda ≤ 60% da queda do BTC (≤ 46%). A melhor média de 50 dias ficou em 49%; só as configurações de 100 e 200 dias com meta de volatilidade cabem, mas sem significância no nulo. O PBO de 0,49 mostra que **qual** média é a melhor não se mantém de um período para outro, embora todas sejam boas. Isso é esperado entre configurações tão parecidas, mas o portão foi fixado antes e vale como está.
3. **Custo de oportunidade.** Em anos fortes (2020, 2023, 2024) o filtro fica atrás do BTC, porque sai nas correções. O ganho está na proteção, não em bater o BTC na alta.

## Decisão

**D-034:** arquivar as 12 configurações D4 como estão, sem ajustar médias, meta ou limiar sobre 2020–2024. Com isso, **as quatro famílias do TB-010 terminam sem finalista pelos portões.** O filtro de tendência fica registrado como a melhor evidência do programa. Abrir o juiz 2025–2026 para alguma configuração rejeitada é decisão exclusiva do Owner.

## Limites

`ASSUMED_AT_TIMESTAMP_NOT_OBSERVED`, `IDEALIZED_NEXT_OPEN_FILLS`, `TRADE_PRICE_NOT_BID_ASK`, `DECLARED_COSTS_NOT_MEASURED`, `NO_MIN_NOTIONAL_CHECK_YET`, `TWO_ASSETS_ONLY`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
