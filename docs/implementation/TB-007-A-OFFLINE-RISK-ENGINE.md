# TB-007-A — Motor de risco independente (offline)

**Estado: IMPLEMENTADO + TESTADO com dados sintéticos.** Não é autorização operacional, não conecta à Binance e não envia ordens.

**Decisão:** D-018 (2% por operação decidido pelo Owner em 2026-12-05; demais parâmetros como abaixo).

## Objetivo

Separar "o que a estratégia quer" de "quanto pode ser arriscado". A estratégia só devolve uma exposição-alvo; o avaliador pergunta ao motor de risco, que só pode **reduzir ou recusar** uma compra, nunca aumentar. A estratégia não recebe referência ao motor e a política é imutável (`frozen`).

## Regras (conceitos dos livros do Owner)

| Regra | Origem | Parâmetro (padrão) |
| --- | --- | --- |
| Risco por operação: perda até o stop inicial ≤ fração do patrimônio marcado | Elder, regra dos 2% | `risk_per_trade_fraction = 0.02` (**Owner**) |
| Stop por volatilidade: `stop = fechamento − k × ATR(Wilder)`; tamanho = orçamento ÷ (k × ATR) | Tartarugas (N) | `atr_period = 20`, `stop_atr_multiple = 2` |
| Trava mensal: perda do mês (patrimônio marcado desde o início do mês UTC) + risco entrada→stop das posições abertas + risco da nova entrada ≤ limite. Atingido, bloqueia entradas até o mês seguinte; saídas nunca são bloqueadas | Elder, regra dos 6% | `monthly_loss_limit_fraction = 0.06` (padrão do Elder até o Owner mudar) |
| Redução por drawdown: −20% do tamanho a cada −10% abaixo do pico; corte de 100% suspende entradas | Tartarugas / Faith | `drawdown_step_fraction = 0.10`, `drawdown_size_cut_fraction = 0.20` |
| Exposição somada BTC+ETH ≤ fração do patrimônio | Tartarugas (mercados correlacionados) | grupo `BTC_ETH` = **0.50 (proposta, aguarda Owner)** |
| Mínimos da corretora: quantidade arredondada **para baixo** ao lote; abaixo do mínimo de quantidade/notional → **recusa** (nunca arredonda para cima) | Filtros `LOT_SIZE`/`NOTIONAL` da Binance | `SymbolRules` declaradas, **não lidas da Binance** |
| Sem piramidação nesta fatia: segunda entrada com posição aberta é recusada | — | — |

Com 2% e stop de 2N, a unidade equivale à "unidade" das Tartarugas (1% do patrimônio por N).

## Delta

| Arquivo | Mudança |
| --- | --- |
| `src/trader_binance/risk_engine.py` (novo) | `RiskPolicy`, `SymbolRules`, `CorrelationGroup`, `RiskEngine.evaluate_entry/record_exit`, `RiskDecision` com motivo, stop, risco inicial (R) e multiplicador; trilha de auditoria JSON Lines com cadeia SHA-256 e `policy_sha256` em cada linha (`write_audit`, `verify_audit`) |
| `src/trader_binance/strategy_plugin.py` | `evaluate_strategy(..., risk=RiskEngine)`: toda compra passa pelo motor; posição aberta recebe stop verificado em cada fechamento (`DecisionState.RISK_STOP`, saída na próxima abertura); `StrategyComparison.risk_decisions`. Sem `risk`, comportamento idêntico ao anterior |
| `tests/test_risk_engine.py` (novo) | 18 testes: cada regra, recusa abaixo do mínimo, imutabilidade, adulteração da auditoria, integração (stop, trava mensal, estratégia sem desvio do motor) |

## Reuso

- **Interno:** padrão de cadeia SHA-256 de `research_ledger.py` (TB-006-A); aritmética e regras de fill do simulador TB-005-B, inalteradas; `atr_wilder` de `indicators.py`.
- **Referência externa (sem cópia de código):** `0Smallcat0/crypto-quant-signal@c44a575` `src/risk/gate.py` (MIT), consultado para o desenho de veredito + motivo e para a regra "saída que reduz risco é sempre permitida".

## Limites declarados

- Stop verificado no **fechamento** e executado na **próxima abertura**: um gap pode perder mais que 2%. Stop fixo (sem trailing); saída com lucro é papel da estratégia.
- A trava mensal usa patrimônio **marcado** (devolver lucro aberto também conta). Conservador por desenho.
- O avaliador é de um par por vez: o limite BTC+ETH é aplicado e testado no motor com posições informadas, mas ainda não há simulação de carteira multi-par.
- `SymbolRules` são declaradas. Antes de qualquer uso conectado, conferir com `exchangeInfo` oficial.
- Não há ledger financeiro persistente nem reinício/idempotência; isso fica para a próxima fatia.

## Como usar

```python
from decimal import Decimal as D
from trader_binance.risk_engine import RiskEngine, RiskPolicy, SymbolRules, write_audit
from trader_binance.strategy_plugin import evaluate_strategy

rules = SymbolRules("BTCUSDT", D("0.00001"), D("0.00001"), D("5"))  # declarado, conferir na Binance
result = evaluate_strategy(evidence, window, spec, initial_quote_cash=D("200"),
                           costs=costs, risk=RiskEngine(RiskPolicy(), rules))
write_audit(Path("risk-audit.jsonl"), result.risk_decisions)
```
