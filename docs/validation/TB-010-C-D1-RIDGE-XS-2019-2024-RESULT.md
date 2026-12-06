# TB-010-C — Estudo D1 (ridge transversal), 1h 2019–2024

**Estado: EXECUTADO EM RUNTIME OFFLINE NA MÁQUINA DO OWNER (2026-12-06). Resultado NEGATIVO pelos portões: 12 de 12 variantes REJEITADAS.** Não é validação de estratégia nem autorização operacional.

**Regras:** [pré-registro D1](../research/TB-010-C-D1-PREREGISTRATION.md) (D-027), sem mudança. **Código:** `develop@de0cde6`, `research/run_tb010_d1.py`, numpy 2.5.3. **Relatório:** [`data/TB-010-C-D1-report.json`](../research/data/TB-010-C-D1-report.json), relido por esta sessão. **Ledger:** +12 linhas, N = 52.

## Entrada

- 322 moedas, 52.608 horas (2019-01-01 a 2024-12-31), 3.138.957 velas aceitas e 1.151 descartadas pelas regras de qualidade (0,04%); 3.025 arquivos de funding, 291.407 registros. Conjunto `af34de6f…`.
- Teste fora da amostra de 2020 a 2024, com retreino a cada 90 dias.

## Resultado

| Variante | Sharpe antes dos custos | Sharpe líquido | Retorno total | Adverso | Severo | Giro médio por período | DSR |
| --- | --- | --- | --- | --- | --- | --- | --- |
| h4, K3 | 1,75 | −3,31 | −100% | −100% | −100% | 1,68 | 0,00 |
| h4, K5 | 1,69 | −3,40 | −100% | −100% | −100% | 1,55 | 0,00 |
| h24, K3 | 1,55 | 0,77 | +306% | −96% | −100% | 1,27 | 0,00 |
| h24, K5 | 1,63 | 0,92 | +645% | −85% | −100% | 1,09 | 0,00 |
| h168, K3 | 1,03 | 0,93 | +1.249% | +562% | +59% | 1,40 | 0,15 |
| h168, K5 | 0,97 | 0,87 | +705% | +324% | +17% | 1,26 | 0,12 |
| **BTC comprar-e-manter** | | **1,00–1,05** | **+735% a +891%** | | | | |
| Universo em pesos iguais (top 30) | | 0,45–0,56 | −11% a +45% | | | | |

Variantes com filtro BTC: todas piores que as sem filtro (Sharpe líquido de 0,47 a 0,66 em 24 h e 168 h). **PBO = 0,54.**

- **Portão 5 (nulo aleatório) passou nas 12, com p de 0,001 a 0,022.** Antes dos custos, a escolha do modelo é muito melhor que escolher ao acaso entre as mesmas 30 moedas: o Sharpe bruto de 1,55 a 1,75 em 4 h e 24 h fica acima do percentil 95 do nulo (0,73 a 0,88).
- **O custo destrói o resultado.** O modelo troca quase toda a carteira a cada período (giro de 1,1 a 1,7). Em 4 h isso consome tudo; em 24 h o retorno some no estresse adverso.
- **168 h** sobrevive aos custos, mas não supera o Sharpe do BTC, depende muito de 2021 (+1.024% em `h168_k3`) e perde mais que o BTC em 2022 (−78% contra −61%).
- Portão 7: sem a moeda que mais contribuiu (DOGE em 168 h), o retorno continua positivo.

## Leitura

1. **Primeira evidência de habilidade de seleção no programa.** Nas famílias P1 a P4 e no P5, nenhuma variante tinha vencido o acaso de forma clara. Aqui, as 12 vencem antes dos custos. Ainda assim, o efeito em horizonte curto pode estar inflado pela oscilação entre preço de compra e de venda (preço de negociação, não de oferta), então não é prova.
2. **Ganhar no bruto não basta.** A carteira gira demais para o custo de 15 bps por lado, e nenhuma variante passa nos portões 2, 3 e 4.
3. **Hipótese nova, registrada depois de ver este resultado e por isso contada no N:** o mesmo sinal com construção de carteira consciente de custo (manter a moeda enquanto ela continuar entre as melhores, trocar só quando sair de uma faixa maior, rebalancear com menos frequência) e um freio de risco para anos como 2022. Vira o pré-registro D1b, com grade pequena, N somado e os mesmos portões.

## Decisão

**D-028:** arquivar as 12 variantes D1 como estão. Não reotimizar α, indicadores ou horizontes sobre 2019–2024. O sinal é reaproveitado só no D1b, que mexe apenas na construção da carteira e conta no N. O juiz 2025–2026 continua selado.

## Limites

`ASSUMED_AT_TIMESTAMP_NOT_OBSERVED`, `IDEALIZED_NEXT_OPEN_FILLS`, `TRADE_PRICE_NOT_BID_ASK`, `DECLARED_COSTS_NOT_MEASURED`, `NO_MIN_NOTIONAL_CHECK_YET`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`. Aviso do numpy "Mean of empty slice" em horas sem nenhuma moeda elegível (não afeta o resultado: essas horas não têm carteira).
