# TB-005-L — Coletor de arquivos públicos Spot (data.binance.vision) e pesquisa multi-fold

**Status:** IMPLEMENTADO / testes sintéticos aprovados localmente. **Download real ainda não validado em runtime** (o ambiente de desenvolvimento bloqueia `data.binance.vision`; validar no computador do Owner).

## Objetivo
Ampliar a base de 72 candles da TB-005-K para meses de candles públicos, com verificação de CHECKSUM, gravação em pasta persistente e repetição da pesquisa TB-005-K com muitos folds.

## O que foi reaproveitado
- **TB-005-G** `convert_binance_spot_zip` / `_period_bounds`: cada ZIP baixado passa pelo mesmo gate dos arquivos manuais (layout nativo, cobertura completa, unidade ms/µs, membros seguros).
- **TB-005-I** `multi_archive_spot`: a lógica de combinação foi fatorada em `_combine`; `combine_checked_spot_archives` mantém os limites 2–12 / 512. Novo `combine_long_spot_history`: 2–400 arquivos / 10.000 candles (limite TB-005-F).
- **TB-005-F** admissão final; **TB-005-E** walk-forward; **TB-005-K** `FIXED_PLAN` (3 candidatos EMA/SMA, 200 USDT fictícios, 0,001 BTC, custos 10/5, estresses 20/15 e 40/35) sem alteração.

## Delta
| Arquivo | Mudança |
|---|---|
| `src/trader_binance/public_archive_collector.py` | Plano de URLs (mensal/diário), coleta com `fetch` injetado (módulo sem rede), SHA-256 contra `.CHECKSUM`, staging + `os.replace` atômico, recibo `TB-SPOT-COLLECTION-RECEIPT/v1`, retomada sem novo download, nunca sobrescreve, recusa pasta temporária, recusa período não encerrado e combinações acima de 10.000 linhas (ex.: 1m mensal). |
| `src/trader_binance/collected_spot_research.py` | Repete o plano TB-005-K sobre todo o histórico admitido: `folds = (N − treino) / OOS`, sem truncar cauda; custódia validada por contiguidade/índices/hashes. |
| `src/trader_binance/walk_forward.py` | Limites 8 folds / 512 slots → 400 folds / 10.000 slots (cada fold continua ≤ 512 pelo `HoldoutPlan`). Cada fold recebe só a fatia de evidência da sua janela; uma passada global mantém a detecção de conflito de identidade. |
| `examples/collect_binance_spot_history.py` | **Único ponto de rede do projeto**: GET HTTPS anônimo só para `data.binance.vision`, sem redirects, cookies ou chaves; exige `--allow-public-download`. Opcional `--combine-out`. |
| `examples/research_collected_spot_history.py` | CLI offline da pesquisa multi-fold. |
| CI | Guarda de fronteira agora também proíbe `urllib`/`http.client` em `src/`; CLIs novas verificadas com `--help`. |

## Uso (PowerShell)
```powershell
$env:PYTHONPATH = "src"
python examples/collect_binance_spot_history.py --allow-public-download `
  --symbol BTCUSDT --base BTC --quote USDT --interval 1h --from 2024-01 --to 2024-12 `
  --data-dir C:\TraderBinanceData\spot --combine-out C:\TraderBinanceData\bundles\BTCUSDT-1h-2024
python examples/research_collected_spot_history.py --bundle C:\TraderBinanceData\bundles\BTCUSDT-1h-2024 `
  --expected-csv-sha256 <SHA impresso pelo coletor> --report-out C:\TraderBinanceData\reports\tb005l-2024.json
```
12 meses de 1h = 8.784 candles (2024), 365 folds de 24h com treino 24h.

## Testes
`tests/test_public_archive_collector.py` (+10): URLs e recusas do plano, download+recibo, retomada sem novo download, adulteração detectada na retomada, CHECKSUM divergente não grava nada, 404 bloqueia, arquivo sem recibo recusado, pasta temporária recusada, limite TB-005-I preservado, pesquisa de 58 folds determinística, custódia incoerente bloqueada. Suíte total: **255 testes**.

## Limites
- `.CHECKSUM` vem do mesmo host: detecta corrupção/truncamento, **não é assinatura independente** (`UNSIGNED_SAME_HOST_SIDECAR`).
- Recebimento histórico continua `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`.
- Pesquisa retrospectiva/exploratória; folds independentes, soma não composta; não é prova de rentabilidade.
- Nenhuma chave, conta, SDK, endpoint privado, ordem, paper/demo ou capital.
