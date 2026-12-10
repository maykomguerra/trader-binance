# TB-010-D — Pré-registro D1b: o sinal do D1 com carteira de menor giro

**Estado: DOCUMENTED, fixado pelo agente em 2026-12-06 sob a D-024, DEPOIS do resultado D1 e ANTES de rodar o D1b.** Por ter sido escolhido depois de ver o D1, conta no N junto com as 12 variantes D1. Não autoriza conexão, credenciais, ordens nem capital. 2025 e 2026 continuam selados.

## 1. Hipótese

No D1, o modelo escolheu moedas melhor que o acaso nas 12 variantes antes dos custos (p ≤ 0,022), mas o giro de 1,1 a 1,7 por período consumiu o ganho ([resultado](../validation/TB-010-C-D1-RIDGE-XS-2019-2024-RESULT.md)). Manter a moeda enquanto ela continuar numa faixa ampla de melhores previsões reduz o giro e preserva a maior parte da vantagem bruta. Uma meta de volatilidade reduz a exposição em períodos como 2022.

Hipótese nula aceita como resultado válido: nenhuma variante passa. Então a previsão linear transversal fica arquivada em diário e o programa segue para D2.

## 2. O que não muda (igual ao D1)

Dados, universo (top 30 líquidas), 19 indicadores, ridge α = 10, alvo transversal, walk-forward com retreino a cada 90 dias e purga, custos e estresses, saída sem preço, os **7 portões** e o período 2019–2024 (teste de 2020 a 2024).

## 3. O que muda

| Item | Valor |
| --- | --- |
| Horizonte | só **24 h** (melhor Sharpe bruto no D1 com custo ainda recuperável) |
| Faixa de manutenção | a moeda comprada fica enquanto estiver entre as **2K ou 3K** melhores previsões; vagas são preenchidas pelas melhores ainda não compradas |
| Meta de volatilidade | desligada ou **60% ao ano**: exposição = mín(1; 60% ÷ volatilidade dos últimos 30 períodos já encerrados da cesta sem escala); o resto fica em caixa |
| Nulo aleatório | mesma regra de faixa aplicada a sorteios; comparação antes dos custos e sem a escala de volatilidade |
| Portão 7 | moeda que mais contribuiu estimada pelas K melhores previsões de cada período |

## 4. Grade (8 variantes)

`K ∈ {3, 5}` × `faixa ∈ {2K, 3K}` × `meta de volatilidade ∈ {desligada, 60%}`. Ledger antes: N = 52. **Com esta grade: N = 60.**

## 5. Limites

`ASSUMED_AT_TIMESTAMP_NOT_OBSERVED`, `IDEALIZED_NEXT_OPEN_FILLS`, `TRADE_PRICE_NOT_BID_ASK`, `DECLARED_COSTS_NOT_MEASURED`, `NO_MIN_NOTIONAL_CHECK_YET`, `POST_HOC_HYPOTHESIS_COUNTED_IN_N`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
