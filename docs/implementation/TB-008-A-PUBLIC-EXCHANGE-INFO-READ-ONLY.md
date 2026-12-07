# TB-008-A — filtros verificados pelo `exchangeInfo` público (implementação)

**Estado:** `IMPLEMENTED` (testado só com fixture e fetch injetado). `RUNTIME_VALIDATED` só depois da rodada real na máquina do Owner. Não `OPERATIONALLY_AUTHORIZED`.
**Baseline:** `trader-binance/develop@0397f00`. **Plano:** [TB-008-A](TB-008-A-PUBLIC-READ-ONLY-PLAN.md). **Decisão:** D-044 (aprovada com o merge do PR #74).

## O que existe

| Peça | Arquivo | Rede |
| --- | --- | --- |
| Leitura do `exchangeInfo`, comparação declarado × real, documento verificado, `load_verified_filters` | `src/trader_binance/exchange_info.py` | nenhuma |
| Loader comum declarado/verificado (`symbol_filters_from_item`, `filters_from_document`); o declarado continua recusando `verified_against_exchange: true` | `src/trader_binance/paper_broker.py` | nenhuma |
| `filters_verified_against_exchange` do `run.json` vem do arquivo carregado (era constante `false`) | `src/trader_binance/paper_loop.py` | nenhuma |
| CLI com `--allow-public-market-data`: GET anônimo só em `https://data-api.binance.vision` `/api/v3/time` e `/api/v3/exchangeInfo`, sem redirect, limite de 2 MB, pasta nova sem sobrescrever | `examples/fetch_binance_exchange_info.py` | sim (D-044) |

Regras de comparação: mínimos maiores no declarado = `DECLARED_STRICTER`; máximos menores (0 = sem limite) = `DECLARED_STRICTER`; passo declarado múltiplo do real = `DECLARED_STRICTER`; `applyToMarket` verdadeiro só no declarado = `DECLARED_STRICTER`; o contrário é `DECLARED_LOOSER`. Status diferente de um declarado `TRADING` é `DECLARED_LOOSER`. `DECLARED_LOOSER` ou `MISSING` deixam `ok: false` e a CLI sai com código 2. Status desconhecido, filtro obrigatório ausente, número que não é texto decimal ou JSON inválido fazem a leitura falhar sem gravar nada. Filtros não modelados (`PERCENT_PRICE_BY_SIDE`, `MAX_NUM_ORDERS`, `ICEBERG_PARTS`, `TRAILING_DELTA` etc.) ficam listados no relatório e no snapshot. `MIN_NOTIONAL` legado vira `NOTIONAL` sem máximo.

Taxa e slippage não vêm do `exchangeInfo`: o snapshot copia os do arquivo declarado e diz isso em `costs_source`.

## Testes

`tests/test_exchange_info.py` (11): reproduz a conferência manual de 2026-10-20 (só `MARKET_LOT_SIZE.maxQty` como `DECLARED_STRICTER`), declarado mais frouxo, status `BREAK` e símbolo ausente, falhas fechadas, `MIN_NOTIONAL` legado, ida e volta do snapshot (regras de risco iguais às declaradas), lista de URLs permitidas, ausência de termos de credencial/endpoint privado na CLI, evidência gravada sem sobrescrever, saída 2, resposta inválida sem gravar nada. A fixture é o layout oficial com os valores do snapshot registrado na [conferência TB-011-C](../validation/TB-011-C-DECLARED-FILTERS-PUBLIC-CHECK.md); não é resposta capturada. O arquivo declarado e seu SHA-256 não mudaram, então as execuções de 2024 continuam retomando byte a byte.

## Rodada real (pendente, máquina do Owner)

A nuvem não alcança a Binance (proxy 403). No PowerShell, na raiz do repositório atualizado:

```powershell
$env:PYTHONPATH = "src"
python examples/fetch_binance_exchange_info.py --allow-public-market-data `
  --symbols BTCUSDT ETHUSDT --out C:\TraderBinanceData\exchange-info\2026-12-07
```

Saída esperada: `TB-008-A: exchangeInfo sha256=… serverTime=… clock_skew_ms=…`, contagens por veredito e `READ-ONLY…`; código 0, ou 2 se o declarado estiver mais frouxo em algum campo. Os três arquivos da pasta são a evidência a registrar em `docs/validation/`.

## Limites

- Só leitura pública. Nenhuma chave, assinatura, endpoint privado, `/sapi`, WebSocket, Testnet/Demo ou ordem.
- `avgPriceMins` e os filtros não modelados não entram na corretora simulada.
- Um snapshot vale para o momento do `serverTime`; filtros mudam e devem ser lidos de novo antes de cada uso.
- Filtros verificados não aprovam estratégia nem autorizam operar.
