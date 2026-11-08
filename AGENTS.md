# Trader Binance — instruções de continuidade para agentes

**Papel:** roteador operacional leve. Não é contrato financeiro, freeze arquitetural ou autorização de implementação/negociação.

## Entrada em toda nova sessão

1. Consulte [Painel Mestre #1](https://github.com/maykomguerra/trader-binance/issues/1) e confira os HEADs remotos atuais de `trader-binance/develop` e, se houver reuso, de `codex-trader/develop`.
2. Leia [Project Context](docs/PROJECT_CONTEXT.md) e apenas os documentos necessários à tarefa: [Arquitetura TB-ARCH-001](docs/architecture/TB-ARCH-001-INITIAL-ARCHITECTURE-AND-REUSE.md) e [Inventário TB-001](docs/architecture/TB-001-REUSE-INVENTORY.md).
3. Identifique a **única frente READY** e diferencie entregas `DOCUMENTED`, `RATIFIED`, `PUBLISHED`, `FROZEN`, `IMPLEMENTED`, `RUNTIME_VALIDATED`, `OPERATIONALLY_AUTHORIZED`.
4. Consulte a [Issue #11 do CODEX Trader](https://github.com/maykomguerra/codex-trader/issues/11), [Authority Registry](https://github.com/maykomguerra/codex-trader/blob/develop/docs/architecture/AUTHORITY_REGISTRY.md) e [Governance Index](https://github.com/maykomguerra/codex-trader/blob/develop/docs/architecture/GOVERNANCE_INDEX.md) **somente para interpretar o componente de origem**. São autoridade do CODEX Trader, **não** do Trader Binance.
5. Reaproveite evidências e testes existentes quando relevantes; não refaça gates passados sem divergência material. Não use ZIP, chat ou README como autoridade normativa.

## Hierarquia e execução

- Architecture Owner: decisões arquiteturais e financeiras finais, ampliação de permissões e autorizações operacionais.
- ChatGPT: análise, planejamento, documentação e coordenação técnica dentro de sua delegação.
- Codex: execução de código somente em escopo aprovado; não decide políticas de Risk nem autoridade de corretora.
- Git/CI: preservam e reproduzem evidências; não autorizam negociação.

**Delegação registrada em 2026-11-08:** planejamento e documentação do **Trader Binance** estão autorizados. Não estender automaticamente a permissão a conexão de corretora, SDK de negociação, envio/cancelamento de ordens, portfólio financeiro real, Risk operacional, paper/demo trading conectado ou live. Nenhuma alteração no CODEX Trader é autorizada por este mandato.

## Segurança: não negociável

1. **Zero depósito real durante desenvolvimento/testes.** Offline primeiro; Binance Demo/Spot Testnet apenas se disponível e após autorização específica de integração e ordens exclusivamente virtuais.
2. Não instalar/importar SDK da Binance nem usar chaves, contas, endpoints privados ou negociar por inferência. Nenhuma conexão a serviço externo por default.
3. Estratégia e agentes de IA não substituem risco independente ou autorização do Owner.
4. Evidência de corretora != saldo verdadeiro; sinal != ordem; teste ≠ validação runtime; validação demo ≠ autorização live.
5. Segredos jamais são incluídos em Git, relatórios, logs ou anexos. Verifique dependências e licenças antes de copiar código.

## Reuso e entregas

- Origem exata: `codex-trader` em SHA verificado; registre path, blob, testes, dependências e modificações. Nunca importar contratos congelados/atestação/infraestrutura IBKR em bloco.
- Destino: branch candidata do `trader-binance`, PR de revisão para `develop` conforme escopo; preservar `main`. Não presumir merge nem proteção já configurada.
- Relatar: `TAREFA / BASELINE / O QUE FOI REUTILIZADO / DELTA / COMMITS-TESTES-CI / STATUS / LIMITES / PRÓXIMO PASSO ÚNICO`.
- Marcar [x] na Issue #1 apenas quando a entrega correspondente estiver verificável; conclusão documental não significa implementação.
- Economize tokens e verificações. A próxima atividade deve avançar o produto.

**Checkpoint TB-002:** interface offline/sintética com Dashboard, Mercados e Screener integrada em `develop` pelo [PR #2](https://github.com/maykomguerra/trader-binance/pull/2), squash `5af15b6f69b312efd8c5898693f1f4add2454265`. Cenarios Normal/Vazio/Defasado/Erro/Indisponível confirmados pelo Owner; [CI do último head antes do merge](https://github.com/maykomguerra/trader-binance/actions/runs/42523779885) passou. **TB-003:** núcleo Python offline cripto e EMA/SMA implementado e integrado na `develop` via [PR #3](https://github.com/maykomguerra/trader-binance/pull/3), squash `52ed44d2c2d7c51fc6dc6fd82fc813f1089e07ed`, [CI em develop](https://github.com/maykomguerra/trader-binance/actions/runs/42525155760) SUCCESS. 29 testes unitários definidos, nenhum acesso Binance, nenhuma ligação Python-React. **Próxima frente:** TB-004 — ponte offline/artefato local dos resultados e apresentação com proveniência no dashboard; preservar segregação de dados sintéticos e nada financeiro.

## Reutilização externa obrigatória em tarefas futuras — TB-REUSE-001

**Diretriz documental do Owner, 2026-11-08:** antes de criar novo algoritmo, simulador, Risk, ledger, monitoramento ou conector, consultar [TB-REUSE-001](docs/research/TB-REUSE-001-EXTERNAL-CODE-AND-RESULTS.md), [TB-001](docs/architecture/TB-001-REUSE-INVENTORY.md) e código existente no Trader Binance/CODEX Trader no HEAD atual. Escolher o **menor delta seguro**: reuso direto, adaptação, referência ou reimplementação somente quando justificada. Registrar SHA de origem, arquivo, licença, dependências, defeitos conhecidos, testes a portar e aceite no destino. Não repetir estratégia rejeitada sem hipótese nova e documentada.

Não tomar estrelas, CI ou lucro histórico alegado como prova de rentabilidade. Rejeitar look-ahead/repaint, backtest sem custos e parâmetros incompatíveis com Spot ~USD 200. Componentes externos no estudo são **candidatos**, não licença para copiar código sem escopo de implementação e nem autoridade operacional. **TB-004 foi integrada à `develop`** em [PR #4](https://github.com/maykomguerra/trader-binance/pull/4), commit `87eeb3e9b21bfc90545484058d17eec99300081e`, com CI Python/UI pós-merge `SUCCESS`. **Nova frente única: TB-005 histórico/replay offline**, com comparação dos contratos, testes e dependências do CODEX Trader antes de portar. TB-006+ permanecem backlog, não autorizado para operação financeira.

## Checkpoint TB-005-A (2026-11-08)

[PR #5](https://github.com/maykomguerra/trader-binance/pull/5) integrado em develop pelo squash `37cbe298afa944b76b2852db04b4fffabe1411ed`; [CI Python pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42529617853) `SUCCESS`. `src/trader_binance/replay.py` implementa janela causal, status por intervalo, confirmação antes do `as_of`, conflito/duplicação e veto de histórico parcial com 19 testes novos. [Manifesto](docs/implementation/TB-005-A-OFFLINE-HISTORICAL-REPLAY.md) vincula origem CODEX Trader e adaptações 24/7. **TB-005 geral EM ANDAMENTO:** próxima fatia TB-005-B de backtest somente offline, após avaliar componentes/casos de teste da origem e externos; sem ordens, Risk, ledger, corretora ou operação financeira por inferência.

## Checkpoint TB-005-B (2026-11-08)

[PR #6](https://github.com/maykomguerra/trader-binance/pull/6) integrado em `develop`, squash `745be09c0fa355b5bdfe5c7fb739e98ac7771a0f`, CI [do PR](https://github.com/maykomguerra/trader-binance/actions/runs/42531347099) e [pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42531434237) `SUCCESS`. Implementação: `src/trader_binance/offline_backtest.py` + 23 testes em `tests/test_offline_backtest.py` + exemplo `examples/offline_spot_backtest.py`, documentados em [TB-005-B](docs/implementation/TB-005-B-OFFLINE-SPOT-COSTS-AND-FILLS.md). Hipóteses explícitas: Spot long-only, preço idealizado na abertura do próximo candle, `Decimal`, taxa/slippage hipotéticas, nenhum SDK, conta, servidor, ordem ou execução conectada. Origem CODEX Trader/research externa usada como referência de invariantes e cenários, não transplante de premissas de alavancagem. **TB-005 geral segue EM ANDAMENTO; próxima frente TB-005-C**: geração causal de sinais, benchmarks e métricas offline, com avaliação incremental de custos e modelos de preenchimento. Não transformar CI em autorização de paper/demo/live.

## Checkpoint TB-005-C (2026-11-08)

[PR #7](https://github.com/maykomguerra/trader-binance/pull/7) integrado à `develop`, squash `957385cdd760f4d0af85114adf20e3a926d4cea7`, [CI do PR](https://github.com/maykomguerra/trader-binance/actions/runs/42532603411) e [CI pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42532673658) `SUCCESS`, **95 testes Python**. `src/trader_binance/strategy_research.py` gera hipóteses BUY/SELL EMA/SMA a partir do prefixo histórico efetivamente disponível no respectivo `as_of`; reutiliza `ema_close`/`sma_close` da TB-003, `query_historical` da TB-005-A, e `simulate_spot_next_open` da TB-005-B, com comparação com buy-and-hold de mesma quantidade e caixa, métricas de equity bruta/retorno simples/drawdown/fees/rejeições. Testes em `tests/test_strategy_research.py`; exemplo sintético de **perda**, não evidência de retorno real. Origem consultada: `codex-trader/develop@a6809d9`, `ema_sma_close_alignment_strategy.py`, `test_ema_sma_close_alignment_strategy.py`, holdout export; lógica/testes adaptados a Spot `Decimal` 24/7, contratos congelados não copiados. [Manifesto](docs/implementation/TB-005-C-CAUSAL-STRATEGY-RESEARCH.md). **TB-005 segue aberta**; próxima frente TB-005-D — robustez temporal (holdout/walk-forward) e stress de custos offline. Sem Binance, Risk operacional, dinheiro ou ordens externas.

## Checkpoint TB-005-D (2026-11-08)

[PR #8](https://github.com/maykomguerra/trader-binance/pull/8) integrado à `develop`, squash `9ece842e67cdf408a8630557a15e657b9c9a2557`, [CI HEAD do PR](https://github.com/maykomguerra/trader-binance/actions/runs/42533819028) e [CI pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42533914883) `SUCCESS`, **116 testes Python** (21 novos). `src/trader_binance/holdout_research.py` separa treino/holdout UTC 24/7; fixa candidatos e cenários de custos no plano; seleciona EMA/SMA somente por resultados do treino; avalia holdout e sensibilidade sem resseleção, com bloqueio de dados faltantes, conflitantes ou recebidos após o corte temporal. Estudo CODEX Trader `offline_strategy_holdout_export.py` e testes consultados em `develop@a6809d9`; lógica de fronteira e casos de teste adaptados ao domínio `Decimal` Spot, sem copiar runtime RTH/US. [Manifesto](docs/implementation/TB-005-D-SEALED-HOLDOUT-COST-STRESS.md). **TB-005 total ainda EM ANDAMENTO**: um único holdout sintético com cold-start e saldos reiniciados; próximo incremento proposto TB-005-E, avaliação multi-janelas offline. Nenhuma corretora conectada, SDK, ordem ou capital autorizado.

## Checkpoint TB-005-E (2026-11-08)

[PR #9](https://github.com/maykomguerra/trader-binance/pull/9) integrado à `develop`, squash `bc851895f451dab268070b96a12a0b271d1613a9`; [CI HEAD candidato](https://github.com/maykomguerra/trader-binance/actions/runs/42534899419) e [CI pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42534978929) `SUCCESS`, **140 testes Python** (+24 em TB-005-E). `src/trader_binance/walk_forward.py` reaproveita `evaluate_sealed_holdout` TB-005-D e avaliação de benchmarks TB-005-C para treino móvel e OOS sem sobreposição, seleção de parâmetros por fronteira histórica, estresse predeclarado e `BLOCKED` sem métricas parciais em dados insuficientes/conflitantes. A origem CODEX Trader I08B e `pooriag/crypto-strategy-backtest` serviram apenas de referências de invariantes, sem importar pandas/numpy, sessões NYSE ou premissas financeiras. [Documento](docs/implementation/TB-005-E-ROLLING-WALK-FORWARD-OFFLINE.md). Folds reinicializam saldo/indicadores; soma de PnL não é carteira composta ou comprovante de lucro. **TB-005 total aberta. Próxima frente prioritária proposta: TB-005-F, importador de histórico Spot a partir de arquivos locais com proveniência e qualidade, sem SDK, download automático, credenciais ou ordens.**

## Checkpoint TB-005-F (2026-11-08)

[PR #10](https://github.com/maykomguerra/trader-binance/pull/10) integrado à `develop`, squash `c33dbf5da4c31f9f2bfba70aadd75f8e0c639a2d`, [CI PR](https://github.com/maykomguerra/trader-binance/actions/runs/42537135925) e [CI pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42537207355) `SUCCESS` (165 testes Python, +25). Novo `src/trader_binance/local_spot_csv.py` admite exclusivamente arquivos CSV Spot locais normalizados (manifesto JSON fechado, hash SHA-256, horário UTC, preços `Decimal`, continuidade/replay TB-005-A, limites de bytes e falha fechada). CLI de verificação `examples/check_local_spot_csv.py`; demo sintética `examples/offline_local_csv_demo.py`; 48 candles importados entram no `evaluate_rolling_walk_forward` existente em teste. `UNVERIFIED_USER_DECLARATION` e `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED` são avisos de confiança **obrigatórios**; bytes consistentes ≠ fonte comprovada nem disponibilidade histórica observada. Referência lida CODEX Trader `develop@a6809d9`: `data_quality.py`, `market_bar_fingerprint.py` e contrato candidato I22C (sem transplante normativo, `float` ou alteração do CODEX). [Manifesto TB-005-F](docs/implementation/TB-005-F-LOCAL-SPOT-CSV-PROVENANCE.md). **TB-005 ainda EM ANDAMENTO. Próxima frente prioritária proposta TB-005-G: adaptador offline de históricos públicos Spot de formato nativo e checagem de integridade com fonte independente quando disponível; não iniciar download automático, SDK, paper/demo/live, credencial ou ordem.**
