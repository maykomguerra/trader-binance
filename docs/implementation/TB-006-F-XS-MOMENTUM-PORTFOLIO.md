# TB-006-F — Avaliador de carteira multi-moeda e P4 momentum transversal

**Estado: IMPLEMENTADO + TESTADO só com dados sintéticos.** Nenhum preço ou volume real foi usado. Não é autorização operacional, não conecta à Binance e não envia ordens.

**Decisão:** D-020. **Regras:** [pré-registro TB-006-F](../research/TB-006-F-P4-XS-MOMENTUM-PREREGISTRATION.md), aplicado sem mudança de regra ou parâmetro.

## Objetivo

Avaliar uma carteira com várias moedas ao mesmo tempo (até agora o motor avaliava um símbolo por vez), com o motor de risco TB-007-A decidindo cada compra, e rodar a grade P4 (N = 6) com os critérios D-014 adaptados.

## Delta

| Arquivo | Mudança |
| --- | --- |
| `src/trader_binance/xs_data.py` (novo) | Exclusões pré-registradas (`classify_base`); leitura da listagem pública do bucket (só nomes); manifesto do universo com 2025 recusado; leitor de arquivo mensal 1d que **aceita mês parcial** (listagem/deslistagem), exigindo grade diária UTC, ordem estrita, milissegundos e `.CHECKSUM`; `load_universe` com SHA-256 do conjunto para o ledger |
| `src/trader_binance/xs_momentum.py` (novo) | `MarketPanel` (épocas de listagem por buraco ≥ 7 dias, elegibilidade 90/30, ranking por volume, retornos F, ATR de Wilder por época); simulador de carteira com execução na abertura seguinte, vendas antes de compras, stop do motor de risco no fechamento, saída forçada com 200 bps quando falta candle; benchmarks BTC e universo em pesos iguais; estudo com os 10 critérios, PBO, DSR com N do ledger |
| `src/trader_binance/public_archive_collector.py` | `partial_daily_ok=True` (só 1d mensal) troca o portão de mês completo da TB-005-G pelo leitor acima. Padrão inalterado |
| `src/trader_binance/library_research.py` | O N dos estudos da biblioteca passa a contar as 6 variantes P4 pré-registradas (22 → 28), para a ordem dos estudos não reduzir N |
| `examples/list_xs_momentum_universe.py` (novo) | Lista os pares `*USDT` do bucket público e os meses 1d disponíveis até 2024-12 (nomes, sem preços) |
| `examples/collect_xs_momentum_universe.py` (novo) | Baixa o universo do `data.binance.vision` (D-012), uma pasta por símbolo, retomável |
| `examples/research_xs_momentum.py` (novo) | Roda o estudo, grava relatório JSON, uma auditoria de risco SHA-256 por variante e as 6 linhas do ledger |
| `docs/research/data/TB-006-F-UNIVERSE-LISTING.json` (novo) | Universo congelado em 2026-12-05: **470** pares incluídos (17.573 arquivos mensais até 2024-12, deslistados como `BCHABCUSDT`, `VENUSDT`, `BCCUSDT` incluídos) e 78 excluídos com motivo |
| `tests/test_xs_momentum.py` (novo) | 11 testes: exclusões, listagem e 2025 selado, mês parcial e checksum, coletor com mês parcial, universo top 20/90/30, época por buraco de 7 dias, seleção top K com motor de risco ≤ 2% e causalidade, saída forçada com penalidade, benchmarks, estudo completo com N = 28 |

## Escolhas de implementação que o pré-registro não detalhava

Estas escolhas foram feitas antes de qualquer dado real e ficam fixas:

