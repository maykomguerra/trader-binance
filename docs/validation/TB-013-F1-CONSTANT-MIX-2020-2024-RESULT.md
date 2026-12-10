# TB-013-F1 — Resultado da rodada única: mix constante BTC/ETH/USDT com bandas (2020–2024)

**Data:** 2026-12-07 · **Estado:** RUNTIME_VALIDATED (offline, rodada única na máquina do Owner). **Veredito: principal REJEITADA** (portões 2, 3, 4, 5 e 6). Não é autorização de nada.
**Pré-registro:** [TB-013-F1](../research/TB-013-F1-CONSTANT-MIX-PREREGISTRATION.md) (D-043). **Código:** `trader-binance/develop@a1d2c45`, `research/run_tb013_f1.py` ([doc](../implementation/TB-013-F1-CONSTANT-MIX-CODE.md)), sem mudança entre os testes sintéticos e a rodada.
**Dados:** os mesmos arquivos públicos 1d do P4/H1 em `C:\TraderBinanceData\xs_universe_1d`, conjunto `eb804687…8c34` (idêntico ao da H1); 2017-08-17 a 2024-12-31; nenhum dia da janela sem as duas velas; nada baixado, nada de 2025–2026 lido.
**Execução:** uma vez, sem `--sensitivities`, 2026-12-07 02:25 UTC, 235 s, saída 0. Relatório completo (23.749 bytes) em `C:\TraderBinanceData\reports\tb013-f1.json` na máquina do Owner; resumo em [`docs/research/data/TB-013-F1-report-summary.json`](../research/data/TB-013-F1-report-summary.json). Ledger: 2 tentativas novas, **N = 89**.

## 1. Conferências antes do veredito

| Conferência | Resultado |
| --- | --- |
| D4 `btc_sma50_novol` no avaliador diário × arquivado (1 h) | Sharpe 1,5216 × 1,5218; queda 58,47% × 58,47%: igual |
| H1 principal refeita no mesmo painel × arquivada | Sharpe 1,223 × 1,223: igual |
| Ledger encadeado | 111 registros válidos; 89 variantes distintas |

## 2. Principal e controle (custo base, 10.000 USDT)

| | Principal (banda 25%) | Controle (mensal) | Mix parado | BTC comprar-e-manter |
| --- | --- | --- | --- | --- |
| Retorno total | +977% | +926% | +1.226% | +1.199% |
| Sharpe | 1,23 | 1,22 | 1,10 | 1,12 |
| Queda máxima | 59,1% | 58,3% | 76,2% | 76,6% |
| **Retorno de rebalanceamento (RR)** | **−18,8%** | **−22,6%** | 0 | — |
| Rebalanceamentos / custo pago | 20 / 168 USDT | 59 / 235 USDT | 0 | 0 |
| Pesos médios BTC/ETH/USDT | 35 / 34 / 31% | 33 / 34 / 33% | 25 / 67 / 8% | 100 / 0 / 0% |

O mix parado terminou com dois terços em ETH, porque o ETH subiu muito mais que o BTC em 2020–2021. Rebalancear vendeu esse ETH no caminho, e foi isso que custou os 18,8%.

## 3. Portões (principal)

| # | Portão | Valor | Passou? |
| --- | --- | --- | --- |
| 1 | Retorno e Sharpe > 0 no custo severo | +968%, Sharpe 1,22 | Sim |
| 2 | RR > 0 no custo base e no severo | −18,8% e −19,0% | **Não** |
| 3 | Queda ≤ 60% da do BTC (≤ 46,0%) | 59,1% | **Não** |
| 4 | DSR ≥ 0,95 com N = 89 | 0,87 | **Não** |
| 5 | RR semestral > 0 em ≥ 6 de 10 e nas duas metades | 3 de 10; metades −2,1% e −17,1% | **Não** |
| 6 | Nulo de datas aleatórias, p ≤ 0,05 | p = 0,642 (1.000 sorteios, semente 20261207) | **Não** |
| 7 | Recusas por mínimo ≤ 5% em 200 USDT | 2 de 40 (5,0%) | Sim, no limite |

O controle mensal também falhou nos portões 2 a 6 e no 7 (29 recusas em 118 ordens com 200 USDT): rebalancear todo mês move valores menores que 5 USDT.

## 4. Informativo (não decide)

- **Nulo de caminhos embaralhados** (mesma volatilidade e correlação, sem reversão): RR médio −21,5% (5%–95%: −29,3% a −13,3%); o RR real (−18,8%) fica acima de 71% dos sorteios. Ou seja, quase toda a perda vem da diferença de retorno total entre ETH e BTC no período; a reversão relativa real ajudou pouco.
- **Correlações (dias, custo base):** com BTC 0,94; com D4 0,65 (0,13 nos 10% piores dias do BTC); com H1 0,64. O **excesso** sobre o mix parado tem correlação −0,65 com o BTC e −0,40 com o D4: o rebalanceamento é de fato o "espelho" da tendência, mas esse espelho perdeu dinheiro em 2020–2024.
- **Motor de risco D-018 ligado** (só reportado): +80%, Sharpe 0,55, queda 44,6%; 38 entradas recusadas pela trava mensal. Pela semântica da plataforma (entra do zero, não redimensiona) ele não rebalanceia; confirma que a F1 não cabe na D-018 como está.

## 5. Leitura

1. A hipótese da F1 (rebalancear adiciona retorno sobre o mesmo mix parado) foi **refutada** em 2020–2024: RR negativo em todos os custos, em 7 de 10 semestres e nas duas metades, e o momento escolhido pela banda não é melhor que datas aleatórias.
2. O 1/3 em USDT reduziu a queda de 76% para 59%, mas não o bastante para o limite de 46%, e isso não depende de rebalancear (o controle mensal ficou igual).
3. Com o TB-RES-005 e este resultado, o placar no Spot BTC/ETH fica: tendência (convexa) rejeitada, rebalanceamento (côncavo) rejeitado, carry arquivado no juiz (D-048). A única coisa consistente em todos os estudos continua sendo **menos queda com caixa**, não retorno a mais.

## 6. Decisão (D-049, aprovada pelo Owner em 2026-12-07)

F1 arquivada como está: sem rodar sensibilidades (bandas 15%/40%, pesos 40/40/20), sem trocar ativos, pesos, banda ou janela sobre 2020–2024 e sem levar principal ou controle ao juiz 2025–2026. N fica em 89.

**Próximo passo sugerido:** não abrir outra família de sinal agora. A F2 do TB-RES-005 (freio por funding alto) deixou de depender do C1, mas é só um freio de risco sobre o mesmo BTC; só vale como pré-registro novo, sob a D-047 (com White's Reality Check), se o Owner quiser. O trabalho de maior valor continua sendo a plataforma: TB-008-A (leitura pública, D-044) e paper trading para frente com caixa e risco.

## Limites

- Uma janela (2020–2024) dominada por uma alta excepcional do ETH em 2020–2021; o resultado diz pouco sobre mercados laterais longos.
- Arquivo público sem autenticação de origem (`UNVERIFIED_SIDECAR_ORIGIN`); custos hipotéticos (D-014).
- Nenhum dado de 2025–2026, nenhuma conexão à Binance, credencial ou ordem.
