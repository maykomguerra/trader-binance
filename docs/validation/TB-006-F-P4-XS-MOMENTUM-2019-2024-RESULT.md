# TB-006-F — Estudo P4: momentum transversal multi-moeda, 2019–2024

**Estado: EXECUTADO EM RUNTIME OFFLINE NA MÁQUINA DO OWNER (2026-12-06). Resultado NEGATIVO: as 6 variantes foram REJEITADAS.** Não é validação de estratégia nem autorização operacional.

**Regras:** [pré-registro](../research/TB-006-F-P4-XS-MOMENTUM-PREREGISTRATION.md) (PR #26, antes de qualquer dado), sem mudança de regra ou parâmetro. **Código:** `develop@ddeeb16` (PRs #27, #28, #32, #33), CLIs `examples/collect_xs_momentum_universe.py` e `examples/research_xs_momentum.py`. Escolhas de implementação e regras de qualidade dos dados: [doc TB-006-F](../implementation/TB-006-F-XS-MOMENTUM-PORTFOLIO.md).

**Fonte desta evidência:** execução feita em outra sessão do projeto, no computador do Owner. O relatório e o resumo da coleta estão versionados e foram relidos por esta sessão: [`data/TB-006-F-report.json`](data/TB-006-F-report.json) e [`data/TB-006-F-collection-report.json`](data/TB-006-F-collection-report.json). O ledger foi verificado aqui: 46 linhas, cadeia SHA-256 íntegra, **28 variantes distintas**.

## Entrada

- **Universo:** 470 pares `*USDT` da listagem congelada, deslistados incluídos; 17.573 arquivos mensais 1d até 2024-12, todos com `.CHECKSUM` conferido; nenhuma falha na coleta.
- **Conjunto de dados:** SHA-256 `eb80468728fd3a9feb02c290ff76251a2bd1b19207bf70fa86fbd0ad42278c34`.
- **Candles descartados pelas regras de qualidade:** 107 `TRUNCATED_CANDLE` e 2 `GHOST_ROW_AFTER_TRUNCATION`, em 99 arquivos (lista no `collection-report`). Cada um conta como dia ausente.
- **Período:** primeira segunda com ≥ 20 elegíveis foi em 2019; o estudo vai de **2019-07-08 a 2024-12-30**, com 22 segmentos de 91 dias. Na primeira decisão havia 34 elegíveis. 2025 continua selado.
- **Plano:** 200 USDT por segmento, custos 10+5 bps e estresses 20+15 e 40+35 bps, motor de risco TB-007-A padrão (`policy_sha256` `956625bb…4260`), N = 28.

## Resultado

| Variante | Soma (USDT) | Adverso | Severo | Sharpe anual | DSR | Segm. > 0 | Pior DD segm. | Compras | Critérios que falharam |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `xsmom_f7_k3` | 119,3 | 63,3 | −1,3 | 0,36 | 0,62 | 11/22 | 20,3% | 466 | 4, 5, 6 |
| `xsmom_f7_k5` | 131,3 | 63,4 | −14,3 | 0,36 | 0,62 | 11/22 | 23,0% | 452 | 4, 5, 6 |
| `xsmom_f14_k3` | 156,0 | 125,2 | 57,1 | 0,43 | 0,68 | 13/22 | 21,0% | 396 | 4, 5, 6, 7 |
| `xsmom_f14_k5` | 178,2 | 122,4 | 48,9 | 0,52 | 0,75 | 12/22 | 20,5% | 373 | 4, 5, 6, 7 |
| `xsmom_f28_k3` | 40,9 | 18,5 | −32,7 | 0,18 | 0,45 | 11/22 | 23,4% | 318 | 4, 5, 6, 7 |
| `xsmom_f28_k5` | 122,5 | 92,3 | 52,9 | 0,38 | 0,64 | 13/22 | 22,6% | 310 | 4, 5, 6, 7 |
| **BTC comprar-e-manter** | **867,1** | | | **0,91** | | | | | |
| Universo em pesos iguais | 634,4 | | | 0,49 | | | | | |

- **PBO = 0,72** entre as 6 variantes (limite 0,25): a variante que parece melhor dentro da amostra tende a ficar abaixo da mediana fora dela.
- **Critério 4:** nenhuma variante superou o Sharpe do BTC. Só `xsmom_f14_k5` (0,52) passou do universo em pesos iguais (0,49).
- **Critério 7 (regimes):** todas perderam na baixa de 2022 (de −55 a −73 USDT). As de 14 e 28 dias também perderam no regime lateral (2019 e 2023).
- **Critérios 3, 8 e 9 passaram:** as 6 têm soma positiva com custo base e com estresse adverso, mais de 30 compras e vizinhança toda positiva. O efeito existe na amostra, mas é pequeno demais diante do BTC e das múltiplas tentativas.

## Leitura

- O motor de risco limitou fortemente a exposição. Quase todas as compras foram **reduzidas** pela regra dos 2% (de 304 a 464 por variante), e muitas foram **recusadas** abaixo do mínimo de 10 USDT (de 86 a 426) ou pela trava mensal de 6% (de 65 a 223). Com stop de 2×ATR em altcoins, cada posição fica perto de 10–15% do patrimônio, e a carteira passa boa parte do tempo em USDT. Isso explica a distância em soma para o BTC, mas **não** explica o Sharpe menor, que já desconta o tamanho da exposição.
- Testar sem o motor de risco, com outro universo ou com outra janela seria **hipótese nova**: exigiria novo pré-registro e somaria tentativas (N > 28). Não recomendo isso agora: o PBO de 0,72 indica que a grade não tem um vencedor estável.
- Nenhuma saída forçada por deslistagem foi usada (0 em todas as variantes). Os stops do motor de risco dispararam de 91 a 99 vezes por variante.

## Decisão proposta

**D-022 (Aprovada pelo Owner em 2026-12-06; numerada D-021 no original, duplicada):** arquivar a família `xs_momentum` (P4) como candidata em diário, sem reotimizar sobre 2019–2024 sem hipótese nova documentada. O holdout 2025 **não** é aberto, porque nenhuma variante passou dos critérios 1 a 9.

## Limites

`ARCHIVE_COMPLETENESS_UNVERIFIED`, `UNVERIFIED_SIDECAR_ORIGIN`, `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`, `DECLARED_SYMBOL_RULES_NOT_HISTORICAL`, `DELISTING_EXIT_PENALTY_ASSUMED`, `SEGMENTS_RESET_CASH_NOT_COMPOUNDED`, `IDEALIZED_NEXT_OPEN_FILLS`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`. As trilhas de auditoria do motor de risco (uma por variante) ficaram na máquina do Owner; o relatório guarda o SHA-256 da cabeça de cada uma.
