# TB-006-C — Estudo P1 em BTCUSDT e ETHUSDT diários, 2018–2024

**Estado: EXECUTADO EM RUNTIME OFFLINE NA MÁQUINA DO OWNER (2026-12-05). Resultado NEGATIVO: as 18 avaliações (9 variantes × 2 pares) foram REJEITADAS pelos critérios D-014.** Não é validação de estratégia nem autorização operacional.

**Código:** `develop@99dbf35` (PR #21), CLIs `examples/collect_binance_spot_history.py --interval 1d` e `examples/research_strategy_library.py`, sem alteração.

**Fonte desta evidência:** a execução foi conduzida em outra sessão do projeto, no computador do Owner. Os números abaixo foram repassados por ela. Os relatórios JSON ficam fora do repositório e não foram relidos por esta sessão.

## Entrada

| Par | Período | CSV SHA-256 | Relatório local |
| --- | --- | --- | --- |
| BTCUSDT 1d | 2018-01 a 2024-12 | `0a8a2a615f2b0db0ee99b51837b1f43ca710583d3bb4db7777cb44107802666d` | `C:\TraderBinanceData\reports\tb006-p1-btc.json` (SHA `231de8fb…bdbd`) |
| ETHUSDT 1d | 2018-01 a 2024-12 | `a9b20174a14a627722058fa3229089ad8c84e4e1a8aa4df8dfe6668bcc0c53cf` | `C:\TraderBinanceData\reports\tb006-p1-eth.json` (SHA `93771d94…984f`) |

O plano foi o fixado na D-014 e na TB-006-B, antes dos dados: 365 barras de aquecimento e **24 segmentos de 90 dias**, com 200 USDT virtuais por segmento. O tamanho de posição foi por fração do patrimônio, com custos de 10+5 bps e estresses de 20+15 e 40+35 bps. Os dados de 2025 continuaram selados. **N = 12** para o Deflated Sharpe: 3 EMA/SMA arquivadas + 9 P1.

## Resultado

| Medida | BTCUSDT | ETHUSDT |
| --- | --- | --- |
| Variantes rejeitadas | 9 de 9 | 9 de 9 |
| PBO (CSCV, 16 blocos) | **0,629** | **0,294** |
| Alguma variante superou o buy-and-hold 100% em retorno total? | Não | Não |
| Maior Sharpe anualizado entre as variantes | tsmom30: 1,382 | tsmom30: 1,174; sma200_filter_vt0.4_30: 1,240 |

- **Critério 6 (PBO < 0,25)** reprovou todas as variantes nos dois pares. O PBO mede a família de variantes como um todo, então reprova todas juntas.
- Em BTC, PBO de 0,629 quer dizer que a melhor variante dentro da amostra ficou abaixo da mediana fora dela em cerca de 63% das divisões. A escolha da "melhor" foi pior que o acaso.
- Em ETH (0,294), o PBO foi menor, mas ainda acima do limite.
- O Sharpe alto de tsmom30 e da SMA 200 com vol-alvo vem principalmente de ficar em caixa nas quedas: menos volatilidade, não mais retorno. Nenhuma superou o buy-and-hold no retorno total.
- O resultado por critério das demais variantes está nos JSONs locais. Esta sessão não os releu, então não os resume aqui.

## Leitura

- No período 2018–2024 diário, as regras de tendência P1 não produziram uma vantagem estável, depois de corrigir pelo número de tentativas e pela instabilidade da seleção.
- O ganho de Sharpe sem ganho de retorno é compatível com a literatura de volatility management. Isso é redução de risco, não lucro adicional.
- **Não reotimizar** as famílias P1 sobre os mesmos dados. Uma nova tentativa exige hipótese nova documentada, e toda variante nova entra no ledger e aumenta N.

## Ledger e pendências

- **Ledger versionado:** as 18 avaliações (todas `REJECTED`) estão em `docs/research/ledger/TB-RESEARCH-TRIALS.jsonl`, commit `59da29c`. A cadeia SHA-256 é verificada pelo CI, e os `dataset_sha256` batem com os CSVs acima. O ledger tem 21 registros e 12 variantes distintas.
- Decisão do Owner sobre arquivar as famílias P1 (proposta D-015).

Nenhuma autorização de SDK, API autenticada, credencial, paper/demo, ordem ou capital.
