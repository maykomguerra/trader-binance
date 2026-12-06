# Trader Binance — estado atual

Página curta de estado. **Atualizar no mesmo PR que muda o estado** (substituir, não acrescentar). Histórico detalhado: [docs/history/CHECKPOINTS.md](history/CHECKPOINTS.md). Progresso por item: [Painel Mestre #1](https://github.com/maykomguerra/trader-binance/issues/1). Confirme sempre o HEAD remoto de `develop` ao vivo.

**Atualizado em:** 2026-12-06 (motor de confluência TB-009-B/C implementado em dados sintéticos; pré-registro P5 aprovado pelo Owner).

## Frente única atual

**TB-009 — funil de decisão por confluência** (TB-ARCH-002, D-021). O motor está implementado e testado **só com dados sintéticos** ([TB-009-B/C](implementation/TB-009-BC-CONFLUENCE-ENGINE.md)): pivôs e Fibonacci ponto-no-tempo, regime Tharp/DMI, votos de confluência, veto por calendário de eventos, motor de risco com meta/stop do dia e registro de toda decisão, inclusive NO_TRADE, com motivo. **Próximo passo:** [pré-registro P5](research/TB-009-D-P5-CONFLUENCE-PREREGISTRATION.md) aprovado pelo Owner (D-023, stop e meta do dia de 3%); segue TB-009-E (coleta 15m/1h/4h, calibração do regime 2018–2019, estudos de evento). P1–P4 arquivadas (D-015, D-019, D-022); N = 28.

## Entregas

| Fatia | O que é | Estado | Evidência |
| --- | --- | --- | --- |
| TB-002 | UI offline: Dashboard, Mercados, Screener (dados sintéticos) | IMPLEMENTED; cenários aceitos pelo Owner | [PR #2](https://github.com/maykomguerra/trader-binance/pull/2) |
| TB-003 | Núcleo Spot `Decimal`/UTC, qualidade, EMA/SMA | IMPLEMENTED | [PR #3](https://github.com/maykomguerra/trader-binance/pull/3) |
| TB-004 | Indicadores Python exibidos no React com proveniência | IMPLEMENTED | [PR #4](https://github.com/maykomguerra/trader-binance/pull/4) |
| TB-005-A | Replay histórico causal 24/7 | IMPLEMENTED | [PR #5](https://github.com/maykomguerra/trader-binance/pull/5) |
| TB-005-B | Simulação Spot com taxa/slippage hipotéticas | IMPLEMENTED | [PR #6](https://github.com/maykomguerra/trader-binance/pull/6) |
| TB-005-C | Sinais causais EMA/SMA, benchmarks, métricas | IMPLEMENTED | [PR #7](https://github.com/maykomguerra/trader-binance/pull/7) |
| TB-005-D | Holdout cronológico e estresse de custos | IMPLEMENTED | [PR #8](https://github.com/maykomguerra/trader-binance/pull/8) |
| TB-005-E | Walk-forward rolling, múltiplos OOS | IMPLEMENTED | [PR #9](https://github.com/maykomguerra/trader-binance/pull/9) |
| TB-005-F | Importação de CSV Spot local com proveniência | IMPLEMENTED | [PR #10](https://github.com/maykomguerra/trader-binance/pull/10) |
| TB-005-G | Conversor de ZIP público Binance Spot + CHECKSUM | IMPLEMENTED | [PR #11](https://github.com/maykomguerra/trader-binance/pull/11) |
| TB-005-H | 1 dia real BTCUSDT 1h convertido no Windows | RUNTIME_VALIDATED (offline) | [relatório](validation/TB-005-H-BTCUSDT-2025-01-02-REAL-SPOT-ARCHIVE.md) |
| TB-005-I | Combinação multi-arquivo com custódia por fonte | IMPLEMENTED | [PR #12](https://github.com/maykomguerra/trader-binance/pull/12) |
| TB-005-J | 3 dias reais (72 candles) combinados no Windows | RUNTIME_VALIDATED (offline) | [relatório](validation/TB-005-J-BTCUSDT-MULTI-DAY-2025-01-02-04.md) |
| TB-005-K | Pesquisa EMA/SMA retrospectiva sobre os 72 candles | RUNTIME_VALIDATED (offline); **sem sinal útil** | [PR #13](https://github.com/maykomguerra/trader-binance/pull/13), [resultado](validation/TB-005-K-BTCUSDT-72H-RETROSPECTIVE-RESULT.md) |
| TB-005-L | Coletor público `data.binance.vision` + pesquisa multi-fold; 2024 BTCUSDT 1h (8.784 candles, 365 folds) | RUNTIME_VALIDATED (offline); **negativo, EMA/SMA arquivada** | [PR #17](https://github.com/maykomguerra/trader-binance/pull/17), [resultado](validation/TB-005-L-BTCUSDT-1H-2024-COLLECTED-RESULT.md) |
| TB-006-A | Motor genérico de estratégias (`StrategySpec`), indicadores Donchian/ATR/RSI/retorno/desvio, buy-and-hold 100% investido, ledger de tentativas com cadeia SHA-256 | RUNTIME_VALIDATED (offline): reproduz 2024 exatamente (−171,74 USDT, 365 folds) | [PR #19](https://github.com/maykomguerra/trader-binance/pull/19), [doc](implementation/TB-006-A-STRATEGY-PLUGIN-CORE.md) |
| TB-006-B | Famílias P1 (TSMOM, Donchian, filtro SMA longa, volatilidade-alvo), dimensionamento por patrimônio, PSR/Deflated Sharpe/PBO, estudo com portões D-014 e recusa de 2025 | IMPLEMENTED | [PR #21](https://github.com/maykomguerra/trader-binance/pull/21), [doc](implementation/TB-006-B-P1-FAMILIES-AND-OVERFITTING.md) |
| TB-006-C | Estudo P1 real: BTCUSDT e ETHUSDT 1d 2018–2024, 24 segmentos de 90 dias, N = 12 | RUNTIME_VALIDATED (offline); **negativo, 18/18 rejeitadas** | [resultado](validation/TB-006-C-P1-DAILY-2018-2024-RESULT.md) |
| TB-006-D | P2a: RSI(2) de Connors e Bollinger, 4 variantes diárias; P1 arquivada no registro | IMPLEMENTED (só dados sintéticos) | [doc](implementation/TB-006-D-P2A-MEAN-REVERSION.md) |
| TB-006-E | Estratégias dos livros: P2b (Carter, Singh, Elder) e P3 rotação ETHBTC (Didi), pré-registradas antes dos dados | IMPLEMENTED (só dados sintéticos) | [doc](implementation/TB-006-E-BOOK-STRATEGIES.md) |
| TB-006-D/E real | P2a+P2b em BTCUSDT/ETHUSDT e P3 em ETHBTC, 1d 2018–2024, N = 22 | RUNTIME_VALIDATED (offline); **negativo, todas rejeitadas** | [resultado](validation/TB-006-E-P2-P3-DAILY-2018-2024-RESULT.md) |
| TB-007-A | Motor de risco independente: 2% por operação via stop 2×ATR, trava mensal 6%, −20% a cada −10% de drawdown, BTC+ETH ≤ 50%, recusa abaixo do mínimo, auditoria SHA-256 | IMPLEMENTED (só dados sintéticos) | [doc](implementation/TB-007-A-OFFLINE-RISK-ENGINE.md) |
| TB-006-F | Pré-registro P4 (momentum transversal semanal das 20 USDT mais líquidas, N = 6) + avaliador de carteira multi-moeda com motor de risco, benchmarks BTC e pesos iguais, universo com deslistados | IMPLEMENTED (só dados sintéticos) | [pré-registro](research/TB-006-F-P4-XS-MOMENTUM-PREREGISTRATION.md), [doc](implementation/TB-006-F-XS-MOMENTUM-PORTFOLIO.md) |
| TB-006-F real | P4 em 470 pares USDT (deslistados incluídos), 1d 2019-07 a 2024-12, 22 segmentos, N = 28 | RUNTIME_VALIDATED (offline); **negativo, 6/6 rejeitadas** | [resultado](validation/TB-006-F-P4-XS-MOMENTUM-2019-2024-RESULT.md) |
| TB-ARCH-002 | Arquitetura do funil de decisão por confluência (regime, setups, Fibonacci/topos e fundos objetivos, notícias ponto-no-tempo, meta/stop diário) e roadmap TB-009 | DOCUMENTED (D-021 aprovada com o merge do PR #30) | [doc](architecture/TB-ARCH-002-CONFLUENCE-DECISION-FUNNEL.md) |
| TB-009-A | Meta e stop do dia no motor de risco (pausa e trava de novas entradas, limite de entradas/dia) + diário encadeado de cada dia, inclusive sem operação, com motivo | IMPLEMENTED (só dados sintéticos) | [doc](implementation/TB-009-A-DAILY-LIMITS-AND-JOURNAL.md) |
| TB-009-B/C | Motor de confluência: pivôs confirmados, Dow, Fibonacci, regime Tharp G1 + DMI G3 (calibração recusa 2025), votos (Dow, SMA, Impulse, DMI), setups (pullback Fibonacci, rompimento, placebo), calendário de eventos, `DecisionRecord` encadeado, estudo de evento contra nulo aleatório | IMPLEMENTED (só dados sintéticos) | [doc](implementation/TB-009-BC-CONFLUENCE-ENGINE.md) |
| TB-009-D | Pré-registro P5: 12 variantes × 4 tempos gráficos, controles e 11 portões | DOCUMENTED (D-023 aprovada pelo Owner) | [pré-registro](research/TB-009-D-P5-CONFLUENCE-PREREGISTRATION.md) |
| TB-009-E (engenharia) | Avaliador rápido e exato, limites para 15m/1h/4h, leitor tolerante a falhas da corretora, CLI dos portões 1–3 (setup sozinho, Fibonacci × placebo, regime) | IMPLEMENTED (só dados sintéticos) | [doc](implementation/TB-009-E-DATA-AND-SETUP-GATES.md) |
| TB-008 | Requisitos para operar via APIs Binance Spot (Testnet × Demo, Brasil) | DOCUMENTED (proposta) | [PR #14](https://github.com/maykomguerra/trader-binance/pull/14), [estudo](research/TB-008-BINANCE-SPOT-API-REQUIREMENTS.md) |

**Testes:** 380 testes Python (stdlib `unittest`) + testes/typecheck/build da UI, no CI de todo PR para `develop`.

## Limites que continuam valendo

- `UNVERIFIED_SIDECAR_ORIGIN` e `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`: origem dos arquivos e momento de recebimento não são autenticados.
- Nenhuma estratégia é candidata a operação. EMA/SMA de cruzamento perdeu em 2024 mesmo antes dos custos.
- Não implementado: adaptador Binance (Testnet/Demo), ledger/estado financeiro persistente, paper trading. Carteira multi-par existe só como simulação offline (TB-006-F). Risk independente existe só offline (TB-007-A).
- **Autorização financeira: nenhuma.** Sem SDK, credenciais, ordens, paper/demo conectado ou capital.

## Backlog (ordem proposta, não autorizada)

1. TB-009-E: ampliar o limite do estudo para 4h/1h/15m, coletar os dados (D-012), calibrar o regime em 2018–2019 e rodar os estudos de evento conforme o pré-registro P5 aprovado.
2. TB-009-F: estudo da confluência em walk-forward com ledger, DSR/PBO, componentes isolados e nulo aleatório.
3. TB-009-G: calendário macro (FOMC/CPI) como veto; outras fontes só com a Q5 confirmada.
4. Critérios de promoção para paper trading; conector Testnet/Demo conforme TB-008, somente com mandato específico do Owner.
