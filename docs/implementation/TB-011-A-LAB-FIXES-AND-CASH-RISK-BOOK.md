# TB-011-A — Correções do laboratório (D-035) e carteira com caixa e motor de risco

**Estado: IMPLEMENTED (dados sintéticos).** Pedido do Owner em 2026-12-06: uma entrega incremental que corrige os quatro primeiros defeitos da [auditoria](../validation/TB-010-F-AUDIT-METHODOLOGY-RESULT.md), cria testes de regressão e prepara a avaliação de carteira com caixa e RiskEngine. A entrega **não** liga nenhuma estratégia e **não** muda parâmetro de família arquivada. **Corrigir o laboratório não aprova estratégia.**

Fatia TB-011-A do [plano TB-011](../architecture/TB-011-PLATFORM-BUILD-PLAN.md).

## O que mudou

| Defeito (D-035) | Correção | Arquivo | Teste de regressão |
| --- | --- | --- | --- |
| C1: buraco de velas virava retornos zero mais um salto contado como 1 h | Agora o retorno de 1 h só existe entre dois fechamentos observados seguidos (`hourly_log_returns`). `ret_k` exige um fechamento observado em t−k. A volatilidade conta apenas retornos reais. | `research/tb010/features.py` | `test_return_after_hole_is_not_counted_as_one_hour`, `test_hole_does_not_create_zero_returns_in_volatility`, `test_multi_hour_return_needs_an_observed_start` |
| C2: elegibilidade dependia de existir a vela t+1 | O conjunto de decisão (`eligible`) usa só o que se sabe em t. `Dataset.executable` registra se existe preço em t+1. Uma escolha que não pode ser executada fica em caixa, sem custo, e não entra no alvo de treino. Os benchmarks usam só o que é executável. | `features.py`, `research/tb010/evaluate.py` | `test_decision_set_ignores_whether_hour_t_plus_1_exists`, `test_features_at_t_ignore_a_missing_candle_at_t_plus_1`, `test_unfilled_pick_*` |
| C3: o DSR misturava Sharpes por período de 4 h, 24 h e 168 h | `trial_sharpes_by_horizon`: o SR0 de cada variante usa só as tentativas do mesmo horizonte. O N total continua o do ledger. | `research/run_tb010_d1.py` | `test_dsr_trials_are_grouped_by_horizon` |
| C4: o portão 7 removia a moeda errada | `top_contributor` usa os pesos realmente mantidos (faixa, filtro, meta de volatilidade), expostos em `Result.extra["weights"]`. | `run_tb010_d1.py`, `evaluate.py` | `test_gate7_uses_weights_actually_held` |
| P2: `available_ms` não chegava ao painel | Uma vela com fechamento depois da hora (até 5 s, aceita pelo leitor) passa a ter `available_ms` = fechamento + 1 ms, como diz o próprio contrato do leitor. O painel guarda `late` (T × S), e a decisão no fim daquela hora não usa essa moeda. O cache passa a se chamar `.tb011a-*.npz`, e a primeira rodada relê os ZIPs. | `src/trader_binance/tb010_public_data.py`, `research/tb010/panel.py`, `features.py` | `test_candle_closed_after_the_hour_is_not_used_at_that_decision`, `test_loader_flags_close_stamp_after_the_hour`; testes do leitor ajustados |

**Efeito esperado nos números arquivados:** a auditoria mediu C1 e C2 juntos nos dados reais. O Sharpe líquido do D1b muda de −0,05 a 0,00, sem mudar nenhum veredito. Os resultados publicados de D1, D1b e D2 continuam valendo como registrados nos commits citados em cada relatório (`de0cde6`, `569f1f0`, D2). Rodar esses estudos de novo sobre o código corrigido seria uma nova tentativa e contaria no N, e não foi feito. O D2 (`gp.py`) usa o mesmo `build_dataset`, mas sua carteira continua sem a máscara de execução. Fica registrado como limite: o TB-010 está encerrado (D-036).

## Carteira com caixa e motor de risco (`research/tb010/book.py`)

Arquitetura pronta, **sem estratégia ligada**. Três camadas separadas, nesta ordem:

1. **Se e quanto:** quem chama passa pesos-alvo por decisão (`targets[d, s] ≥ 0`, soma ≤ 1). O que sobra é **caixa explícito**, e uma linha de zeros quer dizer "não operar". A estratégia nunca vê o motor de risco.
2. **O que o risco admite:** toda entrada passa pelo `RiskEngine` do TB-007-A, sem mudança de regra. Ele aplica 2% por operação com stop de 2×ATR, trava mensal de 6%, corte por drawdown, grupo BTC+ETH ≤ 50%, lote arredondado para baixo e recusa abaixo do mínimo de ordem. O motor só reduz ou recusa. O stop é checado em cada fechamento horário e executado na abertura seguinte. Toda decisão entra numa cadeia SHA-256.
3. **O que é executável:** fill só na próxima abertura que existir, com taxa e slippage por lado. Sem preço, não há fill, e o valor fica em caixa.

Simplificações declaradas: sem pirâmide e sem redimensionar uma posição mantida; ATR como média simples do range verdadeiro (não Wilder) em barras de 24 h; filtros de símbolo **declarados**, não lidos da Binance (`min_notional` padrão de 5 USDT, passo 0,00001).

Testes (`research/tests/test_tb010_book.py`): alvo zero significa caixa e nenhuma decisão de risco; alvos acima de 100% ou vendidos são recusados; o motor só reduz e limita o risco a 2%; o stop sai na abertura seguinte; a trava mensal bloqueia novas entradas; com 200 USDT, uma ordem abaixo do mínimo é recusada e nunca arredondada para cima; sem a abertura seguinte o valor fica em caixa; mudar o futuro não muda as decisões até t; o ATR usa só linhas já fechadas.

**Relação com o TB-011-B/C:** este módulo é o avaliador de **pesquisa** (numpy, `research/`). O ledger contábil e a corretora simulada da plataforma (`src/`, só stdlib) continuam sendo as fatias B e C. Quando existirem, este avaliador deve passar a usá-los como fonte de verdade.

## Verificação

- Núcleo: 398 testes OK. Pesquisa: 44 testes OK (eram 28, com 4 `expectedFailure`; agora nenhum). `ruff check src tests examples research`: OK.
- Nenhuma rodada nos dados reais nesta entrega: a medição de impacto já está na auditoria, e uma nova rodada de família contaria no N.

## Limites

`NO_STRATEGY_WIRED`, `ARCHIVED_RESULTS_NOT_RERUN`, `DECLARED_SYMBOL_RULES_NOT_EXCHANGEINFO`, `SIMPLE_MEAN_ATR`, `NO_PARTIAL_RESIZE`, `D2_PORTFOLIO_WITHOUT_EXECUTION_MASK`, `ASSUMED_AT_TIMESTAMP_NOT_OBSERVED` (exceto as velas com fechamento atrasado, agora marcadas), `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`. Sem SDK, credenciais, rede, ordens ou dados de 2025–2026.