1. **Caixa disponível** para as compras novas = caixa + valor estimado das vendas da mesma segunda, pelo fechamento de domingo, já descontando taxa e slippage.
2. Moeda cujo **stop disparou no mesmo domingo** do rebalanceamento não é recomprada nessa semana.
3. A posição mantida conserva o stop original da entrada (o stop é fixo, como no TB-007-A).
4. "Início do mês" da trava de 6% = patrimônio no último fechamento do mês anterior (no 1º segmento, o caixa inicial).
5. Compra sem candle na abertura de segunda é recusada e o caixa fica em USDT.
6. **Benchmark em pesos iguais:** 1/n exato toda semana, alvo já descontado do custo de ida, **sem mínimo de ordem** (é um controle estatístico; com 200 USDT e 20 moedas cada fatia fica abaixo de 10 USDT). A regra de saída forçada vale também para ele.
8. **Qualidade dos dados (regra geral, fixada antes de ver qualquer resultado).** Depois de duas paradas da coleta (`AGIXUSDT` 2024-07 terminando com candle de 3 h; `BCCUSDT` 2018-11 com candle truncado no halt do hard fork BCH e um candle final de volume zero), o leitor separa:
   - **integridade → recusa o arquivo:** checksum, layout do ZIP, nº de colunas, número ilegível, horário fora da grade diária UTC ou fora de milissegundos, duplicata ou fora de ordem, candle fora do mês;
   - **dado de um candle → descarta só o candle:** `TRUNCATED_CANDLE` (fecha antes do fim do dia), `ZERO_VOLUME_CANDLE` (nada negociado), `NON_POSITIVE_PRICE`, `INCONSISTENT_OHLC`;
   - **linha fantasma depois de um candle truncado → descarta a linha** (`GHOST_ROW_AFTER_TRUNCATION`): depois do halt/deslistagem o arquivo pode trazer linhas malformadas (ex.: `KLAYUSDT` 2024-10, em microssegundos, volume zero e fechamento antes da abertura). A mesma linha **sem** truncamento anterior continua sendo falha de integridade. KLAY termina em 2024-10-27.

   Candle descartado vale como **dia ausente**: a moeda fica inelegível enquanto o dia estiver na janela de 30, 7+ dias ausentes abrem época nova, e uma posição sem candle sai pela saída forçada pré-registrada (último fechamento completo, +200 bps). No BCC isso encerra a série em 2018-11-14. Os descartes vão para o recibo (`dropped_candles`), para o `collection-report.json` e para o relatório do estudo (`dropped_candles`). A coleta ganhou `--keep-going`, que não para no primeiro erro e lista todas as falhas no fim.
7. **BTC comprar-e-manter:** compra na primeira abertura com quantidade calculada pelo fechamento de domingo, descontando custos.

## Medição em escala (dados sintéticos)

400 símbolos sintéticos, 2017-08 a 2024-12: painel em ~1 s, estudo completo (6 variantes × 3 cenários de custo + 2 benchmarks, 27 segmentos) em ~3 s. Cabe com folga numa máquina comum.

## Limites declarados

Os do pré-registro (`ARCHIVE_COMPLETENESS_UNVERIFIED`, `DECLARED_SYMBOL_RULES_NOT_HISTORICAL`, `DELISTING_EXIT_PENALTY_ASSUMED`, `SEGMENTS_RESET_CASH_NOT_COMPOUNDED`, `IDEALIZED_NEXT_OPEN_FILLS`, `UNVERIFIED_SIDECAR_ORIGIN`, `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`), e mais:

- A listagem de símbolos vem do endpoint S3 público do mesmo bucket que o site `data.binance.vision` exibe. É leitura anônima de nomes, sem preços. Foi executada uma vez pelo agente na nuvem e o resultado ficou congelado no repositório; a coleta de preços continua só pelo `data.binance.vision` (D-012).
- O motor de risco continua sem estado persistente: cada segmento recomeça com conta nova.

## Como rodar (PowerShell, na raiz do repositório)

```powershell
$env:PYTHONPATH = "src"
# 1) Coleta (só 1d, até 2024-12; retomável)
python examples/collect_xs_momentum_universe.py --allow-public-download `
  --universe-manifest docs/research/data/TB-006-F-UNIVERSE-LISTING.json `
  --data-dir C:\TraderBinanceData\xs_universe_1d --keep-going
# 2) Estudo (offline)
python examples/research_xs_momentum.py `
  --universe-manifest docs/research/data/TB-006-F-UNIVERSE-LISTING.json `
  --data-dir C:\TraderBinanceData\xs_universe_1d `
  --ledger docs/research/ledger/TB-RESEARCH-TRIALS.jsonl `
  --out-dir C:\TraderBinanceData\reports\TB-006-F
```
