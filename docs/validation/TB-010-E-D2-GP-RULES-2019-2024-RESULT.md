# TB-010-E — Estudo D2 (regras geradas por programação genética), 1h 2019–2024

**Estado: EXECUTADO EM RUNTIME OFFLINE NA MÁQUINA DO OWNER (2026-12-06). Resultado NEGATIVO: a única finalista foi REJEITADA.** Não é validação de estratégia nem autorização operacional.

**Regras:** [pré-registro D2](../research/TB-010-E-D2-PREREGISTRATION.md) (D-031), sem mudança. **Código:** `develop@4812129`, `research/run_tb010_d2.py`. **Relatório:** [`data/TB-010-E-D2-report.json`](../research/data/TB-010-E-D2-report.json), relido por esta sessão. **Ledger:** +1 linha, N = 61. Mesmo conjunto de dados do D1/D1b (`af34de6f…`). Carteira: K = 5, faixa 10, vol 60%.

## Resultado

**Busca (2019-02 a 2021-06, 880 períodos):** 30 gerações × 200 regras, 3.394 regras avaliadas. O melhor Sharpe penalizado subiu de 1,90 para 2,53.

**Seleção (2021-07 a 2022-12, 547 períodos):** das 20 regras da lista curta, **19 tiveram Sharpe negativo** (de −1,60 a −0,05). Só uma passou o filtro (Sharpe > 0), com 0,14.

**Confirmação única (2023–2024, 729 períodos), finalista `gp_93dda6d726`:**
`max(ret_168h + 1, funding_7d) × (ret_168h + ret_72h − vol_168h)`, em resumo momentum de 3–7 dias ajustado por volatilidade.

| Medida | Finalista | BTC comprar-e-manter | Cesta igual |
| --- | --- | --- | --- |
| Sharpe líquido (10+5 bps) | 0,84 | 2,01 | 0,76 |
| Retorno total | +92% | +458% | +78% |
| Queda máxima | 53% | 26% | 61% |
| Sharpe bruto | 1,14 | | |
| Custo adverso (20+15) | Sharpe 0,37, +8% | | |
| Custo severo (40+35) | Sharpe −0,58, −66% | | |

Giro 0,39; exposição média 87%; 729 trocas; sem PEPEUSDT, +57%. Por ano: 2023 +41% contra +170% do BTC; 2024 +36% contra +106%.

**Portões:** passou em 1, 4 (PBO 0,18), 6a, 6b e 7. **Falhou em 2** (Sharpe abaixo do BTC), **3** (DSR 0,78 < 0,95) e **5** (nulo aleatório p = 0,075).

## Leitura

1. **Sobreajuste clássico da busca.** Regras com Sharpe de 2,0 a 2,6 na busca viraram negativas na seleção em 19 de 20 casos. A divisão em três janelas fez o trabalho para o qual foi desenhada: impediu que esse sobreajuste chegasse ao juiz.
2. **O que sobreviveu é o mesmo sinal de sempre.** A finalista é momentum de 3–7 dias, a mesma família que o D1/D1b já encontravam. A programação genética não achou nada novo que se sustentasse.
3. **Em 2023–2024 o BTC dominou** (Sharpe 2,01). Nenhuma carteira de altcoins top-5 chegou perto; a regra só empatou com a cesta igual.
4. O PBO baixo (0,18) só diz que a ordem da lista curta foi estável entre seleção e confirmação, e quase todas ficaram ruins nos dois períodos.

## Decisão

**D-032:** arquivar o D2 como está. Não rodar outra semente, mais gerações ou outra profundidade sobre 2019–2024: seria busca de combinação vencedora. Fica o aprendizado de que, nesses dados, regras geradas livremente sobreajustam a janela de 2019–2021 e não encontram efeito além do momentum transversal. O juiz 2025–2026 continua selado.

## Limites

`ASSUMED_AT_TIMESTAMP_NOT_OBSERVED`, `IDEALIZED_NEXT_OPEN_FILLS`, `TRADE_PRICE_NOT_BID_ASK`, `DECLARED_COSTS_NOT_MEASURED`, `NO_MIN_NOTIONAL_CHECK_YET`, `SINGLE_GP_SEED`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
