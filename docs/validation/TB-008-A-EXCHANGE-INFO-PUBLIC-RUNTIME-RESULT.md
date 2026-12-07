# TB-008-A — leitura real do `exchangeInfo` público (resultado)

**Estado:** `RUNTIME_VALIDATED` (somente leitura pública). Não `OPERATIONALLY_AUTHORIZED`.
**Data:** 2026-12-07 02:20 UTC, máquina do Owner (Windows), com autorização do Owner para rodar a leitura. **Código:** `develop@a1d2c45`, em worktree separado (`C:\TraderBinanceData\wt-tb008a`); o clone de trabalho do Owner não foi alterado. Nenhum job TB-013-F1 rodava ao mesmo tempo.
**Decisão:** D-044. **Implementação:** [TB-008-A](../implementation/TB-008-A-PUBLIC-EXCHANGE-INFO-READ-ONLY.md).

## Comando

```powershell
$env:PYTHONPATH = "src"
python examples/fetch_binance_exchange_info.py --allow-public-market-data `
  --symbols BTCUSDT ETHUSDT --out C:\TraderBinanceData\exchange-info\2026-12-07
```

## Saída (literal)

```
TB-008-A: exchangeInfo sha256=2d62b5461e7aae8626d34666fccaff6462f0b6d07c235b4deafcdf28e0551746 serverTime=1796610038443 clock_skew_ms=-1600
  EQUAL: 26
  DECLARED_STRICTER: 2
  DECLARED_LOOSER: 0
  MISSING: 0
  BTCUSDT MARKET_LOT_SIZE.maxQty: declared=100 exchange=145.06538162 -> DECLARED_STRICTER
  ETHUSDT MARKET_LOT_SIZE.maxQty: declared=2000 exchange=5131.3924725 -> DECLARED_STRICTER
READ-ONLY. Verified filters do not authorize any order.
```

Código de saída 0 (`ok: true`).

## Evidência (fora do Git, na máquina do Owner)

| Arquivo | Tamanho | SHA-256 / conteúdo-chave |
| --- | --- | --- |
| `exchange_info.raw.json` | 10.431 bytes | `2d62b5461e7aae8626d34666fccaff6462f0b6d07c235b4deafcdf28e0551746` (conferido com `Get-FileHash`) |
| `diff_report.json` | 5.740 bytes | `TB-EXCHANGE-INFO-DIFF/v1`, `ok: true`, declarado `cea297604cbcc4e178aea6dfbd3271b7fe64bda103a5c019afe307d1cac9bd86`, URL `https://data-api.binance.vision/api/v3/exchangeInfo?symbols=%5B%22BTCUSDT%22%2C%22ETHUSDT%22%5D` |
| `verified_filters.json` | 2.604 bytes | `TB-VERIFIED-SPOT-FILTERS/v1`, `verified_against_exchange: true`, `server_time_utc` 2026-12-07T02:20:38.443Z, `received_at_utc` 2026-12-07T02:20:40.749Z |

## Resultado

| Símbolo | Campo | Declarado | Binance (2026-12-07) | Veredito |
| --- | --- | --- | --- | --- |
| ambos | status | TRADING | TRADING | igual |
| ambos | PRICE_FILTER min / max / tick | 0.01 / 1000000 / 0.01 | igual | igual |
| BTCUSDT | LOT_SIZE min / max / step | 0.00001 / 9000 / 0.00001 | igual | igual |
| ETHUSDT | LOT_SIZE min / max / step | 0.0001 / 9000 / 0.0001 | igual | igual |
| ambos | MARKET_LOT_SIZE min / step | 0 / 0 | 0 / 0 | igual |
| BTCUSDT | MARKET_LOT_SIZE maxQty | 100 | 145.06538162 | declarado mais restritivo |
| ETHUSDT | MARKET_LOT_SIZE maxQty | 2000 | 5131.3924725 | declarado mais restritivo |
| ambos | NOTIONAL min / applyMin / max / applyMax | 5 / true / 9000000 / false | igual | igual |

Filtros não modelados, listados nos dois símbolos: `ICEBERG_PARTS`, `MAX_NUM_ALGO_ORDERS`, `MAX_NUM_ORDERS`, `MAX_NUM_ORDER_AMENDS`, `MAX_NUM_ORDER_LISTS`, `PERCENT_PRICE_BY_SIDE`, `TRAILING_DELTA`. Relógio local 1,6 s adiantado em relação ao `serverTime`.

## Leitura

- Confirma a conferência manual de 2026-10-20 ([TB-011-C](TB-011-C-DECLARED-FILTERS-PUBLIC-CHECK.md)): tick, step e mínimo de 5 USDT, que decidem ordens de ~USD 200, são iguais aos reais. Nenhum campo declarado é mais frouxo, então as simulações de 2024 não aceitaram ordem que a Binance recusaria por esses filtros.
- `MARKET_LOT_SIZE.maxQty` mudou desde outubro (BTC 142,98 → 145,07; ETH 3.741 → 5.131), o que confirma que esse limite deve vir do `exchangeInfo` no momento do uso; o declarado continua mais restritivo e não precisa mudar.

## Limites

- Snapshot de um instante; os filtros devem ser lidos de novo antes de cada uso.
- Só BTCUSDT e ETHUSDT. `avgPriceMins` e os filtros não modelados não entram na corretora simulada.
- Taxa (10 bps) e slippage (5 bps) continuam declarados, não verificados.
- Leitura pública sem chave; não autoriza conexão autenticada, Testnet/Demo, ordens ou capital.
