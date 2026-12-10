# TB-011-E — Conta simulada com as execuções reais de 2024 (offline)

**Estado: RUNTIME_VALIDATED (offline).** Relatório da [TB-011-E](../implementation/TB-011-E-SIMULATED-ACCOUNT-MONITORING.md) gerado e aberto na página "Conta simulada" na máquina do Owner, em 2026-12-06, sobre as execuções de 2024 da [TB-011-D](TB-011-D-PAPER-LOOP-2024-RUNTIME-RESULT.md). Não é validação de estratégia nem autorização para operar.

## Como foi feito

- Código: `develop` em `dec14a9` (merge do PR #66), numa worktree temporária, já removida. O checkout do Owner não foi alterado.
- Entradas: `C:\TraderBinanceData\paper\{d4-2024, d4-2024-200usdt, bh-2024, bh-2024-200usdt, cash-2024}`, só leitura. SHA-256 dos 35 arquivos medidos antes e depois: **idênticos**.
- Saídas: `C:\TraderBinanceData\paper\reports-tb011e\` (fora do Git), com a saída do console de cada exportação.
- Sem rede (exceto `npm ci` do frontend), API, credenciais ou ordens.

## Resultados

Todas as contas: `status=COMPLETE`, cadeias SHA-256 verificadas, cabeças iguais às do `summary.json`, **reconciliação sem nenhum campo divergente**, kill switch desligado, zero recusas por mínimo. Os valores batem com o resultado da TB-011-D.

| Relatório | Conta | Patrimônio | Caixa | Retorno | Queda máx. | Taxas estimadas | Posições | Ordens | Alertas | Tempo / tamanho |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| d4-2024 | 10.000 | 12.509,23 | 12.509,23 | +25,09% | 16,74% | 103,74 | 0 | 46 FILLED | 2 INFO | 4,9 s / 142 KB |
| | 200 | 250,19 | 250,19 | +25,10% | 16,69% | 2,07 | 0 | 46 FILLED | 2 INFO | |
| bh-2024 | 10.000 | 12.419,57 | 7.673,40 | +24,20% | 10,57% | 7,99 | 1 | 3 FILLED | 2 INFO | 5,8 s / 128 KB |
| | 200 | 248,18 | 153,66 | +24,09% | 10,53% | 0,16 | 1 | 3 FILLED | 2 INFO | |
| cash-2024 | 10.000 | 10.000 | 10.000 | 0 | 0 | 0 | 0 | 0 | 1 INFO | 1,2 s / 48 KB |

Alertas INFO: `STRATEGY_NOT_CANDIDATE` (D4 rejeitada; BUY_HOLD_BTC só exercício) e `DECLARED_FILTERS_UNVERIFIED`.

**Testes negativos em cópias** (originais intocados):
- um dígito de `cash_after` trocado no meio do ledger → `account: null`, `CRITICAL CHAIN_NOT_VERIFIED` (o `status` continua o do `summary.json`, `COMPLETE`; o alerta crítico cobre o caso);
- `equity_marked_quote` editado no `summary.json` → `CRITICAL RECONCILIATION_MISMATCH` só nesse campo;
- arquivo `KILL_SWITCH` criado → `WARNING KILL_SWITCH_FILE_PRESENT`.

**Página:** teste temporário (removido) com os três JSON reais carregados por "Abrir relatório local": validação aceita, patrimônio de cada aba igual ao do relatório, "Confere com o ledger", nenhum alerta crítico, abas de 10.000 e 200 USDT em D4 e BUY_HOLD_BTC (cash tem uma conta só). 3/3 OK.

## Divergência encontrada e corrigida

`tests/test_paper_report.py` teve 6/7 no Windows: a conferência da fixture sintética falhou porque o checkout com `core.autocrlf=true` converte `config/binance_spot_filters_declared.json` para CRLF, e o SHA-256 dos filtros muda (`9c8457…` no Windows contra `cea297…` no CI), o que muda `run_id` e IDs de ordem. Os relatórios reais não foram afetados. Correção neste PR: `.gitattributes` fixa `eol=lf` para `config/*.json` e `frontend/src/generated/*.json`, para os hashes serem iguais em qualquer máquina.

**Consequência:** depois do próximo `git pull` no Windows, o arquivo de filtros passa a ter o hash `cea297…`. As pastas de 2024 já existentes guardam `9c8457…` no `run.json`; rodar de novo o mesmo comando nelas será recusado ("run.json differs") em vez de retomar. Elas estão completas, então nada se perde; uma nova execução usa uma pasta nova. Os relatórios dessas pastas continuam sendo gerados normalmente (o relatório não compara o hash dos filtros).

## Limites

`OFFLINE_SIMULATION_ONLY`, `FEES_ESTIMATED_NOT_OBSERVED`, `DECLARED_FILTERS_UNVERIFIED`, `EXERCISE_STRATEGIES_NOT_CANDIDATES`, `NO_TRADING_AUTHORIZATION`. 2024 é ano de alta já usado em pesquisa; os retornos não são evidência de lucro. 2025–2026 continuam selados.
