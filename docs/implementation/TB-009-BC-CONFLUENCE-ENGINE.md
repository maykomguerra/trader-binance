# TB-009-B/C — Motor de decisão por confluência (código e testes sintéticos)

**Estado: IMPLEMENTADO + TESTADO só com dados sintéticos.** Não prova vantagem de nenhum componente. Não conecta à Binance, não usa credenciais e não envia ordens. Nenhum dado real foi lido; 2025 continua selado.

**Origem:** [TB-ARCH-002](../architecture/TB-ARCH-002-CONFLUENCE-DECISION-FUNNEL.md) (D-021), fatias TB-009-B (features estruturais) e TB-009-C (regime), mais o funil C1–C4 que liga essas peças ao motor de risco TB-007-A/TB-009-A já existente. Pedido do Owner em 2026-12-06 ("sim" para começar o motor, só offline/simulação).

**Base:** `develop` @ `90ae5a5`.

## O que foi reaproveitado

| Peça existente | Uso |
| --- | --- |
| `indicators._admit`, `atr_wilder`, `sma_close` | admissão causal (fechado, contíguo, sem futuro) e indicadores |
| `StrategySpec` + `evaluate_strategy` (TB-006-A) | o funil é um plugin; o avaliador, o simulador TB-005-B e o motor de risco continuam os mesmos |
| `RiskEngine` com `DailyLimits` (TB-007-A + TB-009-A) | camada C5, sem mudança de regra |
| `variant_study`, `overfitting` (DSR, PBO), `research_ledger` | estudo da confluência na TB-009-F, sem avaliador novo |
| Padrão de cadeia SHA-256 do `daily_journal` | `DecisionRecord` |

## Delta

| Arquivo | Conteúdo |
| --- | --- |
| `src/trader_binance/market_structure.py` (novo) | pivôs confirmados (topo/fundo só existe no fechamento da barra `i + k`), estrutura de Dow, rompimento do último fundo, perna de alta, retrações e extensões de Fibonacci, toque com rejeição |
| `src/trader_binance/regime.py` (novo) | séries incrementais de ATR e DMI/ADX de Wilder; regime Tharp G1 (direção por variação de 13 semanas, volatilidade por ATR%) + DMI G3 (sem tendência); `calibrate_tharp_thresholds` pela mediana e **recusa qualquer barra após 2024-12-31**; `RegimeSeries` com `available_at` para consulta ponto-no-tempo |
| `src/trader_binance/confluence.py` (novo) | componentes de voto (Dow, SMA, Impulse de Elder, DMI), setups (pullback de Fibonacci, rompimento de topo, placebo 0,45/0,55), calendário de eventos (veto/redução só depois de publicado), `ConfluenceFunnel` (C1→C4, NO_TRADE com motivo), `DecisionRecord` encadeado e verificável, variantes de ablação |
| `src/trader_binance/event_study.py` (novo) | estudo de evento de um setup contra entradas aleatórias com a mesma forma de stop/alvo (nulo por permutação, semente fixa) |
| `src/trader_binance/strategy_plugin.py` | correção: depois de um stop do motor de risco, a estratégia passa a ver posição zerada (antes, uma regra "manter" recomprava na barra seguinte). Nenhum estudo arquivado usou o avaliador com risco, então nenhum resultado publicado muda |
| `tests/test_confluence_funnel.py` (novo) | 19 testes |
| `examples/offline_confluence_funnel_demo.py` (novo, no CI) | funil + risco com stop diário em dados sintéticos; contagem por camada e motivo |

## Regras implementadas

