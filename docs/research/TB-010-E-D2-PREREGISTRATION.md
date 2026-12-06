# TB-010-E — Pré-registro D2: regras geradas por programação genética

**Estado: DOCUMENTED, fixado pelo agente em 2026-12-06 sob a D-024, com a família escolhida pelo Owner no cartão de decisão ("Regras geradas pela IA (D2)"), ANTES de rodar o D2 com dados reais.** Testes e checagem só com painéis sintéticos. Não autoriza conexão, credenciais, ordens nem capital. 2025 e 2026 continuam selados.

## 1. Hipótese

Existe uma regra **legível e curta**, combinando os indicadores do TB-010, que ordena as moedas melhor que o acaso e, depois dos custos, melhor que segurar BTC, num período que a busca nunca viu.

Hipótese nula aceita como resultado válido: nenhuma regra passa na confirmação. Nesse caso, D2 fica arquivada.

## 2. Divisão do tempo (busca, seleção, confirmação)

| Janela | Período | Uso |
| --- | --- | --- |
| Busca | 2019-02 a 2021-06 | o algoritmo genético só avalia regras aqui |
| Seleção | 2021-07 a 2022-12 | escolhe até 3 finalistas entre as 20 melhores regras distintas da busca |
| Confirmação | 2023-01 a 2024-12 | cada finalista é medida **uma única vez**; os portões são aplicados aqui |

Períodos cuja posição atravessaria a fronteira (2 dias antes de cada corte) são descartados. Aviso honesto: 2023–2024 já apareceu no teste fora da amostra do D1 e do D1b, então a confirmação é independente da busca, mas não do programa como um todo. Isso é contado no N do programa.

## 3. Fixo antes dos dados

| Item | Valor |
| --- | --- |
| Indicadores | os 19 do D1 (14 por moeda em posição relativa, 5 de mercado) |
| Gramática | soma, subtração, multiplicação, máximo, mínimo, negativo; constantes −1, −0,5, 0,5, 1; profundidade ≤ 4 |
| Regra válida | precisa ordenar as moedas (regra só de mercado, igual para todas, é recusada) |
| Busca | população 200, 30 gerações, torneio de 5, 60% cruzamento, 30% mutação, 10% novas; semente 20261206 |
| Aptidão | Sharpe líquido na janela de busca − 0,02 × número de nós |
| Carteira | horizonte 24 h, K = 5, faixa de manutenção 10, meta de volatilidade 60% (construção do D1b, fixada antes de ver o D2) |
| Lista curta | as 20 melhores regras por aptidão, descartando quase cópias (correlação dos retornos na busca > 0,9) |
| Finalistas | até 3, com Sharpe líquido > 0 na seleção, os melhores na seleção, descartando quase cópias (correlação > 0,9) |
| Custos | 10 + 5 bps; estresses 20 + 15 e 40 + 35 bps |

## 4. Contagem de tentativas

Cada **finalista** medido na confirmação entra no ledger e no N (até 3: N de 60 para no máximo 63). As milhares de regras avaliadas só na janela de busca não tocam a janela de confirmação, e o número delas fica registrado no relatório e na nota do ledger.

## 5. Portões (na confirmação, 2023–2024)

Os 7 do TB-010, com duas adaptações:

- **Portão 4 (PBO < 0,25):** medido sobre as 20 regras da lista curta, com retornos semanais da seleção e da confirmação. Mede se a regra que parece melhor mantém a posição fora da busca.
- **Portão 6b (anos de queda):** só se aplica se o BTC cair em algum ano da confirmação.

Passar = **candidato a finalista** (`PASSED_GATES`), nunca estratégia aprovada. O juiz 2025–2026 só é aberto pelo Owner.

## 6. Limites

`ASSUMED_AT_TIMESTAMP_NOT_OBSERVED`, `IDEALIZED_NEXT_OPEN_FILLS`, `TRADE_PRICE_NOT_BID_ASK`, `DECLARED_COSTS_NOT_MEASURED`, `NO_MIN_NOTIONAL_CHECK_YET`, `CONFIRMATION_WINDOW_SEEN_BY_EARLIER_FAMILIES`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
