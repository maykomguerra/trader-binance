# TB-010-D — Estudo D1b (sinal D1 com carteira de menor giro), 1h 2019–2024

**Estado: EXECUTADO EM RUNTIME OFFLINE NA MÁQUINA DO OWNER (2026-12-06). Resultado NEGATIVO pelos portões: 8 de 8 variantes REJEITADAS, mas perto.** Não é validação de estratégia nem autorização operacional.

**Regras:** [pré-registro D1b](../research/TB-010-D-D1B-PREREGISTRATION.md) (D-029), sem mudança. **Código:** `develop@569f1f0`, `research/run_tb010_d1b.py`. **Relatório:** [`data/TB-010-D-D1B-report.json`](../research/data/TB-010-D-D1B-report.json), relido por esta sessão. **Ledger:** +8 linhas, N = 60. Mesmo conjunto de dados do D1 (`af34de6f…`).

## Resultado (teste fora da amostra, 2020–2024, horizonte 24 h)

| Variante | Sharpe bruto | Sharpe líquido | Retorno total | Queda máx. | Adverso | Severo | Giro | Exposição | DSR | Portões que falharam |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| K3, faixa 6 | 1,41 | 0,90 | +598% | 86% | −64% | −100% | 0,82 | 100% | 0,55 | 1, 2, 3, 4, 6b |
| K3, faixa 6, vol 60% | 1,41 | 0,85 | +427% | 77% | −49% | −100% | 0,65 | 79% | 0,63 | 1, 2, 3, 4, 6b |
| K3, faixa 9 | 1,38 | 1,03 | +1.117% | 79% | +63% | −97% | 0,56 | 100% | 0,66 | 2, 3, 4, 6b |
| K3, faixa 9, vol 60% | 1,38 | 1,11 | +1.056% | 67% | +135% | −90% | 0,44 | 80% | 0,82 | 3, 4 |
| K5, faixa 10 | 1,48 | 1,11 | +1.521% | 77% | +108% | −97% | 0,57 | 100% | 0,72 | 3, 4, 6b |
| K5, faixa 10, vol 60% | 1,48 | 1,19 | +1.329% | 67% | +171% | −90% | 0,46 | 82% | 0,86 | 3, 4 |
| K5, faixa 15 | 1,42 | 1,20 | +2.219% | 81% | +629% | −28% | 0,32 | 100% | 0,78 | 3, 4, 6b |
| K5, faixa 15, vol 60% | 1,42 | 1,22 | +1.396% | 73% | +482% | −12% | 0,26 | 83% | 0,86 | 3, 4 |
| **BTC comprar-e-manter** | | **1,05** | **+891%** | **77%** | | | | | | |

**PBO = 0,40.** Nulo aleatório: p = 0,001 nas 8 variantes.

## Leitura

1. **A hipótese do D1b se confirmou na direção certa:** a faixa de manutenção cortou o giro de 1,1–1,3 para 0,26–0,57 e trouxe o Sharpe líquido de 0,77–0,92 para até 1,22, acima do BTC em 5 das 8 variantes.
2. **Continua não sendo evidência suficiente.** Com N = 60, o Deflated Sharpe máximo foi 0,86 (mínimo 0,95), e o PBO de 0,40 mostra que a melhor variante dentro da amostra não se mantém melhor fora dela. A vantagem sobre o BTC (1,22 contra 1,05) está dentro do que se espera do acaso depois de tantas tentativas.
3. **Risco ainda alto:** quedas máximas de 67% a 86%. Em 2024 todas ficaram muito atrás do BTC (−20% a +15% contra +106% em `K5, faixa 10/15, vol 60%`). Boa parte do ganho veio de 2021 (+400% a +500% contra +63% do BTC).
4. **Custo severo (40 + 35 bps) ainda destrói** a maioria das variantes. Só funciona com custo próximo do da Binance com desconto.

## Decisão

**D-030:** arquivar as 8 variantes D1b como estão. Não ajustar faixa, K, meta de volatilidade ou horizonte sobre 2019–2024: mais ajustes nessa mesma família seriam busca de combinação vencedora. O sinal transversal fica registrado como **o resultado mais promissor do programa até aqui** e pode entrar como componente em outra família, sempre contando no N. O juiz 2025–2026 continua selado.

## Limites

`ASSUMED_AT_TIMESTAMP_NOT_OBSERVED`, `IDEALIZED_NEXT_OPEN_FILLS`, `TRADE_PRICE_NOT_BID_ASK`, `DECLARED_COSTS_NOT_MEASURED`, `NO_MIN_NOTIONAL_CHECK_YET`, `POST_HOC_HYPOTHESIS_COUNTED_IN_N`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