- **Camadas só restringem.** Regime (C1) → setup (C2) → votos e R:R (C3) → contexto (C4). A primeira camada que recusa encerra a decisão com o motivo (`REGIME_DOWN`, `NO_SETUP`, `SCORE_1_BELOW_2`, `REWARD_RISK_BELOW_MINIMUM`, `CONTEXT_VETO_FOMC`…). Um candidato ainda passa pelo motor de risco; se ele recusa, o registro fica em `C5_RISK` com o motivo `RISK_*`.
- **Votos iguais, sem pesos:** cada componente dá +1, 0 ou −1; entra se a soma ≥ `k`. No máximo 5 componentes; `k` não pode passar do número de componentes.
- **R:R esperado depois dos custos:** `(alvo×(1−c) − entrada×(1+c)) / (entrada×(1+c) − invalidação×(1−c))`. Invalidação acima da entrada é recusada.
- **Só compra (D-001):** a configuração recusa permitir regime `DOWN`.
- **Saída estrutural:** com posição, sai no fechamento abaixo do último fundo confirmado; o stop por ATR continua sendo do motor de risco.
- **Custo limitado e independente da âncora:** cada decisão lê só as últimas `lookback_bars` barras (teste: mesma decisão com histórico longo ou curto).
- **Regime de outro tempo gráfico** entra como série pronta com `available_at`; nunca é recalculado com barras futuras.
- **Correção em relação ao texto da TB-ARCH-002 (seção 6):** a extensão de Fibonacci usada é a convencional, `L + e × (H − L)` (1,272 fica 27,2% da perna acima do topo). O texto dizia `H + e × (H − L)`, o que poria o alvo 127% acima do topo.

## Testes (o que provam)

| Teste | Prova |
| --- | --- |
| truncamento e não repintura | em 6 caminhos aleatórios, os pivôs calculados até `t` são exatamente os pivôs do histórico completo com `confirmed_at ≤ t` |
| confirmação em `i + k` | um topo não existe antes do fechamento da barra `i + k` |
| séries de Wilder | ATR incremental = `atr_wilder` no mesmo prefixo; DMI em [0, 100] e igual no prefixo |
| selo de 2025 | calibração com barra de 2025 é recusada; limiar com data de 2025 é recusado |
| regime ponto-no-tempo | com latência, o rótulo não existe antes de `available_at` |
| cada camada veta com motivo | 12 casos, um por motivo |
| invariante | em 4 caminhos × 180 barras, toda entrada tem setup, escore ≥ k, R:R ≥ mínimo e invalidação abaixo da entrada; todo NO_TRADE tem motivo e exposição 0 |
| avaliação com risco | funil + motor de risco com stop diário: uma decisão registrada por barra, cadeia SHA-256 verificada, adulteração detectada |
| stop do risco | depois de `RISK_STOP` a estratégia não recompra sem novo sinal |
| estudo de evento | determinístico pela semente, eventos sem sobreposição, stop antes do alvo quando a barra toca os dois, INCONCLUSIVE abaixo do mínimo de eventos |

## Verificação

```bash
PYTHONPATH=src python -m unittest discover -s tests -p "test_*.py"   # 374 OK
ruff check src tests examples                                        # OK
PYTHONPATH=src python examples/offline_confluence_funnel_demo.py
```

## Limites

- Nada aqui mostra que algum componente funciona. O demo usa preços inventados.
- O R:R mínimo interage com os setups: com alvo na extensão 1,272, só toques em 0,618 passam R:R ≥ 2, e o rompimento com alvo de "movimento medido" fica perto de 1. Por isso o pré-registro fixa R:R ≥ 1 (ver TB-009-D).
- O avaliador limita 512 barras por segmento e o estudo 10.000 barras no total. Isso cabe em 1d (2018–2024), mas não em 4h, 1h ou 15m; ampliar esse limite é a primeira tarefa de engenharia da TB-009-E.
- Notícias: só o contrato (`EventCalendar`); nenhuma fonte foi coletada (Q5 continua pendente).

## Próximo passo único

[Pré-registro P5 (TB-009-D)](../research/TB-009-D-P5-CONFLUENCE-PREREGISTRATION.md) aprovado pelo Owner antes de qualquer dado; segue TB-009-E (coleta 15m/1h/4h, calibração do regime e estudos de evento).
