# TB-009-A — Meta e stop do dia no motor de risco + diário de dias sem operação

**Estado: IMPLEMENTADO + TESTADO só com dados sintéticos.** Não é autorização operacional, não conecta à Binance e não envia ordens. Não toca a P4 (`xs_momentum.py`) nem regras pré-registradas.

**Origem:** [TB-ARCH-002](../architecture/TB-ARCH-002-CONFLUENCE-DECISION-FUNNEL.md), seção 7 e roadmap (D-021). Primeira fatia do funil, autorizada em paralelo à P4 (Q6).

## Objetivo

1. Dar ao motor de risco as duas entradas do Owner: **stop do dia (y%)** e **meta do dia (x%)**, mais um limite opcional de entradas por dia.
2. Registrar **cada dia**, inclusive os dias sem operação, com o motivo, numa trilha encadeada por SHA-256.

## Regras

| Limite | Comportamento | Campo |
| --- | --- | --- |
| Stop do dia | Perda marcada desde o início do dia UTC + risco aberto até o stop + risco da nova entrada ≤ `y%` do patrimônio do início do dia. Atingido: bloqueia **novas entradas** até o dia seguinte (`DAILY_LOSS_LIMIT_REACHED`). Perto do limite, reduz o tamanho (`DAILY_BUDGET_CAP`). Mesma mecânica da trava mensal | `DailyLimits.loss_limit_fraction` |
| Meta do dia | Lucro **realizado** no dia ≥ `x%` do patrimônio do início do dia: **pausa novas entradas** (`DAILY_TARGET_PAUSE`). Nunca aumenta tamanho, nunca força operação; posições abertas seguem com seus stops | `DailyLimits.target_pause_fraction` |
| Entradas por dia | Máximo de entradas aprovadas por dia UTC (`DAILY_ENTRY_CAP`) | `DailyLimits.max_entries` |
| Coerência | `risco por operação ≤ stop do dia ≤ trava mensal`; fora disso a política é **recusada** com erro explícito, nunca ajustada | `RiskPolicy.__post_init__` |
| Estado ausente | Política com limites diários e conta sem `day_start_equity_quote`: recusa (`DAILY_STATE_MISSING`) | — |
| Saídas | Nunca bloqueadas por nenhum limite diário | — |

**Valores:** nenhum valor padrão. `daily=None` (padrão) desliga tudo, e o comportamento e o `policy_sha256` do TB-007-A ficam **idênticos** (teste compara com o hash do `develop` anterior). Os valores de x% e y% são do Owner; o risco por operação continua no padrão provisório da D-018.

**Dia:** 00:00 UTC, pelo horário de **abertura** da barra (mesma fronteira da trava mensal). Lucro realizado = caixa após zerar a posição − caixa antes da entrada (inclui custos), atribuído ao dia em que a saída é executada. Entradas contam no dia da decisão.

## Delta

| Arquivo | Mudança |
| --- | --- |
| `src/trader_binance/risk_engine.py` | `DailyLimits`; `RiskPolicy.daily` (opcional, entra no hash só quando definido); `AccountSnapshot` com `day_start_equity_quote`, `day_realized_pnl_quote`, `day_entries` (opcionais); 5 novos `RiskReason`; checagem diária logo após a trava mensal |
| `src/trader_binance/strategy_plugin.py` | `evaluate_strategy` mantém o estado do dia **só quando** `risk.policy.daily` existe; sem isso, nada muda |
| `src/trader_binance/daily_journal.py` (novo) | `build_daily_journal` → um `DailyRecord` por dia UTC: `TRADED`/`NO_TRADE`, entradas, saídas, decisões e motivos (`WARMUP`, `NOT_ADMITTED`, `NO_NEW_ENTRY_INTENT`, `STOP_EXIT`, `RISK_<motivo>`); `write_journal`/`verify_journal` com cadeia SHA-256 |
| `tests/test_daily_limits.py` (novo) | 14 testes: validação e hierarquia, hash inalterado, estado ausente, trava, redução, pausa pela meta sem aumentar tamanho, limite de entradas, integração no avaliador (nenhuma entrada depois da trava no mesmo dia, saídas sempre aprovadas), diário com dias sem operação sempre com motivo, detecção de adulteração |

## Verificação

```bash
PYTHONPATH=src python -m unittest discover -s tests -p "test_*.py"   # 352 OK
ruff check src tests examples                                        # OK
```

## Limites

- Só dados sintéticos. Nenhum estudo real usou limites diários ainda.
- O avaliador de carteira da P4 (`xs_momentum.py`) **não** recebeu os limites diários, de propósito (regras pré-registradas).
- Stop checado no fechamento e executado na abertura seguinte (como TB-007-A): um gap pode fazer a perda do dia passar de y%.
- A meta usa lucro realizado; lucro aberto não pausa entradas.
- Não há ainda as camadas de regime, setups, confluência ou notícias; o diário registra os motivos que existem hoje (aquecimento, dados, ausência de intenção de compra, recusas do risco).
