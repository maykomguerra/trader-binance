# TB-REUSE-001 — Pesquisa de código aberto, evidências de sucesso e plano de reaproveitamento

**Status:** DOCUMENTADO / PUBLICADO no Trader Binance; inventário e candidatos PROPOSTOS, não componentes integrados.
**Data:** 2026-11-08.
**Autoridade:** estudo e documentação autorizados pelo Architecture Owner; **nenhuma autorização implícita** para copiar código, instalar SDK, conectar contas ou negociar.
**Controle:** [Painel Mestre #1](../../issues/1) · [Contexto do projeto](../PROJECT_CONTEXT.md) · [TB-001 — reuso interno](../architecture/TB-001-REUSE-INVENTORY.md).
**Escopo:** leitura dirigida de código, documentação, histórico público de CI e pesquisas; **não** auditoria universal linha a linha nem execução independente das suítes externas ou comprovação contábil dos retornos alegados.

## 1. Decisão de produto e regra anti-retrabalho

O projeto não deve reimplementar do zero uma funcionalidade quando existir implementação própria ou open source **tecnicamente adequada e comprovável**, desde que a adaptação seja mais barata, segura e sustentável do que reescrever. Antes de cada novo módulo: consultar a implementação existente no CODEX Trader, conferir a árvore e SHA atuais da branch `develop` de origem e a documentação TB-001; depois avaliar as referências externas listadas neste registro.

**Sucesso de engenharia ≠ sucesso financeiro.** Código, testes e CI podem confirmar comportamento técnico, mas não lucro. Um backtest com lucro anunciado não comprova rentabilidade real, principalmente para Spot sem margem, capital planejado ~USD 200 e operações de minutos a horas. Não copiar estratégias por popularidade, quantidade de estrelas ou taxa de acerto.

### Evidência exigida para reaproveitamento

1. Fonte/commit/blob específico, arquivo, licença, atribuições, dependências e interfaces.
2. Testes e CI correspondentes ao SHA, ou declarar explicitamente que ainda não foram executados/verificados.
3. Comparação: **reusar diretamente / adaptar / somente referência / rejeitar**, com custo de integração, riscos e justificativa.
4. Prova no DESTINO (testes de precisão, causalidade, segurança, persistência e fronteiras conforme a camada). Um teste aprovado na origem **não** aprova automaticamente o Trader Binance.
5. Não transferir contratos congelados, decisões normativas, permissões financeiras ou dependências da IBKR de outro projeto.

### Critérios específicos para estratégias

- Dados e universos com proveniência, timestamps e candles efetivamente fechados.
- Posição somente baseada em dados conhecidos na decisão; execução em momento posterior; evitar look-ahead, repaint e seleção de ativos com conhecimento futuro.
- Custos líquidos: taxas maker/taker configuráveis, spread, slippage, fills parciais, step/tick/notional, liquidez e latência.
- Comparação com buy-and-hold de mesma janela e mesma base de custos, alternativa de ficar em caixa e versões simples.
- Métricas: PnL líquido, profit factor, expectancy, drawdown máximo, volume de operações, dispersão de resultados, robustez por regime; win rate isolado não basta.
- Testes fora da amostra/walk-forward; registro de tentativas, sensibilidade de parâmetros e custos; resultados negativos também publicados.
- Forward em ambiente permitido e autorização separada para promoção operacional. **Nenhuma estratégia pesquisada neste documento foi aprovada para operar com capital real.**

## 2. Estado real e relação com nossas entregas

- **CODEX Trader (somente leitura):** `maykomguerra/codex-trader/develop@a6809d9ad175c0f331bfe0658082c8230fe7881e` consultado no estudo. Tem modelos de candles, feature engine, EMA/SMA e testes; consultar HEAD novamente no momento do futuro porte.
- **Trader Binance:** TB-002 entregue na `develop`: UI offline com Dashboard, Mercados e Screener, [PR #2](https://github.com/maykomguerra/trader-binance/pull/2). **Não refazer frontend do zero.**
- **TB-003 entregue:** núcleo Python offline cripto Spot com Decimal, UTC, volumes fracionários, qualidade temporal, EMA/SMA, [PR #3](https://github.com/maykomguerra/trader-binance/pull/3), [CI pós-merge SUCCESS](https://github.com/maykomguerra/trader-binance/actions/runs/42525155760). **Não duplicar Market/EMA/SMA sem desvio material comprovado.**
- **Frente prioritária única:** TB-004 — ponte offline entre resultados sintéticos do Python e React com proveniência; nenhuma conexão com corretora.

## 3. Matriz de código já disponível: seleção de candidatos (não implementados aqui)

| Classe e prioridade | Repositório/fonte fixada | Caminhos inspecionados / o que existe | Evidência de engenharia | Direção e cuidados |
| --- | --- | --- | --- | --- |
| **P0 — manter o que já temos** | [CODEX Trader @ a6809d9](https://github.com/maykomguerra/codex-trader/tree/a6809d9ad175c0f331bfe0658082c8230fe7881e), próprio | `src/codex/core/market_bar.py`, `market_series.py`, `feature_engine.py`, `ema_kernel.py`, `sma_kernel.py` | Inspeção seletiva da TB-001, código/testes identificados; parte dos conceitos implementados na TB-003 | Reusar somente partes ainda úteis; não importar runtime/contratos IBKR. Núcleo Spot já criado; não refazer o que está concluído |
| **P1 — Risk independente futuro** | [0Smallcat0/crypto-quant-signal @ c44a575](https://github.com/0Smallcat0/crypto-quant-signal/tree/c44a5752ce7aa6c464a1ba1a46e2e98705092127), MIT | `src/risk/gate.py`, `src/risk/types.py`, `src/accounting/ledger.py`; `tests/risk/test_risk_gate.py`, `tests/accounting/test_virtual_account_ledger.py` | Decisões determinísticas APPROVED/REJECTED/PAUSED/STOPPED, Decimal, eventos; [CI SUCCESS](https://github.com/0Smallcat0/crypto-quant-signal/actions/runs/39786948023) | **Adaptar seletivamente** com seus tipos/testes e uma fronteira obrigatória de veto. Não adotar a estratégia: a pesquisa do próprio autor terminou sem estratégia aprovada |
| **P1 — backtest/replay futuro** | [0xRuAI/honest-backtester @ 05c7a8b](https://github.com/0xRuAI/honest-backtester/tree/05c7a8bc6dcd1b3bb8efcf95a0c3c5340c2c0577), MIT | `backtester/engine.py`, `exits.py`, `sizing.py`, `tests/test_execution_realism.py`, `tests/test_engine_contract.py` | Entrada apenas após sinal, regras diferentes para market/limit, custos e stop; [CI SUCCESS](https://github.com/0xRuAI/honest-backtester/actions/runs/35640542085) | **Adaptar regras e testes**, não portar sem revisão: usa float no dimensionamento e não é OMS de produção |
| **P1 — validação quantitativa futura** | [pooriag/crypto-strategy-backtest @ fd210a3](https://github.com/pooriag/crypto-strategy-backtest/tree/fd210a38e4786b31acd06bc081dca9d79ecd3ff4), MIT | `src/cryptobt/backtest.py`, `walkforward.py`, `stats.py`, `tests/test_signals.py` | Custos/atrasos explícitos, testes de causalidade, walk-forward, DSR; [CI SUCCESS](https://github.com/pooriag/crypto-strategy-backtest/actions/runs/38722379364) | **Adaptar validações e testes**, não os retornos como promessa. Não importar automaticamente dados externos com licenças próprias |
| **P2 — execução Binance futura** | [Hummingbot @ 9af100d](https://github.com/hummingbot/hummingbot/tree/9af100d6822da7d2d0291a906c730ef172284ee2), Apache-2.0 | `hummingbot/connector/exchange/binance/binance_exchange.py`, `connector/client_order_tracker.py`, `test/hummingbot/connector/exchange/binance/test_binance_exchange.py` | Tratamento de resposta incerta `503/UNKNOWN`, regras de símbolos e rastreio de ordens, testes presentes | **Reaproveitar cenários e padrões de reconciliação** em módulo de integração expressamente autorizado no futuro. Não instalar SDK nem copiar o pacote inteiro agora |
| **P2 — dashboard/qualidade futura** | [chrisleekr/binance-trading-bot @ b4a1913](https://github.com/chrisleekr/binance-trading-bot/tree/b4a19132dac307580f71542c15e3d0509cf59d0b), Apache-2.0 | `apps/api/src/lib/order-feasibility.ts`, `routes/kill-switch.ts`, `apps/web/src/features/dashboard/components/equity-pnl-card.tsx`, `backtest/components/gate-scorecard.tsx` | CI [SUCCESS em commit de PR](https://github.com/chrisleekr/binance-trading-bot/actions/runs/42506864610), sem declarar que foi no HEAD principal; distinção de taxas estimadas/desconhecidas no PnL | **Adaptar UX e validação de ordem**, sem trocar React existente ou importar Redis/PostgreSQL sem necessidade |
| **P2 — recuperação/persistência futura** | [gistrec/trade-lab @ f7a29de](https://github.com/gistrec/trade-lab/tree/f7a29deb5b2aadc67a5acefaf7db271e68917c9e), MIT | `src/trade_lab/execution/clientorder.py`, `order_state.py`, `journal.py`, `monitoring/README.md` | client order ID determinístico; escrita com fsync/replace; journal por ambiente e monitor somente leitura; [CI SUCCESS](https://github.com/gistrec/trade-lab/actions/runs/40402539652) | **Adaptar padrões** após definição do estado de ordens. Código de tamanho financeiro também usa floats; publicação em live não comprova lucro |
| **P3 — referência, sem porte integral** | [Freqtrade @ 58d4e71](https://github.com/freqtrade/freqtrade/tree/58d4e710f9bb0fdb25116e4c64261909dc2f6762), GPL-3.0 | `freqtrade/optimize/backtesting.py`, `docs/lookahead-analysis.md`, `exchange/binance.py` | [CI SUCCESS](https://github.com/freqtrade/freqtrade/actions/runs/42405762093) | Estudar protocolos de análise e testes; não copiar em bloco diante de dependências e obrigações da GPL |
| **P3 — referência arquitetural** | [NautilusTrader](https://github.com/nautechsystems/nautilus_trader), LGPL-3.0 | `docs/concepts/execution/reconciliation.md` | Modelo de recuperação e conciliação documentado; não executado na pesquisa | Usar como referência de requisitos; evitar incorporar Rust por sofisticação sem necessidade |

**Atenção à classificação:** CI de origem confirma o workflow informado para aquele commit, não valida isoladamente lucro, segurança integral, cobertura universal ou funcionamento no Trader Binance.

## 4. Estudos de rentabilidade: resultados relatados, não estratégias aprovadas

| Fonte | Resultado divulgado pelo autor | Desvio material / restrição | Decisão |
| --- | --- | --- | --- |
| [PravarP11, Trend Retest 15m](https://github.com/PravarP11/multi-timeframe-trend-retest-strategy/tree/f750f2ba12a83ace5de0f2e6d056bfcdaa6fe171) | Profit factor OOS médio 2,03; retorno médio +13,64% | `oos_validation.py` usa comissão 0,02% por operação e capital de US$ 1 milhão; sem CI encontrado; universo e custos precisam de verificação; não equivale a Spot US$ 200 | **OBSERVAÇÃO / NÃO IMPORTAR COMO LUCRO COMPROVADO** |
| [EstebanSP23 Quattro Donchian](https://github.com/EstebanSP23/crypto_systematic_research/tree/5df0c43f6d48b7d8dbb74843d6747e5ddbb6819b/2_strategies/01_quattro_donchian) | Backtest positivo e walk-forward reportados | Estratégia de perpétuos com pirâmide, drawdown ~37,5%, sem comprovação financeira independente | **NÃO PORTAR diretamente para Spot** |
| [EstebanSP23 BTC 5 EMA + EMA 200](https://github.com/EstebanSP23/crypto_systematic_research/tree/5df0c43f6d48b7d8dbb74843d6747e5ddbb6819b/2_strategies/03_five_ema_filter) | Retornos históricos positivos reportados | Próprio README declara falta de walk-forward formal, 100% da conta por posição, drawdown elevado; estratégia semanal e não intraday | **BENCHMARK DE PESQUISA, sem aprovação financeira** |
| [gistrec TSMOM + SMA200](https://github.com/gistrec/trade-lab/blob/f7a29deb5b2aadc67a5acefaf7db271e68917c9e/RESULTS.md) | Sharpe OOS concatenado +1,48 anunciado | Próprio estudo registra DSR conservador ~0,037, convenções distintas e que live não prova lucro | **NÃO PROMOVER sem evidência nova** |

### Lista de abordagens que não repetiremos automaticamente

- [Esteban — oito estratégias rejeitadas](https://github.com/EstebanSP23/crypto_systematic_research/blob/5df0c43f6d48b7d8dbb74843d6747e5ddbb6819b/3_dead_strategies/README.md): overfitting, taxas consumindo ganhos, drawdowns excessivos.
- [pooriag — BTC/ETH spot](https://github.com/pooriag/crypto-strategy-backtest): regras simples não superaram buy-and-hold com confiança estatística convincente; algumas reduziram drawdown.
- [Chocotrader research](https://github.com/cbenitezpy/chocotrader-research): estudo Binance Spot com resultado OOS negativo; não repetir as variantes fracassadas sem hipótese material nova.
- [0Smallcat — fechamento de pesquisa](https://github.com/0Smallcat0/crypto-quant-signal): seus validadores/Risk são relevantes, mas **nenhuma estratégia passou os critérios do autor**.
- [Bill9417 — case study](https://github.com/Bill9417/crypto-trading-bot/blob/main/docs/CASE_STUDY.md): relatos de repaint, taxa de acerto enganosa e 48 configurações que não provaram lucratividade. Não copiar fonte sem auditoria.

Se alguma futura hipótese retomar uma estratégia rejeitada, abrir justificativa técnica concreta apontando qual defeito é resolvido. Não usar tempo apenas para repetir a otimização.

## 5. Backlog executável, sem criar várias frentes READY

O planejamento abaixo determina **como** executar os reaproveitamentos; ele **não** concede autorização para implementar, não declara novo PR e não muda a prioridade do Painel Mestre.

| Ordem | Identificador proposto | Incremento, fonte | Critérios de aceite (sintéticos/offline) | Estado |
| --- | --- | --- | --- | --- |
| 1 | **TB-004** | Ponte offline Python TB-003 → Dashboard TB-002; reutilizar DTOs e fixtures próprias | Export determinístico local, esquema e proveniência; estados normal/vazio/erro/defasado; nenhum HTTP externo, SDK ou credencial; testes/CI e revisão visual | **ÚNICA FRENTE PRIORITÁRIA / escopo a delimitar** |
| 2 | **TB-005 (proposto)** | Replay e backtesting causal; estudar 0xRuAI + pooriag + CODEX histórico | Custos parametrizáveis, execução posterior ao sinal, resultados reproduzíveis, teste de simultaneidade SL/TP, comparação benchmark, walk-forward e test-case originário adaptado; zero ordens | PENDENTE / NÃO AUTORIZADO |
| 3 | **TB-006 (proposto)** | Risk independente e ledger virtual; estudar 0Smallcat e CODEX persistência | Veto se falta contexto, regra de Spot long-only, filtros/notional, sem saldo negativo, perdas/drawdown/stale, registro imutável, idempotência e falha/restart; teste impedindo bypass por estratégia/IA | PENDENTE / NÃO AUTORIZADO |
| 4 | **TB-007 (proposto)** | Simulação integrada de sinais → risco → fills virtuais → ledger → dashboard | Nenhum caminho de execução contorna Risk, cenários parciais/falhas, custo líquido e divergências visíveis; replay determinístico e testes adversariais | PENDENTE / NÃO AUTORIZADO |
| 5 | **TB-008 (proposto)** | Pesquisa formal Binance Spot APIs/Demo vs Spot Testnet, Hummingbot; **somente estudo documental primeiro** | Disponibilidade regional e regras de símbolo verificadas nas fontes oficiais, erros 503/UNKNOWN, IDs, limites, precisão, contrato de ambiente e autorização separada para qualquer networking/SDK/ordens | PENDENTE / PESQUISA SEM CONEXÃO |

**Para cada incremento:** Codex primeiro lista baseline de `develop` atual, componente interno existente, candidatos externos e diferença mínima; entrega allowlist de arquivos, licenças, dependências transitivas, plano de testes e PR revisável. Só declara IMPLEMENTADO se há código no destino; só VALIDADO se testes pertinentes foram observados no commit correspondente.

Não transformar a lista em múltiplas tarefas simultâneas. Fechar TB-004 antes de promover TB-005; futuras numerações são sugestivas e dependem do Painel Mestre vigente.

## 6. Premissas para simulação de conta pequena

Exemplo exclusivamente hipotético: duas operações de notional ~US$ 200 com 0,10% de taxa por lado (compra/venda) correspondem a US$ 0,40 de taxas; 0,03% adicional de slippage por lado seriam US$ 0,12; total US$ 0,52, ~0,26% do capital usado, antes de eventual spread adicional. **Não são taxas verificadas para uma conta individual.** A conta pode ter mínimos, filtros e comissões diferentes por mercado/par/ordem.

Nunca fixar o mínimo de ordem arbitrariamente. Na fase autorizada de integração, consultar [filtros Spot oficiais](https://github.com/binance/binance-spot-api-docs/blob/master/filters.md) e [documentação Binance](https://developers.binance.com/docs/binance-spot-api-docs/filters), distinguindo `PRICE_FILTER`, `LOT_SIZE`, `MARKET_LOT_SIZE`, `MIN_NOTIONAL` / `NOTIONAL`, limites de porcentagem e negociação permitida. A presença de uma API não autoriza conectá-la.

## 7. Licenças, segurança e custos

- **MIT** (0Smallcat, 0xRuAI, pooriag, gistrec, Esteban): cópia/adaptação geralmente permitidas com preservação das atribuições/licença, sujeito às demais dependências/dados.
- **Apache-2.0** (Hummingbot, chrisleekr): preservar avisos/licenças/NOTICE quando aplicável e revisar dependências.
- **GPL-3.0** (Freqtrade): avaliar obrigações de distribuição/código derivado antes de importar; preferência inicial por referência de testes, sem cópia maciça.
- **LGPL-3.0** (NautilusTrader): considerar obrigações e complexidade; sem adoção de runtime Rust por default.
- Licença dos dados ≠ licença do código. Não importar datasets com restrições de redistribuição e uso sem validação.
- Preferir dependências gratuitas/open source e execução local; nenhuma compra de API, nuvem, serviço IA ou SDK apenas por conveniência.
- Proibido: copiar segredos, ativar live, importar conector operacional sem aprovação, mandar ordens mesmo virtuais, alterar CODEX Trader ou transferir decisões congeladas.

## 8. Rastreabilidade e revisão

**Identidade dos commits consultados em 08/11/2026:**
- CODEX Trader `develop@a6809d9ad175c0f331bfe0658082c8230fe7881e`.
- Freqtrade `develop@58d4e710f9bb0fdb25116e4c64261909dc2f6762`.
- Hummingbot `master@9af100d6822da7d2d0291a906c730ef172284ee2`.
- chrisleekr `main@b4a19132dac307580f71542c15e3d0509cf59d0b`.
- 0Smallcat `main@c44a5752ce7aa6c464a1ba1a46e2e98705092127`.
- 0xRuAI `main@05c7a8bc6dcd1b3bb8efcf95a0c3c5340c2c0577`.
- pooriag `main@fd210a38e4786b31acd06bc081dca9d79ecd3ff4`.
- gistrec `main@f7a29deb5b2aadc67a5acefaf7db271e68917c9e`.

**Qualidade do estudo:** arquivos e trechos relevantes consultados, commits e workflows encontrados. Nenhum teste externo foi reproduzido por este trabalho; resultados de rentabilidade são declarações de terceiros e **não** constituem certificação. A frente prioritária e os estados reais devem sempre ser verificados no [Painel Mestre #1](https://github.com/maykomguerra/trader-binance/issues/1) em cada nova sessão.

**Conclusão:** o valor imediato desta pesquisa é substituir reimplementação desnecessária por reaproveitamento testável, preservar entregas TB-002/TB-003 e organizar a execução a partir da TB-004; não criar mais estudos paralelos sem divergência ou nova evidência material.
