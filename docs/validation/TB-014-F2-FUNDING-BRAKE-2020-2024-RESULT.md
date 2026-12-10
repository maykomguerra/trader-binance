# TB-014-F2 — Resultado da rodada única: freio por funding alto no BTC Spot (2020–2024)

**Data:** 2026-12-10 · **Estado:** RUNTIME_VALIDATED (offline, rodada única na máquina do Owner). **Veredito: principal REJEITADA** (portões 2, 3, 4, 5 e 6). Não é autorização de nada.
**Pré-registro:** [TB-014-F2](../research/TB-014-F2-FUNDING-BRAKE-PREREGISTRATION.md) (D-050). **Código:** `trader-binance/develop@94b4f83`, `research/run_tb014_f2.py` ([doc](../implementation/TB-014-F2-FUNDING-BRAKE-CODE.md)), sem mudança de código ou parâmetros entre os testes sintéticos e a rodada.
**Dados:** velas 1d públicas do P4/H1/F1 em `C:\TraderBinanceData\xs_universe_1d`, conjunto `eb804687…8c34` (idêntico ao da H1 e da F1); funding USD-M BTCUSDT da TB-010-A em `C:\TraderBinanceData\tb010\um_funding\BTCUSDT`, 5.481 registros, digest `b80dac15…4114`; nada baixado, nada de 2025–2026 lido.
**Execução:** uma vez, 2026-12-10, 918 s, saída 0, sem rede, sem credenciais, sem ordens. Uma tentativa anterior parou em BLOCKED pelo caminho do funding errado no doc do código, antes de qualquer cálculo e sem gravar no ledger (ledger seguiu com 111 linhas); por isso esta é a rodada única. Relatório completo em `C:\TraderBinanceData\reports\tb014-f2.json` na máquina do Owner; resumo em [`docs/research/data/TB-014-F2-report-summary.json`](../research/data/TB-014-F2-report-summary.json). Ledger: 2 tentativas novas (113 linhas), **N = 91**.

## 1. O freio na janela

Limiar p90 definido a partir de 2020-03-31. Freio ligado em **227 de 1.827 dias** (12%), em **16 episódios**. O BTC subiu **+95%** (composto) nos dias em que o freio estava ligado: o funding ficou alto justamente nas maiores altas (2021-01/02, 2023-10/12, 2024-02/03), como o aviso prévio da seção 10 previa.

| Episódio | Dias | BTC no episódio |
| --- | --- | --- |
| 2020-07-29 a 2020-08-05 | 8 | +7,7% |
| 2020-11-24 a 2020-11-29 | 6 | −1,0% |
| 2021-01-02 a 2021-01-22 | 21 | +12,3% |
| 2021-02-04 a 2021-02-26 | 23 | +23,0% |
| 2021-03-16 a 2021-03-18 | 3 | +3,7% |
| 2021-04-06 a 2021-04-08 | 3 | −1,8% |
| 2021-04-13 a 2021-04-20 | 8 | −5,7% |
| 2023-01-15 a 2023-02-12 | 29 | +4,0% |
| 2023-02-20 a 2023-02-24 | 5 | −4,5% |
| 2023-03-19 a 2023-03-22 | 4 | +1,3% |
| 2023-06-28 a 2023-07-06 | 9 | −2,6% |
| 2023-08-18 | 1 | −2,1% |
| 2023-10-31 a 2023-12-02 | 33 | +14,4% |
| 2023-12-09 a 2024-01-09 | 32 | +4,4% |
| 2024-02-20 a 2024-03-23 | 33 | +23,6% |
| 2024-03-28 a 2024-04-05 | 9 | −2,4% |

Só 7 dos 16 episódios evitaram queda, e nenhuma delas passou de 6%. Nenhum episódio caiu em 2022, o ano da queda grande.

## 2. Principal, controle e benchmarks (custo base, 10.000 USDT)

| | Principal (BTC × freio) | Controle (D4 × freio) | BTC comprar-e-manter | D4 `sma50` sem freio |
| --- | --- | --- | --- | --- |
| Retorno total | +534% | +824% | +1.199% | +1.815% |
| Sharpe | 0,92 | 1,35 | 1,12 | 1,52 |
| Queda máxima | 76,6% | 58,5% | 76,6% | 58,5% |
| Operações | 33 | 114 | 1 | 86 |
| Deflated Sharpe (N = 91) | 0,56 | 0,92 | — | — |

Custos: principal com Sharpe 0,90 (adverso) e 0,86 (severo), retorno +493% e +420%. O freio não reduziu a queda máxima (a de 2022 aconteceu com o freio desligado) e tirou metade do retorno do BTC. No controle, o freio também piorou o D4: Sharpe 1,52 → 1,35, retorno +1.815% → +824%, mesma queda.

## 3. Portões (principal)

| # | Portão | Valor | Resultado |
| --- | --- | --- | --- |
| 1 | Retorno e Sharpe > 0 com custo severo | +420%, 0,86 | passa |
| 2 | Sharpe > BTC e queda ≤ 80% da do BTC (custo base) | 0,92 × 1,12; 76,6% × limite 61,3% | **reprova** |
| 3 | Deflated Sharpe ≥ 0,95 (N = 91) | 0,56 | **reprova** |
| 4 | White's Reality Check p < 0,05 e principal a melhor | p = 0,972 | **reprova** |
| 5 | Nulo de episódios deslocados p ≤ 0,05 | p = 0,786 (p95 do nulo: Sharpe 1,34) | **reprova** |
| 6 | ≥ 8 episódios e Sharpe > BTC nas duas metades | 16 episódios; Sharpe 0,58 (2020–22) e 1,85 (2023–24), não vence o BTC em pelo menos uma das metades | **reprova** |
| 7 | Zero recusas por mínimo em 200 USDT | 0 recusas, 33 operações | passa |

O nulo deslocado diz que pôr os mesmos episódios em datas sorteadas dá, em 79% das vezes, Sharpe igual ou melhor: o momento escolhido pelo funding foi pior que o acaso.

## 4. Relatado (não decide)

- **Correlação** da principal com o BTC: 0,92 (todos os dias), 0,83 (10% piores dias do BTC); o freio quase nunca estava ligado nos piores dias. Controle: 0,04 com o BTC nos piores dias, graças ao D4, não ao freio.
- **RiskEngine D-018** (custo base): principal +51%, Sharpe 0,86, queda 18,1%; controle +134%, Sharpe 1,65, queda 16,0%.
- **RAS** (D-047): limite inferior negativo para as duas variantes.

## 5. Conclusão

Hipótese não confirmada em 2020–2024. Funding alto do perpétuo, no percentil 90 da própria série, marcou euforias que continuaram subindo, não topos; ficar fora nesses dias custou retorno e não evitou a queda de 2022. A família F2 é **arquivada sem ajustes e sem juiz** (seção 8 do pré-registro). Não se testam outros percentis, janelas ou regras de volta sem hipótese nova e pré-registro próprio.

## 6. Limites

- Uma janela (2020–2024), um ativo, um sinal; poucos episódios independentes.
- Usa o funding só como informação; nenhum futuro, margem ou alavancagem.
- Offline: sem Binance autenticada, credenciais, ordens, capital real ou dados de 2025–2026. RUNTIME_VALIDATED offline não é OPERATIONALLY_AUTHORIZED.
