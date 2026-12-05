# TB-005-K — Resultado da pesquisa EMA/SMA retrospectiva nos 72 candles Spot externos

**Estado: EXECUTADA EM RUNTIME OFFLINE NA MÁQUINA DO USUÁRIO. Resultado exploratório SEM SINAL ÚTIL.** A estratégia selecionada terminou praticamente no zero (+0,035 USDT fictícios, soma não composta de 2 folds), abaixo do comprar-e-manter da mesma quantidade (+1,327 USDT), e negativa nos dois cenários de custo estressado. Isto não é validação de estratégia, evidência de lucratividade nem autorização operacional.

**Data da execução:** 2026-12-05.
**Baseline funcional:** `develop@9aa8e4d655652e09cf7722ddcbf8567ec636e87d` (`git pull --ff-only` sem alterações; `git status --short` limpo).
**Código usado:** CLI original `examples/research_external_spot_72h.py` ([PR #13](https://github.com/maykomguerra/trader-binance/pull/13), [manifesto TB-005-K](../implementation/TB-005-K-EXTERNAL-HISTORY-RETROSPECTIVE-RESEARCH.md)). Nenhuma alteração de código.

## Reconstrução da entrada (sem repetir o gate TB-005-J)

Os artefatos da TB-005-J em `%TEMP%\tb005j-20261108-205615` tinham sido excluídos. O usuário baixou de novo, manualmente, os três pares ZIP/`.CHECKSUM` BTCUSDT 1h de 2025-01-02/03/04 do Binance Public Data (`data.binance.vision`, caminho `data/spot/daily/klines/BTCUSDT/1h/`) para uma pasta local fora do repositório.

- Os SHA-256 dos três ZIPs e dos três `.CHECKSUM` são **idênticos** aos da tabela da [TB-005-J](TB-005-J-BTCUSDT-MULTI-DAY-2025-01-02-04.md). Portanto, são os mesmos bytes já admitidos, e a auditoria não foi refeita.
- `examples/combine_spot_archives.py` regenerou o consolidado: 3 arquivos, 72 candles, custódia `[0,24)/[24,48)/[48,72)`, CSV SHA-256 `0d926f40855c1307641269241d58303ee13531b238db8454c723fe908f03fd0e` (8.143 bytes), igual ao da TB-005-J.
- O manifesto (`9e06a796…124a`) e a custódia (`5dd46d5d…a225`) têm hashes diferentes dos da TB-005-J porque o `--obtained-at-utc` declarado agora é outro (`2026-12-05T18:34:00Z`). Essa é uma declaração não verificada, não o horário real do download.
- Limites preservados: `MATCHED_SUPPLIED_LOCAL_SIDECAR`, `UNVERIFIED_SIDECAR_ORIGIN` e `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`.

## Plano fixo (já definido no código TB-005-K)

Rolling walk-forward TB-005-E: treino de 24h e OOS de 24h, 2 folds. Os candidatos foram EMA3/SMA4, EMA2/SMA5 e EMA3/SMA6. Cada fold começou com 200 USDT **fictícios**, posição fixa de 0,001 BTC e preenchimento na abertura do candle seguinte. Os custos base foram taxa de 10 bps e slippage de 5 bps. Os estresses foram 20/15 bps (adverso) e 40/35 bps (severo). Os benchmarks foram comprar-e-manter a mesma quantidade e ficar em caixa. Saldo e indicadores são reiniciados por fold.

## Saída da CLI

```text
TB-005-K: COMPLETE RETROSPECTIVE EXPLORATORY OFFLINE RESEARCH
CSV sha256: 0d926f40855c1307641269241d58303ee13531b238db8454c723fe908f03fd0e
72 external-source claimed candles; fold count: 2
Fold 1: TRAIN->OOS 2025-01-03T00:00:00Z, EMA3/SMA6, strategy=1.246219859400000 USDT, buy-hold=1.203062842085000 USDT, cash=0E-8 USDT
Fold 2: TRAIN->OOS 2025-01-04T00:00:00Z, EMA3/SMA6, strategy=-1.211437163575000 USDT, buy-hold=0.123516009995000 USDT, cash=0E-8 USDT
Independent OOS score counts + / - / 0: 1 1 0
SUM (NOT COMPOUNDED): 0.034782695825000 hypothetical USDT
Stress adverse -1.335218500050000
Stress severe -4.075803841900000
NO VERIFIED TRADING PERFORMANCE, ORIGINAL RECEIPTS, INDEPENDENT BINANCE SOURCE AUTHENTICATION OR TRADING AUTHORITY
```

Relatório JSON detalhado (13.517 bytes, SHA-256 `2d31544be94b983eebd9b79c6e88646776b364af1842e06e7b5ed735c9d90d38`), mantido localmente e não versionado.

## Resultado (USDT fictícios, variação líquida OOS por fold)

| Fold (OOS) | Treino: escore dos candidatos | Selecionado | Estratégia | Comprar e manter | Caixa | Adverso (estr. / B&H) | Severo (estr. / B&H) |
|---|---|---|---:|---:|---:|---:|---:|
| 1 (2025-01-03) | 3/4: −1,401; 2/5: −1,240; 3/6: −1,128 | EMA3/SMA6 | **+1,246** | +1,203 | 0 | +0,856 / +1,009 | +0,076 / +0,621 |
| 2 (2025-01-04) | 3/4: +0,124; 2/5: +0,691; 3/6: +1,246 | EMA3/SMA6 | **−1,211** | +0,124 | 0 | −2,191 / −0,073 | −4,152 / −0,466 |
| **Soma não composta** | | | **+0,035** | **+1,327** | 0 | **−1,335** | **−4,076** |

Outros dados do relatório: o fold 1 teve 2 preenchimentos e 0,195 USDT de taxas. O fold 2 teve 5 preenchimentos, 0,490 USDT de taxas e drawdown máximo de 0,74%. Nenhuma intenção foi rejeitada.

## Leitura

- No treino do fold 1, **os três candidatos perderam**. A seleção escolheu o menos ruim, não um candidato com evidência positiva.
- A estratégia superou o comprar-e-manter em 1 fold e perdeu em 1. Pela soma, ficou cerca de 1,29 USDT abaixo dele e só marginalmente acima de ficar em caixa.
- Com custos estressados, o resultado vira negativo. O ganho base é menor que o custo extra de operar.
- Com 2 folds de 24h, nenhuma conclusão estatística é possível em qualquer direção. **O resultado não justifica promover, ajustar ou reotimizar EMA/SMA** nesta amostra, porque reotimizar sobre os mesmos 72 candles seria sobreajuste.

## Conclusão e continuidade

**TB-005-K executada e registrada: resultado exploratório negativo/neutro, sem sinal útil.** Não repetir esta execução sem divergência material. A próxima evolução proposta é ampliar a base histórica pública (meses de candles, com custódia e integridade por arquivo) e repetir a pesquisa com muitos folds. Essa frente será tratada como tarefa separada.

Nenhuma autorização de SDK, API autenticada, credencial, paper/demo conectado, ordem ou capital.
