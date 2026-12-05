# TB-005-L — Pesquisa EMA/SMA em 2024 inteiro (dados públicos coletados) e arquivamento da família

**Estado: EXECUTADA EM RUNTIME OFFLINE NA MÁQUINA DO USUÁRIO. Resultado claramente NEGATIVO. Família EMA/SMA de cruzamento ARQUIVADA por decisão do Architecture Owner (2026-12-05).** Isto não é validação de estratégia nem autorização operacional.

**Data da execução:** 2026-12-05.
**Código usado:** branch `claude/project-thread-inkvhw@9572f20` (PR 17, coletor TB-005-L), CLIs `examples/collect_binance_spot_history.py` e `examples/research_collected_spot_history.py`, sem alteração de código. Esta evidência depende do merge do PR 17 para ser reproduzível a partir de `develop`.

## Coleta real (primeira execução do download público)

Comando: `--allow-public-download --symbol BTCUSDT --base BTC --quote USDT --interval 1h --from 2024-01 --to 2024-12` (granularidade mensal). Foi feito HTTPS anônimo só para `data.binance.vision`, sem chave, conta ou API autenticada.

| Mês | Candles | SHA-256 do ZIP |
|---|---:|---|
| 2024-01 | 744 | `cf873a185bd5b24b8e00034e49583fcb49928e0c3a45c6fc27a632a683655417` |
| 2024-02 | 696 | `b83aa7319ef1d4baa7b923c0fe802b88dfaf241c7456af295f1f656a24379b33` |
| 2024-03 | 744 | `b0851daf609d6ab82fdf8f1d1c4fbd974bc1b4e6530a832067516ac1c2be63a6` |
| 2024-04 | 720 | `e266707ad2ea3cd4680bf1ac5025f0c1bfeb38e703374a91f8dc193d1ec8d48f` |
| 2024-05 | 744 | `077c71eec71a8ecf2edb6e3a3927b600b8f358fd37066ce120c19fb5302a9ab8` |
| 2024-06 | 720 | `2e1f968fa34b9feabfb19cc6eec47a146e20d64a706f4b17d0babf4d2f475c39` |
| 2024-07 | 744 | `41fd58a70ae40bebb74682555cc5054709f8dde0f5c8193ae2103dac95274e5f` |
| 2024-08 | 744 | `88521a975ee7bfdd21f891d81f4243a01b90b977cf525d11747e27c66e3bad60` |
| 2024-09 | 720 | `123f402c6dbf19b9b72b4af7ad4d5325c73ba4833148cc398b803d7a34ac5c5f` |
| 2024-10 | 744 | `393b18ad2634f0cd3b2fd54321c8286ea143419cf3129b4cc44e089681912b03` |
| 2024-11 | 720 | `7a51fe8811c754ff43a2be0ba10e53a6d4218521e27ac765fbc9a1ca0fc15bac` |
| 2024-12 | 744 | `dfec812f73a84257b195cbdaed34d020fa77e845625c061c13bd6a60e7ef9372` |

Todos os 12 arquivos saíram como `DOWNLOADED_VERIFIED`, ou seja, o ZIP confere com o `.CHECKSUM` do mesmo host. O consolidado tem **8.784 candles** contíguos de `2024-01-01T00:00Z` a `2025-01-01T00:00Z` (exclusivo). O CSV tem SHA-256 `f370f870b0bc9fcedfc7ba7a3f0c9558fba6b630ba71c77584b705656be5a703` e o manifesto `0df1966e4c76cd10b6ecb2203ed931dfc93e127718b3029c726d48ba37d03b83`. Os dados ficam fora do repositório (`C:\TraderBinanceData\`).

Limites: o sidecar vem do mesmo host e detecta corrupção, mas não é assinatura (`SIDECAR_FROM_SAME_HOST_NOT_INDEPENDENT_SIGNATURE`). Continua valendo `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`.

## Pesquisa (plano fixo reaproveitado da TB-005-K)

Os candidatos foram EMA3/SMA4, EMA2/SMA5 e EMA3/SMA6. Cada fold teve 24h de treino e 24h de OOS, 200 USDT **fictícios** e 0,001 BTC. Os custos base foram taxa de 10 bps e slippage de 5 bps. Os estresses foram 20/15 e 40/35. O benchmark foi comprar-e-manter a mesma quantidade. Foram **365 folds**.

```text
TB-005-L: COMPLETE RETROSPECTIVE EXPLORATORY OFFLINE RESEARCH
BTCUSDT 2024-01-01T00:00:00Z..2025-01-01T00:00:00Z candles=8784 archives=12 folds=365
Folds + / - / 0: 94 271 0
Strategy SUM (not compounded): -171.738309369245000 USDT
Buy-hold SUM (same 0.001 BTC): 11.934675323520000 USDT
Strategy beats buy-hold in 107 folds
Stress adverse: sum=-412.636140310470000 negative_folds=306
Stress severe: sum=-894.506349843860000 negative_folds=332
NOT A PROFITABILITY CLAIM; NO TRADING AUTHORIZATION
```

Relatório JSON local `BTCUSDT-1h-2024-report.json`, com SHA-256 `8f0aa4bd00d6bdaf84b9189b6b21e6fb3eaa897b632fb041a17dcc10c1d9c7f3`, não versionado.

| Métrica | Valor |
|---|---|
| Folds positivos / negativos | 94 / 271 (26% positivos) |
| Soma não composta: estratégia / comprar-e-manter | **−171,74** / +11,93 USDT |
| Média por fold / pior fold | −0,47 / −4,60 USDT |
| Folds em que a estratégia superou comprar-e-manter | 107 de 365 |
| Preenchimentos hipotéticos / taxas+slippage totais | 1.823 / 120,44 USDT |
| Resultado aproximado antes de custos | cerca de −51 USDT |
| Seleção por fold (EMA3/SMA6, EMA3/SMA4, EMA2/SMA5) | 155 / 112 / 98 |
| Trocas de política entre folds | 233 |
| Estresse adverso / severo | −412,64 (306 negativos) / −894,51 (332 negativos) |

## Leitura

- A perda aparece **antes** dos custos (cerca de −51 USDT). Os custos de giro (cerca de 120 USDT) a ampliam. Não há borda bruta a preservar.
- A seleção no treino de 24h não se sustenta: houve 233 trocas em 365 folds e nenhum candidato dominou. Isso é sinal de ruído, não de parâmetro estável.
- Esta amostra confirma, com 365 folds, o resultado neutro/negativo da TB-005-K (72h).

## Decisão: arquivamento da família EMA/SMA de cruzamento

**Aprovado pelo Architecture Owner em 2026-12-05.** A família EMA/SMA de cruzamento de curto prazo (`strategy_research.py`, candidatos TB-005-K) fica **ARQUIVADA como candidata a estratégia**.

- O código e os testes permanecem, como infraestrutura de pesquisa e referência de pipeline. Não serão removidos.
- **Não** reotimizar períodos nem custos sobre 2024 ou sobre os mesmos dados (sobreajuste). Retomar só com uma hipótese nova e documentada, conforme TB-REUSE-001: "não repetir estratégia rejeitada sem hipótese nova".
- As próximas hipóteses devem ser avaliadas no mesmo pipeline (coleta pública → custódia → walk-forward com custos e estresse) antes de qualquer discussão de paper/demo.

Nenhuma autorização de SDK, API autenticada, credencial, paper/demo conectado, ordem ou capital.
