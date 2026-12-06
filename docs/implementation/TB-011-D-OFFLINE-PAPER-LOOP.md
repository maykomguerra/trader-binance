# TB-011-D — Loop de paper trading offline com kill switch

**Estado: IMPLEMENTED (dados sintéticos no CI).** Execução de 2024 em BTC/ETH 1h na máquina do Owner ainda pendente: só depois dela a fatia vira RUNTIME_VALIDATED (offline). Fatia TB-011-D do [plano TB-011](../architecture/TB-011-PLATFORM-BUILD-PLAN.md). Não muda limite da D-018 nem o capital virtual da D-037. Sem Binance, SDK, credenciais, rede, ordens reais ou dados de 2025–2026.

## Definição da fatia

| Item | Conteúdo |
| --- | --- |
| Objetivo | Um processo que roda vela a vela (1h) e junta estratégia (ou caixa) → `RiskEngine` → corretora simulada → ledger → auditoria/diário → resumo, podendo ser parado e retomado. |
| Estado inicial | `develop` em `2ea2646` (PR #63); TB-011-B e TB-011-C mergeadas. |
| Reaproveitado | `FinancialLedger` (TB-011-B), `SimulatedSpotBroker`/`ExecutionPort` e filtros declarados (TB-011-C), `RiskEngine`/`RiskPolicy` padrão e trilha de auditoria (TB-007-A, D-018 sem mudança), `DailyRecord` e formato do diário (TB-009-A), leitor estrito `parse_hourly` dos ZIPs públicos já coletados (TB-010-A). D4 reimplementado em stdlib a partir de `research/tb010/exposure.py` (mesmo repositório). Nenhum código externo copiado. |
| Aceite (plano) | Parar e retomar dá arquivos byte a byte iguais; nenhum caminho chega à corretora sem decisão de risco; 2024 BTC/ETH 1h roda na máquina do Owner; a mesma execução em 200 USDT informa as recusas por mínimo de ordem. |
| Restrições | Só stdlib, sem rede (D-002, D-004); fim da janela ≤ 2025-01-01 (D-036); só dados locais. |

## O que foi feito

`src/trader_binance/paper_loop.py` e `examples/run_offline_paper.py`:

- **Cadeia por tick (fechamento de cada vela de 1h):** (1) ordens decididas no tick anterior executam na abertura desta vela; (2) o ledger marca as posições (a cada hora com posição; em todo fechamento diário); (3) checagem de integridade; (4) kill switch; (5) stop intradiário; (6) às 00:00 UTC, decisão diária da estratégia; (7) diário do dia e linha do tick (commit).
- **Estratégia:** função pura sobre barras **diárias completas** (agregadas das velas de 1h) que devolve uma alocação com soma ≤ 1; o resto é USDT. Não recebe motor de risco, corretora nem ledger. Alvo inválido (soma > 1, peso negativo, símbolo desconhecido) é tratado como caixa, com motivo `INVALID_TARGET`.
  - `CASH` (padrão): nunca investe; todo dia fica `NO_TRADE` com `STRATEGY_TARGET_CASH`.
  - `BUY_HOLD_BTC`: quer 100% BTC; o motor de risco decide quanto.
  - `D4_MA50`: rótulo `REJECTED_D-034_EXERCISE_ONLY`; média de 50 dias e vol-alvo 50% (D-033), só para exercitar o loop. Não é candidata.
- **Risco obrigatório:** entrada = `RiskEngine.evaluate_entry` (2% por operação com stop de 2×ATR(20) **diário**, trava mensal 6%, corte por drawdown, BTC+ETH ≤ 50%, mínimo de ordem); saída = `record_exit`. A decisão é gravada na auditoria encadeada **antes** de a ordem ir à corretora, que por sua vez recusa ordem sem decisão correspondente (TB-011-C). Entradas pendentes do mesmo tick entram no snapshot, para o limite do grupo valer entre BTC e ETH.
- **Stop intradiário:** o stop da decisão de risco é checado em **cada fechamento de 1h**, e a saída é na abertura da hora seguinte (convenção da TB-007-A; nenhum preço intrabarra é inventado). O sinal continua diário.
- **Sem pirâmide nem rebalanceamento** (regra do motor de risco): entra quando zerado e com alvo > 0; sai quando o alvo é 0 ou o stop é atingido.
- **Kill switch, travado até o operador limpar** (`--clear-kill-switch`, que exige remover o arquivo antes e fica registrado no log):
  - `MANUAL`: arquivo `KILL_SWITCH` na pasta da execução, lido a cada vela;
  - `DATA_STALE`: algum símbolo sem vela fechada no tick (buraco ou dado velho);
  - com `MANUAL` ou `DATA_STALE`, só saídas (estratégia e stop) são permitidas;
  - `INTEGRITY`: invariante do ledger quebrada, ou um arquivo cuja última linha não bate com a cabeça SHA-256 em memória. Esse **para o loop** sem escrever mais nada (só `summary.json` com `HALTED_INTEGRITY`; código de saída 3), porque o estado deixou de ser confiável. Endurece o plano, que só pedia "só saídas".
- **Parar e retomar:** todos os arquivos são append-only com fsync; a linha do tick (`ticks.jsonl`) é gravada por último e guarda as cabeças dos outros arquivos, servindo de marca de commit. Ao retomar, tudo é reconstruído só pelos arquivos e pelas mesmas velas; se os arquivos foram além do último tick confirmado (queda no meio do tick), a retomada é recusada. Nenhum horário de relógio é gravado. `run.json` fixa configuração, SHA-256 dos dados, dos filtros e da política; outra configuração na mesma pasta é recusada.
- **Posição abaixo do mínimo (poeira):** se a venda de uma posição é recusada por `NOTIONAL`/`LOT_SIZE`, ela é tentada de novo só uma vez por dia (não a cada hora) e aparece em `positions_below_exchange_minimum`.
- **Monitoramento mínimo:** `summary.json` (reescrito a cada parada) com patrimônio, caixa, posições, retorno, queda máxima marcada, taxas estimadas, ordens por estado, recusas da corretora e do risco por motivo, **recusas por mínimo de ordem** (risco + corretora), dias com e sem operação, estado do kill switch, poeira, cabeças SHA-256 e retorno do preço do BTC sem custos como referência. A página de UI é a TB-011-E.
- **Verificação em 200 USDT:** `--verification-200` repete a mesma execução com 200 USDT virtuais em `<pasta>-200usdt` e imprime as recusas por mínimo.

Arquivos por execução: `run.json`, `ledger.jsonl`, `orders.jsonl`, `risk_audit.jsonl`, `journal.jsonl`, `ticks.jsonl`, `summary.json`.

## Como rodar (máquina do Owner, dados TB-010-A já coletados)

```powershell
$env:PYTHONPATH = "src"
python examples/run_offline_paper.py --data-dir C:\TraderBinanceData\tb010 `
  --run-dir C:\TraderBinanceData\paper\d4-2024 --strategy D4_MA50 --verification-200
```

Outubro a dezembro de 2023 servem só de aquecimento dos indicadores diários (`--warmup-from 2023-10`); a conta começa em 2024-01-01. Repetir o comando retoma; `--until AAAA-MM-DD` pausa antes.

## Testes

`tests/test_paper_loop.py` (18): janela selada e estratégia desconhecida recusadas; validação de alvo; `CASH` sem ordem e com diário diário e motivo; `BUY_HOLD_BTC` com toda ordem precedida de decisão auditada e limite de 50% do grupo; `D4_MA50` rotulada e executando; parar/retomar em três pontos (inclusive no meio do dia) igual byte a byte à execução contínua, para `BUY_HOLD_BTC` e `D4_MA50`; configuração diferente na mesma pasta recusada; kill switch manual travado, sem entradas e com saídas; limpeza pelo operador; buraco de dados aciona `DATA_STALE`; stop intradiário decidido no fechamento da hora da queda; adulteração no meio da execução para o loop (`HALTED_INTEGRITY`) e a reabertura também recusa; arquivo além do último tick recusado; alvo inválido fica em caixa; capital mínimo conta recusas e nenhuma ordem chega à corretora; poeira tentada só uma vez por dia; CLI com ZIPs sintéticos no layout TB-010-A, pausa, retomada, rodada de 200 USDT e recusa de 2025.

Núcleo: 449 testes OK; `ruff check src tests examples research` OK.

## Limites

`OFFLINE_SIMULATION_ONLY`, `DECLARED_FILTERS_UNVERIFIED`, `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`, `NO_PARTIAL_FILLS_NO_BOOK`, `STOP_ON_HOURLY_CLOSE_GAP_CAN_EXCEED_BUDGET`, `NO_REBALANCING_OF_OPEN_POSITIONS`, `EXERCISE_STRATEGIES_NOT_CANDIDATES`, `NOT_RUNTIME_VALIDATED_YET` (falta a execução de 2024 na máquina do Owner), `NO_TRADING_AUTHORIZATION`.
