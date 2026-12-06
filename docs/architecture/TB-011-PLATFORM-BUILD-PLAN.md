# TB-011 — Plano de construção da plataforma sem estratégia aprovada

**Estado:** DOCUMENTED (proposta). Não é autorização de implementação conectada, de ordens ou de capital.
**Data:** 2026-12-06. **Baseline:** `develop` em `2c04102` (PR #52); D-036 (encerramento do TB-010) no PR #54, ainda aberto.
**Origem da frente:** o Owner encerrou a busca TB-010 sem finalista, com o juiz 2025–2026 selado (D-036). A próxima frente é construir a plataforma em si, sem depender de uma estratégia aprovada.

## 1. Objetivo

Ter, até o fim do TB-011, um **paper trading offline completo e auditável**:

```
dados históricos (≤ 2024) → estratégia (ou caixa) → motor de risco → corretora simulada
   → estado financeiro (ledger) → diário/auditoria → monitoramento (relatório + UI)
```

Cada seta é um contrato explícito, e nenhum caminho chega à corretora simulada sem passar pelo motor de risco. Quando houver estratégia aprovada, ou mandato para Testnet/Demo, troca-se só a ponta (fonte de dados ou corretora), não o miolo.

**Fora de escopo:** Binance autenticada, SDK, credenciais, Testnet/Demo, ordens reais, capital, dados de 2025–2026, nova família de estratégia.

## 2. O que já existe e será reaproveitado

| Peça | Onde | Como entra no TB-011 |
| --- | --- | --- |
| Motor de risco independente (2% por operação, trava mensal 6%, corte por drawdown, grupo BTC+ETH, mínimo de ordem, limites diários, auditoria SHA-256) | `src/trader_binance/risk_engine.py` (TB-007-A, TB-009-A) | **Sem mudança de regra.** Passa a receber o `AccountSnapshot` do ledger, e não de uma carteira privada de cada estudo. |
| Lógica de carteira multi-moeda (caixa, posições, execução no próximo open, taxa, slippage, marcação, pico, início do mês) | `_Portfolio` em `src/trader_binance/xs_momentum.py:260-345` (TB-006-F) | **Extrair e generalizar** para o ledger público (fatia B) e a corretora simulada (fatia C). O estudo P4 passa a usar a peça nova e precisa reproduzir o resultado arquivado exatamente. |
| Custos, fill no próximo open, motivos de rejeição | `src/trader_binance/offline_backtest.py` (TB-005-B) | `CostAssumptions` e `RejectionReason` reutilizados na corretora simulada. |
| Replay causal 24/7 com recibos de vela | `src/trader_binance/replay.py` (TB-005-A) | Fonte de dados do loop de paper trading (fatia D). |
| Contrato de estratégia (`StrategySpec`, alvo de exposição) | `src/trader_binance/strategy_plugin.py` (TB-006-A) | Estratégias de exercício no loop. Caixa vira alvo explícito (ver §4). |
| Diário diário encadeado (inclusive dia sem operação, com motivo) e `DecisionRecord` | `daily_journal.py` (TB-009-A), `confluence.py:552` | Diário e registro de decisão do loop. |
| Cadeia SHA-256 append-only | `research_ledger.py`, `risk_engine.py:486-540` | Mesmo padrão no ledger financeiro e no log de ordens. |
| Coletor público e conversor com custódia | `public_archive_collector.py`, `tb010_public_data.py`, `binance_spot_archive.py` | Dados ≤ 2024 já coletados na máquina do Owner; nada novo a coletar. |
| UI React (Dashboard, Mercados, Screener) e exportação JSON | `frontend/`, `offline_export.py` (TB-002, TB-004) | Nova página de monitoramento a partir de um JSON exportado (fatia E). |
| Gestor de exposição D4 (rejeitado, D-034) | `research/tb010/exposure.py` | Apenas como **estratégia de exercício** rotulada "REJEITADA", reimplementada em stdlib dentro do contrato `StrategySpec`. Não é candidata. |
| Externos (TB-REUSE-001) | 0Smallcat `src/accounting/ledger.py` e `src/risk/gate.py` (MIT); gistrec/trade-lab `clientorder.py`, `order_state.py`, `journal.py` (MIT); chrisleekr `order-feasibility.ts`, `kill-switch.ts`, `equity-pnl-card.tsx` (Apache-2.0) | **Referência de cenários de teste e padrões** (ID de ordem determinístico, escrita com fsync/replace, distinção de taxa estimada). Sem cópia de código sem registrar SHA e licença na fatia. |

**Lacunas reais hoje:** não há estado financeiro único (cada estudo tem a sua carteira privada), não há corretora simulada com filtros da Binance como contrato, não há loop contínuo com retomada após queda, não há kill switch e não há tela de monitoramento de conta.

## 3. Fatias (uma frente por vez, um PR cada)

### TB-011-A — Correções mínimas da auditoria (pesquisa)
- **Estado:** IMPLEMENTED ([doc](../implementation/TB-011-A-LAB-FIXES-AND-CASH-RISK-BOOK.md), D-038), com o avaliador de pesquisa com caixa explícito e RiskEngine.
- **Objetivo:** fechar os quatro defeitos confirmados na D-035 enquanto o contexto está fresco, sem reabrir D1/D1b.
- **Mudanças:** exatamente as do §6 da [auditoria](../validation/TB-010-F-AUDIT-METHODOLOGY-RESULT.md): C1 (buracos de velas em `features.py`), C2 (`known` × `executable`; sem execução fica em caixa), C3 (DSR por frequência), C4 (portão 7 sobre pesos mantidos) e `available_ms` no painel.
- **Aceite:** os 4 `expectedFailure` viram testes normais e passam; vereditos arquivados não mudam; nenhum parâmetro alterado.
- **Tamanho:** pequeno, só `research/`. Pode ser adiada sem bloquear B–E, porque a plataforma (`src/`) não usa `research/tb010/`.

### TB-011-B — Estado financeiro (ledger contábil)
- **Estado:** IMPLEMENTED ([doc](../implementation/TB-011-B-FINANCIAL-LEDGER.md)); P4 reproduzido exatamente em dados sintéticos e nos dados reais.
- **Objetivo:** uma única fonte de verdade de caixa, posições e resultado, em `Decimal`.
- **Mudanças:** módulo `src/trader_binance/ledger.py` com eventos append-only encadeados por SHA-256: `VIRTUAL_DEPOSIT` (só no início), `FILL`, `FEE`, `MARK`. Saldo por ativo (USDT + moedas), preço médio, PnL realizado e não realizado, pico e patrimônio no início do dia e do mês. `to_account_snapshot()` produz o `AccountSnapshot` do motor de risco. Estado reconstruído só pela releitura do arquivo.
- **Invariantes testados:** nenhum saldo negativo; conservação (caixa + valor das posições + taxas pagas = depósito + PnL); reconstrução idêntica após reabrir; cadeia adulterada é recusada; nenhum evento de saque ou depósito depois do início.
- **Aceite:** o estudo P4 (TB-006-F) refeito sobre o ledger reproduz o resultado arquivado exatamente.

### TB-011-C — Corretora simulada (paper broker)
- **Estado:** IMPLEMENTED ([doc](../implementation/TB-011-C-SIMULATED-SPOT-BROKER.md)), só dados sintéticos.
- **Objetivo:** o contrato de execução que, no futuro, o adaptador Testnet vai implementar sem mudar o resto.
- **Mudanças:** `ExecutionPort` (protocolo) e `SimulatedSpotBroker`: `OrderIntent` com `client_order_id` determinístico; validação de filtros **declarados** (`PRICE_FILTER`, `LOT_SIZE`, `NOTIONAL`, status do símbolo, inclusive `CANCEL_ONLY`); estados `NEW → FILLED | REJECTED | EXPIRED`; fill no próximo open com taxa e slippage; injeção de falhas para teste (sem vela, resposta desconhecida, rejeição).
- **Aceite:** nenhuma quantidade é arredondada para cima; ordem abaixo do mínimo é recusada com motivo; ordem repetida com o mesmo `client_order_id` não executa duas vezes; o fill vira evento no ledger.

### TB-011-D — Loop de paper trading offline com kill switch
- **Estado:** RUNTIME_VALIDATED offline ([doc](../implementation/TB-011-D-OFFLINE-PAPER-LOOP.md), [resultado 2024](../validation/TB-011-D-PAPER-LOOP-2024-RUNTIME-RESULT.md)).
- **Objetivo:** juntar tudo num processo que roda vela a vela e pode ser parado e retomado.
- **Mudanças:** orquestrador `paper_loop.py` + CLI `examples/run_offline_paper.py`: replay ≤ 2024 → estratégia → `RiskEngine` (obrigatório) → corretora simulada → ledger → diário. Kill switch em três formas: manual (arquivo de parada lido a cada vela), automático por dado velho ou buraco, automático por invariante quebrada no ledger ou na cadeia de auditoria. Após o kill switch, só saídas são permitidas. Estratégias de exercício: `CASH` (padrão: nunca opera e registra NO_TRADE com motivo), `BUY_HOLD_BTC` e `D4_MA50` (rótulo "REJEITADA, só para exercitar").
- **Aceite:** parar no meio e retomar gera arquivos byte a byte iguais aos de uma execução contínua; nenhum caminho chama a corretora sem decisão de risco (teste que tenta contornar e falha); 1 ano de 2024 em BTC/ETH 1h roda na máquina do Owner (RUNTIME_VALIDATED offline). A mesma execução em 200 USDT virtuais informa quantas ordens seriam recusadas por mínimo de ordem.

### TB-011-E — Monitoramento
- **Objetivo:** ver a conta simulada como um operador veria.
- **Mudanças:** `paper_report.py` exporta JSON a partir do ledger e dos diários (patrimônio, caixa, posições, decisões de risco por motivo, rejeições da corretora, estado do kill switch, alertas). Nova página "Conta simulada" na UI, com selo SIMULADO em todos os valores e distinção entre taxa estimada e observada.
- **Aceite:** os números da tela batem com a releitura do ledger; teste de UI com fixture; nenhuma chamada de rede.

### Depois do TB-011 (fora deste plano, cada item exige decisão do Owner)
1. Paper trading **para frente** com velas públicas anônimas posteriores ao juiz (a partir de 2026-12), mantendo 2025-01 a 2026-11 selado.
2. Adaptador Testnet/Demo (TB-008), que implementa o mesmo `ExecutionPort` com saldo virtual.
3. Nova família de estratégia, se o Owner reabrir a pesquisa; a auditoria recomenda a combinação seleção D1b × exposição D4 × motor de risco, com caixa explícito.

## 4. Caixa como opção explícita

Recomendação da auditoria (C5) aplicada à plataforma, e não só à pesquisa:
- O alvo de qualquer estratégia é uma **alocação que soma 1 incluindo `USDT`**. Ficar 100% em caixa é um alvo válido e é o padrão quando não há estratégia aprovada, quando o dado está velho ou quando o kill switch está ativo.
- Uma estratégia nunca é obrigada a estar investida. "Escolha sem preço de execução fica em caixa" vale para a corretora simulada.
- Todo relatório compara a estratégia com o próprio caixa, além do BTC.

## 5. Decisões e parâmetros

| Tema | Proposta | Quem decide |
| --- | --- | --- |
| Capital virtual do paper trading | **10.000 USDT virtuais** (decisão do Owner, 2026-12-06, D-037), com execução de verificação também em 200 USDT para ver mínimos de ordem e taxas como pesariam no capital real. Só simulação: o capital real planejado continua ~US$ 200 e não há depósito. Ver §5.1 | Owner (decidido) |
| Trava mensal de 6% e limite BTC+ETH ≤ 50% (D-018 ainda provisórios) | Mantidos como estão no paper trading; revisão só com os dados do próprio paper trading | Owner |
| Filtros de símbolo | Valores **declarados** num arquivo versionado, copiados da documentação pública; nunca buscados da API nesta frente | Agente |
| Persistência | JSONL append-only com cadeia SHA-256 e escrita com fsync, como os ledgers atuais; SQLite (stdlib) só se o volume exigir | Agente |
| Dependências | `src/` continua só stdlib (D-004); sem rede no pacote (D-002) | Já decidido |

### 5.1 Efeito do capital virtual de 10.000 USDT

O depósito virtual é um parâmetro do ledger (`VIRTUAL_DEPOSIT`), não muda código nem regra. O que muda em relação a 200 USDT:

| Item | Em 10.000 USDT virtuais | Consequência |
| --- | --- | --- |
| Mínimo de ordem (`NOTIONAL`/`LOT_SIZE`, ~5 USDT nos pares `*USDT`, valor declarado) | Quase nunca impede uma ordem | Em 200 USDT, 2% de risco são 4 USDT e várias ordens ficariam abaixo do mínimo e seriam recusadas. Por isso a fatia D roda também uma vez em 200 USDT e o relatório mostra quantas ordens seriam recusadas no capital real. |
| Taxas (percentuais, 0,1% declarado) | Mesmo peso em %; valores absolutos 50× maiores | Não há taxa fixa por ordem, então o retorno percentual não muda com o capital. |
| Limites da D-018 (2% por operação, trava mensal 6%, BTC+ETH ≤ 50%, −20% a cada −10% de queda) | Sem mudança: são percentuais e escalam sozinhos | 2% de 10.000 = 200 USDT de risco virtual por operação, igual a todo o capital real planejado. Isso só vale na simulação; nenhum limite muda sem decisão do Owner. |
| Arredondamento de quantidade (`LOT_SIZE`, sempre para baixo) | Erro de arredondamento desprezível | Em 200 USDT o arredondamento pesa mais; também aparece na execução de verificação. |
| Slippage e impacto de mercado | Ordens de até ~5.000 USDT em BTC/ETH: impacto ainda desprezível | O modelo de slippage fixo continua adequado para BTC/ETH; em moedas pequenas seria otimista. |

Resultado: 10.000 USDT deixa os testes mais legíveis e sem recusas por mínimo, mas esconde o atrito do capital real. A execução de verificação em 200 USDT fica no aceite da fatia D.

## 6. Ordem e esforço

| Ordem | Fatia | PRs | Depende de |
| --- | --- | --- | --- |
| 1 | B — ledger | 1 | — |
| 2 | C — corretora simulada | 1 | B |
| 3 | D — loop + kill switch | 1–2 | B, C |
| 4 | E — monitoramento | 1 | D |
| paralela/opcional | A — correções da auditoria | 1 | — |

**Recomendação:** começar por **B**, porque é a peça de que todas as outras dependem e porque extrair a carteira do P4 dá um teste de reprodução exato de graça. A fatia A fica para quando a pesquisa for reaberta, ou para um intervalo entre fatias, já que não bloqueia a plataforma.

## 7. Limites

- Paper trading offline sobre histórico não é validação runtime em corretora nem autorização para operar.
- O capital virtual de 10.000 USDT é só da simulação. O capital real planejado continua ~US$ 200, sem depósito durante o desenvolvimento, e os limites da D-018 não mudam sem decisão do Owner.
- Nenhuma estratégia de exercício é candidata; os resultados delas não são evidência de lucro.
- Filtros e taxas declarados podem divergir dos atuais da Binance; a verificação oficial é da fase TB-008.
- Os avisos `UNVERIFIED_SIDECAR_ORIGIN` e `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED` continuam valendo sobre os dados.
