# Trader Binance — estado atual

Página curta de estado. **Atualizar no mesmo PR que muda o estado** (substituir, não acrescentar). Histórico detalhado: [docs/history/CHECKPOINTS.md](history/CHECKPOINTS.md). Progresso por item: [Painel Mestre #1](https://github.com/maykomguerra/trader-binance/issues/1). Confirme sempre o HEAD remoto de `develop` ao vivo.

**Atualizado em:** 2026-12-06 (TB-011-E: relatório e página "Conta simulada").

## Frente única atual

**TB-011 — construção da plataforma sem estratégia aprovada** ([plano](architecture/TB-011-PLATFORM-BUILD-PLAN.md), PR #55): paper trading offline completo com dados até 2024 (estratégia ou caixa → motor de risco → corretora simulada → ledger → diário → monitoramento), caixa como alvo explícito, capital virtual de 10.000 USDT (D-037). **Feito:** TB-011-B, ledger financeiro único ([doc](implementation/TB-011-B-FINANCIAL-LEDGER.md)); TB-011-C, corretora simulada com filtros declarados em arquivo, `client_order_id` idempotente e ordem só com decisão do motor de risco ([doc](implementation/TB-011-C-SIMULATED-SPOT-BROKER.md)); TB-011-D, loop de paper trading offline com kill switch, stop intradiário e retomada byte a byte ([doc](implementation/TB-011-D-OFFLINE-PAPER-LOOP.md)). 2024 BTC/ETH 1h rodou na máquina do Owner, com retomada idêntica e zero recusas por mínimo em 200 USDT ([resultado](validation/TB-011-D-PAPER-LOOP-2024-RUNTIME-RESULT.md)); TB-011-E, relatório da conta relido do ledger e página "Conta simulada" na UI ([doc](implementation/TB-011-E-SIMULATED-ACCOUNT-MONITORING.md)). **Próximo passo:** abrir na página o relatório da execução de 2024 na máquina do Owner (`examples/export_paper_report.py`) e fechar o TB-011. Sem Binance, credenciais, ordens ou dados de 2025–2026.

**Pesquisa independente (não muda a frente):** [TB-RES-002](research/TB-RES-002-CONSISTENCIA-NO-MERCADO.md) versionado como pesquisa documentada; [pré-registro TB-RES-003](research/TB-RES-003-FUNDING-CARRY-PREREGISTRATION.md) do estudo offline de carry de funding (D-039), ainda **não executado**: faltam velas e mark price do perpétuo (arquivos públicos) e o avaliador. D4 como camada de proteção é só proposta (D-040).

**TB-010 encerrado** (D-036): quatro famílias sem finalista; juiz 2025–2026 selado e intocado; melhor evidência é o filtro de tendência D4 (D-034); correções da auditoria D-035 aplicadas no laboratório pela [TB-011-A](implementation/TB-011-A-LAB-FIXES-AND-CASH-RISK-BOOK.md) (D-038), com avaliador de carteira com caixa explícito e RiskEngine, sem estratégia ligada; corrigir o laboratório não aprova estratégia. N = 73.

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
| TB-009-E real | P5 portões 1–3: BTC+ETH 15m/1h/4h/1d 2020–2024, 600 arquivos; 12 setups × tempo gráfico | RUNTIME_VALIDATED (offline); **negativo, D3 arquivada (D-026)** | [resultado](validation/TB-009-E-P5-SETUP-AND-REGIME-GATES-RESULT.md) |
| TB-010 | Programa de descoberta por IA: famílias D1–D4, portões de finalista, juiz único 2025–2026 | DOCUMENTED (D-024, D-025); **encerrado sem finalista (D-036)** | [plano](research/TB-010-AI-DISCOVERY-PROGRAM.md) |
| TB-010-A | Coletor público 1h (com fluxo comprador agressor), funding e métricas dos futuros só como informação; 2025+ recusado; seleção de coleta top-N por volume | IMPLEMENTED (só dados gerados); coleta real pendente na máquina do Owner | [doc](implementation/TB-010-A-PUBLIC-DATA-COLLECTOR.md) |
| TB-010-B | Painel 1h, indicadores causais (fluxo comprador, funding), walk-forward com purga, carteira top-K com custos, nulo aleatório, portões e ledger (`research/`, numpy) | IMPLEMENTED (só dados sintéticos) | [doc](implementation/TB-010-B-PANEL-FEATURES-EVALUATOR.md) |
| TB-010-C | Pré-registro D1: ridge transversal, 12 variantes, N = 52 | DOCUMENTED (D-027) | [pré-registro](research/TB-010-C-D1-PREREGISTRATION.md) |
| TB-010-A/C real | Coleta 1h (322 moedas, 3,14 mi velas) + funding; D1 em 2019–2024 | RUNTIME_VALIDATED (offline); **negativo nos portões, 12/12 rejeitadas**; vence o nulo antes dos custos | [resultado](validation/TB-010-C-D1-RIDGE-XS-2019-2024-RESULT.md) |
| TB-010-D | Pré-registro D1b: sinal D1 em 24 h com faixa de manutenção e meta de volatilidade; 8 variantes, N = 60 | DOCUMENTED (D-029); código IMPLEMENTED só em dados sintéticos | [pré-registro](research/TB-010-D-D1B-PREREGISTRATION.md) |
| TB-010-D real | D1b em 2019–2024: faixa de manutenção e meta de volatilidade | RUNTIME_VALIDATED (offline); **negativo, 8/8 rejeitadas**; Sharpe líquido até 1,22 × 1,05 do BTC, DSR ≤ 0,86, PBO 0,40 | [resultado](validation/TB-010-D-D1B-LOW-TURNOVER-2019-2024-RESULT.md) |
| TB-010-E | Pré-registro e código D2: programação genética de regras legíveis, busca/seleção/confirmação em janelas separadas | DOCUMENTED (D-031); código IMPLEMENTED só em dados sintéticos | [pré-registro](research/TB-010-E-D2-PREREGISTRATION.md) |
| TB-010-E real | D2 em 2019–2024: 3.394 regras geradas, 1 finalista | RUNTIME_VALIDATED (offline); **negativo, finalista rejeitada**; Sharpe 0,84 × 2,01 do BTC em 2023–2024, DSR 0,78, nulo p = 0,075 | [resultado](validation/TB-010-E-D2-GP-RULES-2019-2024-RESULT.md) |
| TB-010-F | Pré-registro e código D4: filtro de média móvel e meta de volatilidade em BTC/ETH/caixa, 12 configurações, N = 73 | DOCUMENTED (D-033); código IMPLEMENTED só em dados sintéticos | [pré-registro](research/TB-010-F-D4-PREREGISTRATION.md) |
| TB-010-F real | D4 em 2020–2024: filtro de média móvel em BTC/ETH/caixa | RUNTIME_VALIDATED (offline); **negativo, 12/12 rejeitadas**; todas positivas com custo severo e queda menor que a do BTC; média 50 dias com DSR 0,97 e nulo p ≤ 0,027; falham no portão 2 e no PBO 0,49 | [resultado](validation/TB-010-F-D4-EXPOSURE-MANAGER-2020-2024-RESULT.md) |
| TB-010-F (auditoria) | Auditoria metodológica independente de D1/D1b: buracos de velas, causalidade da elegibilidade, disponibilidade, avaliador, carteira; 9 testes sintéticos (4 `expectedFailure` documentam defeitos) | RUNTIME_VALIDATED (offline, diagnóstico); D1/D1b reproduzidos exatamente; vereditos não mudam | [relatório](validation/TB-010-F-AUDIT-METHODOLOGY-RESULT.md) |
| TB-011-A | Correções do laboratório (D-035: buracos de velas, elegibilidade causal, DSR por frequência, portão 7, `available_ms` no painel) + avaliador de carteira com caixa explícito e RiskEngine (`research/tb010/book.py`), sem estratégia ligada | IMPLEMENTED (só dados sintéticos); resultados arquivados não rodados de novo | [doc](implementation/TB-011-A-LAB-FIXES-AND-CASH-RISK-BOOK.md) |
| TB-011-B | Ledger financeiro único (`ledger.py`: `Decimal`, eventos encadeados por SHA-256, `AccountSnapshot` para o RiskEngine); carteira do P4 passa a usá-lo | IMPLEMENTED; P4 idêntico em dados sintéticos e reais (reprodução offline) | [doc](implementation/TB-011-B-FINANCIAL-LEDGER.md) |
| TB-011-C | Corretora simulada (`paper_broker.py`): `ExecutionPort`, filtros declarados em `config/` (status, `PRICE_FILTER`, `LOT_SIZE`, `MARKET_LOT_SIZE`, `NOTIONAL`), ID determinístico, fill no próximo open no ledger, log de ordens encadeado com retomada e injeção de falhas | IMPLEMENTED (só dados sintéticos) | [doc](implementation/TB-011-C-SIMULATED-SPOT-BROKER.md) |
| TB-011-D | Loop de paper trading offline (`paper_loop.py`, `examples/run_offline_paper.py`): estratégia diária (CASH, BUY_HOLD_BTC, D4_MA50 rejeitada) → RiskEngine → corretora simulada → ledger → diário; stop intradiário em 1h; kill switch manual, por dado velho e por integridade; retomada byte a byte; verificação em 200 USDT | RUNTIME_VALIDATED (offline, 2024 na máquina do Owner); não valida estratégia | [doc](implementation/TB-011-D-OFFLINE-PAPER-LOOP.md), [resultado](validation/TB-011-D-PAPER-LOOP-2024-RUNTIME-RESULT.md) |
| TB-011-E | Monitoramento (`paper_report.py`, `examples/export_paper_report.py`, página `#/paper` "Conta simulada"): cadeias verificadas de novo, valores refeitos pelo ledger e reconciliados com `summary.json`, taxa estimada × observada (nenhuma), kill switch, recusas, poeira, alertas; selo SIMULADO em todos os valores; sem rede | IMPLEMENTED (fixture sintética no CI) | [doc](implementation/TB-011-E-SIMULATED-ACCOUNT-MONITORING.md) |
| TB-011 | Plano de construção da plataforma: ledger, corretora simulada, loop de paper trading offline com kill switch, monitoramento | DOCUMENTED (proposta) | [plano](architecture/TB-011-PLATFORM-BUILD-PLAN.md), [PR #55](https://github.com/maykomguerra/trader-binance/pull/55) |
| TB-RES-002 | Pesquisa: de onde vem a consistência no mercado e o que isso muda no projeto | DOCUMENTED (pesquisa; não é decisão) | [doc](research/TB-RES-002-CONSISTENCIA-NO-MERCADO.md) |
| TB-RES-003 | Pré-registro C1: carry de funding Spot + perpétuo, offline, 12 variantes, N = 85, 8 portões | DOCUMENTED (D-039); não executado; não amplia a D-001 | [pré-registro](research/TB-RES-003-FUNDING-CARRY-PREREGISTRATION.md) |
| TB-RES-004 | Estudo de evidências para carteira multiestratégia: fontes verificadas, catálogo por hipótese, correlação esperada, rascunho de pré-registro H1 (tendência temporal multi-moeda em conjunto, vol-alvo, caixa) | DOCUMENTED (proposta; nada rodado) | [estudo](research/TB-RES-004-MULTI-STRATEGY-EVIDENCE-STUDY.md) |
| TB-012-H1 | Pré-registro: tendência temporal em 20 moedas, 9 horizontes Donchian combinados, vol-alvo 50%, caixa USDT; 1 principal + 1 controle; N = 87; 8 portões | DOCUMENTED (D-041); não executado; roda só depois da TB-011-C | [pré-registro](research/TB-012-H1-MULTI-COIN-TREND-PREREGISTRATION.md) |
| TB-008 | Requisitos para operar via APIs Binance Spot (Testnet × Demo, Brasil) | DOCUMENTED (proposta) | [PR #14](https://github.com/maykomguerra/trader-binance/pull/14), [estudo](research/TB-008-BINANCE-SPOT-API-REQUIREMENTS.md) |

**Testes:** 456 testes Python do núcleo (stdlib `unittest`) + 44 da pesquisa TB-010/TB-011-A (numpy) + testes/typecheck/build da UI, no CI de todo PR para `develop`.

## Limites que continuam valendo

- `UNVERIFIED_SIDECAR_ORIGIN` e `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`: origem dos arquivos e momento de recebimento não são autenticados.
- Nenhuma estratégia é candidata a operação. EMA/SMA de cruzamento perdeu em 2024 mesmo antes dos custos.
- Não implementado: adaptador Binance (Testnet/Demo). Ledger financeiro (TB-011-B), corretora simulada com filtros declarados, não verificados (TB-011-C), e loop de paper trading (TB-011-D) existem só offline. Carteira multi-par existe só como simulação offline (TB-006-F). Risk independente existe só offline (TB-007-A).
- **Autorização financeira: nenhuma.** Sem SDK, credenciais, ordens, paper/demo conectado ou capital.

## Backlog (ordem do TB-011)

1. TB-012-H1: pré-registro da tendência temporal multi-moeda (TB-RES-004 H1), aprovado tecnicamente pelo Owner para formalizar; executar só depois do pré-registro, sem flexibilizar critérios.
2. TB-011-E: monitoramento (relatório JSON e página "Conta simulada").
3. ~~TB-011-A~~ (D-038), ~~TB-011-B~~ (ledger), ~~TB-011-C~~ (corretora simulada) e ~~TB-011-D~~ (loop de paper trading) concluídas.
4. Pesquisa paralela, fora da frente: TB-RES-003 C1-0 a C1-4 (inventário de funding, coleta pública de velas/mark price do perpétuo, avaliador, rodada única).
5. TB-012-H1: implementar e rodar uma vez o pré-registro (D-041), só depois da TB-011-C.
6. Paper trading para frente, Testnet/Demo (TB-008) ou nova família: só com decisão do Owner.
