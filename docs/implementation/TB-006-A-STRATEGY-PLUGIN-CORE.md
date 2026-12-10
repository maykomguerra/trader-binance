# TB-006-A — Motor genérico de estratégias (plugins) offline

**Estado: IMPLEMENTADO + TESTADO; equivalência VALIDADA EM RUNTIME OFFLINE com o histórico real de 2024.** Sem rede, chaves, SDK, ordens, paper/demo ou capital. Não é validação de estratégia nem autorização operacional.

**Decisão de origem:** proposta TB-006 (biblioteca de estratégias), aprovada pelo Architecture Owner em 2026-12-05: catálogo P1→P4, 10 portões de avaliação fixados antes dos testes, filtro de tendência longa como hipótese nova, base BTCUSDT/ETHUSDT 1d/4h 2018–2025 com 2025 selado.

**Baseline:** `develop@8fb9fc6` (após merge dos PRs #14, #15, #17 e #18).

## Objetivo

Trocar o motor acoplado à EMA/SMA por um contrato genérico, sem alterar nenhum resultado existente, para que as famílias da literatura (TB-006-B) entrem como plugins no mesmo pipeline de replay causal, custos, holdout e walk-forward.

## O que foi reaproveitado (sem mudança)

`replay.query_historical` (TB-005-A), `offline_backtest.simulate_spot_next_open` (TB-005-B), métricas `_metrics` (TB-005-C), seleção selada (TB-005-D), walk-forward (TB-005-E) e coletor/pesquisa (TB-005-L).

## Delta

| Arquivo | Mudança |
| --- | --- |
| `strategy_plugin.py` (novo) | Contrato `StrategySpec` (family, variant_id, params, warmup_bars, base_quantity, `target_exposure(admitted, previous)`), `check_spec`, avaliador `evaluate_strategy` |
| `strategy_research.py` | `AlignmentResearchPolicy` passa a implementar `StrategySpec` (mesma regra de transição) |
| `holdout_research.py`, `walk_forward.py` | Aceitam qualquer `StrategySpec`; usam o avaliador genérico; `HoldoutPlan.warm_start` opcional (padrão `False`) |
| `indicators.py` | `highest_high`, `lowest_low`, `close_return`, `return_stdev`, `atr_wilder`, `rsi_wilder` (Decimal, mesma admissão causal) |
| `research_ledger.py` (novo) | Ledger JSONL append-only com cadeia SHA-256; `count_variants` dá o N para Deflated Sharpe/PBO |
| `strategy_library.py` (novo) | Registro de famílias; EMA/SMA registrada como `ARCHIVED` (só reprodução) |
| `docs/research/ledger/TB-RESEARCH-TRIALS.jsonl` | 3 variantes EMA/SMA de 2024 registradas como `ARCHIVED` |
| `examples/strategy_library_status.py` + CI | Imprime o registro e verifica a cadeia do ledger |

### Semântica do avaliador

- A cada fechamento de barra, a estratégia recebe **apenas** o prefixo admitido pelo replay naquele `as_of` e devolve exposição-alvo em `[0, 1]` ou `None` (mantém).
- O avaliador converte variação de alvo em intenção sintética: `quantidade = |Δalvo| × base_quantity`. O simulador TB-005-B executa na **próxima abertura** com taxa e slippage declarados.
- Candle recebido com atraso gera `NOT_ADMITTED` e zera o estado anterior, como na TB-005-C.
- `context_slots` permite ler candles anteriores à janela como aquecimento (sem operar e sem PnL). Isso resolve o "teste a frio" que impedia médias e canais longos.
- Benchmarks na mesma janela, com o mesmo caixa e os mesmos custos: caixa, buy-and-hold da mesma quantidade (continuidade) e **buy-and-hold 100% investido** (maior quantidade múltipla de `0.00001` paga pelo caixa na primeira abertura, incluindo taxa e slippage). O dimensionamento do benchmark usa o preço dessa abertura. É uma referência passiva, nunca uma decisão.

## Critério de aceite e evidência

| Critério | Evidência |
| --- | --- |
| EMA/SMA via plugin = motor TB-005-C, bit a bit | `test_plugin_reproduces_tb005c_engine_on_many_paths`: 12 caminhos × 4 políticas, com atrasos de recebimento. Intenções, fills e métricas são idênticos |
| Walk-forward inalterado | Os 255 testes anteriores passam. As saídas de `offline_sealed_holdout`, `offline_walk_forward`, `offline_multi_archive_demo` e `offline_external_research_demo` são **byte a byte iguais** antes e depois |
| Sem look-ahead | `test_strategy_never_sees_future_or_its_own_fill_bar` |
| Aquecimento causal | `test_context_lets_long_warmup_trade_inside_short_window`, `test_context_gap_blocks` |
| Ledger detecta adulteração | `test_tampering_or_truncation_is_detected` |

**Testes:** 278/278 locais (+23).

**Validação em runtime offline (Windows do Owner, 2026-12-05):** `examples/research_collected_spot_history.py` no commit `98b8336`, sobre o bundle BTCUSDT 1h 2024 já coletado (CSV SHA-256 `f370f870…5a703`), reproduziu **365 folds e −171,738309369245 USDT**. O relatório JSON ficou idêntico, campo a campo, ao gerado pelo motor antigo (PR 15). Evidência relatada pela sessão que conduziu a execução no computador do Owner; o JSON local não é versionado.

## Limites

- Dimensionamento só em **unidades fixas** (`base_quantity`). Fração do patrimônio e volatilidade-alvo ficam para a TB-006-B. Nada aqui implica alocação real.
- Spot só comprado/caixa. Exposição fora de `[0, 1]` é recusada.
- Folds continuam reiniciando caixa; PnL de folds é soma não composta.
- O ledger detecta edição e truncamento, mas não impede reescrever o arquivo inteiro. O histórico do Git é a segunda linha de custódia.

## Próximo passo único

TB-006-B: plugins P1 (TSMOM, Donchian, filtro de tendência longa, volatilidade-alvo), dimensionamento por fração do patrimônio e métricas anti-overfitting (Deflated Sharpe, PBO/CSCV), tudo com testes sintéticos e sem dados reais novos.
