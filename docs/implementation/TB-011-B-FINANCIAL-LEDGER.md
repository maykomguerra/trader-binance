# TB-011-B — Ledger financeiro único

**Estado: IMPLEMENTED; P4 reproduzido exatamente em dados sintéticos (CI) e nos dados reais (máquina do Owner, 2026-12-06).** Fatia TB-011-B do [plano TB-011](../architecture/TB-011-PLATFORM-BUILD-PLAN.md). Não liga estratégia, não muda parâmetro de estratégia arquivada nem limite da D-018. Sem Binance, credenciais, rede, ordens ou dados de 2025–2026.

## O que é

`src/trader_binance/ledger.py` (`FinancialLedger`, só stdlib) é a fonte única de caixa, posições e resultado de uma conta simulada, em `Decimal` (contexto local de 34 dígitos). Cada mudança é um evento append-only numa cadeia SHA-256 (JSON canônico, `prev_sha256`, escrita com `fsync` quando há arquivo):

| Evento | Efeito |
| --- | --- |
| `VIRTUAL_DEPOSIT` | Capital virtual inicial (D-037: 10.000 USDT no paper trading). Só como primeiro evento; não existe evento de saque nem de novo depósito. |
| `FILL` | Compra ou venda executada, com a taxa no mesmo evento (o caixa muda num passo só). Preço médio, PnL realizado, stop de proteção anexado à entrada. |
| `FEE` | Cobrança em USDT fora de um fill. |
| `MARK` | Preço de fechamento de **todas** as posições abertas: patrimônio marcado, pico, patrimônio no início do dia e do mês. |

`to_account_snapshot(exclude=, extra=, daily=)` gera o `AccountSnapshot` que o motor de risco TB-007-A já usa, sem mudança de regra. `FinancialLedger.open(path)` reconstrói o estado **só** relendo o arquivo e recusa linha editada, apagada, fora de ordem, não canônica ou com saldo recalculado.

**Convenções:** um `MARK` no instante `t` fecha o período que termina em `t` (a vela diária do dia D é marcada em D+1 00:00 UTC); o patrimônio de início do dia/mês é o último marcado até o primeiro instante do período. O patrimônio marcado só muda no `MARK`. O ledger nunca arredonda nem corta quantidade: um evento que deixaria caixa ou posição negativos é recusado e o estado não muda. O ledger registra; quem decide é a estratégia, o motor de risco e a corretora (simulada, fatia C).

## P4 sobre o ledger

A carteira privada do P4 (`_Portfolio` em `xs_momentum.py`) deixou de guardar caixa, posições, marcação, pico e início do mês: tudo isso agora vive no `FinancialLedger`. O que sobrou nela são as regras de execução pré-registradas do P4 (próxima abertura, slippage, taxa, penalidade de deslistagem, corte pelo caixa), que viram a corretora simulada na fatia C.

**Reprodução exata (sintético, no CI):** antes de mexer no código, `tests/test_tb011b_p4_reproduction.py` gravou cinco impressões digitais SHA-256 com a carteira antiga (`develop@845ca9d`, commit `cd8523b` deste PR): o relatório completo do estudo (somas, estresses, Sharpe, DSR, PBO, portões) e, segmento a segmento, cada marcação, fill, recusa e a trilha do motor de risco, em quatro custos, nos benchmarks e nas 6 variantes, inclusive num painel volátil onde o risco reduz e recusa a maioria das entradas (mínimo de ordem, trava mensal) e num caso de saída forçada por deslistagem. Depois da troca, as cinco são **idênticas**.

**Reprodução nos dados reais:** `examples/reproduce_xs_momentum_with_ledger.py` roda o mesmo estudo (mesmos dados, regras e N = 28) e compara campo a campo com o [relatório arquivado](../validation/data/TB-006-F-report.json), inclusive o SHA-256 do conjunto de dados e da cabeça de cada trilha de risco. Não grava no ledger de pesquisa: é reprodução, não nova tentativa.

**Resultado (2026-12-06, máquina do Owner, commit `f43eb8c`):** `IDENTICAL`, código de saída 0, cerca de 94 s; 470 símbolos de `C:\TraderBinanceData\xs_universe_1d`, conjunto de dados `eb804687…78c34` (o mesmo do relatório arquivado). Saída em `C:\TraderBinanceData\reports\TB-011-B-reproduction.json` (fora do Git). Reproduzir não é validação de estratégia nem autorização.

## Testes

- `tests/test_ledger.py` (7): depósito só no início e sem saque; caixa, preço médio e PnL; nenhum saldo negativo e estado intacto após recusa; conservação (caixa + posições + taxas = depósito + PnL realizado + não realizado) num livro aleatório de 120 dias; reabrir reconstrói estado idêntico e continua a cadeia; adulterações recusadas; início do mês/dia na marcação da fronteira; snapshot alimenta o `RiskEngine` e recusa posição sem marcação.
- `tests/test_tb011b_p4_reproduction.py` (4): as impressões digitais do P4.
- Núcleo: 409 testes OK; `ruff check src tests examples research` OK.

## Reuso

Padrão de cadeia SHA-256 de `research_ledger.py` e `risk_engine.py` (deste repositório); lógica contábil extraída de `xs_momentum.py` (TB-006-F). Externos do TB-REUSE-001 (0Smallcat `ledger.py`, MIT) só como referência de cenários; nenhum código copiado.

## Limites

`QUOTE_ASSET_FEES_ONLY` (taxa em BNB não modelada), `LONG_ONLY_SPOT`, `NO_BROKER_YET` (regras de execução do P4 ainda dentro do estudo, fatia C), `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
