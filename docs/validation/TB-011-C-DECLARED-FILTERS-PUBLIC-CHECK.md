# TB-011-C — conferência dos filtros declarados com o exchangeInfo público da Binance Spot

**Data:** 2026-12-07. **Estado:** conferência DOCUMENTED. Não muda código, não muda `config/binance_spot_filters_declared.json`, não muda permissões.

## O que foi conferido

Os números por símbolo de [`config/binance_spot_filters_declared.json`](../../config/binance_spot_filters_declared.json) (BTCUSDT, ETHUSDT), escritos à mão na TB-011-C, contra a resposta pública de `GET /api/v3/exchangeInfo?symbols=["BTCUSDT","ETHUSDT"]` no host público de dados de mercado `data-api.binance.vision` (endpoint sem autenticação, só leitura, documentado em [General endpoints](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/general-endpoints)).

**Fonte e data do snapshot:** cópia armazenada pela ferramenta de leitura web, obtida em 2026-10-20 12:44 UTC (`serverTime` 1792500254407 = 2026-10-20 12:44:14 UTC). O ambiente de nuvem não alcança os hosts da Binance diretamente (proxy recusa), e o PC do Owner não foi usado. Nenhuma credencial, SDK, endpoint privado ou ordem.

## Resultado

| Símbolo | Campo | Declarado | exchangeInfo (2026-10-20) | Situação |
| --- | --- | --- | --- | --- |
| ambos | status | TRADING | TRADING | igual |
| ambos | PRICE_FILTER min / max / tick | 0.01 / 1000000 / 0.01 | 0.01 / 1000000 / 0.01 | igual |
| BTCUSDT | LOT_SIZE min / max / step | 0.00001 / 9000 / 0.00001 | 0.00001 / 9000 / 0.00001 | igual |
| ETHUSDT | LOT_SIZE min / max / step | 0.0001 / 9000 / 0.0001 | 0.0001 / 9000 / 0.0001 | igual |
| ambos | MARKET_LOT_SIZE min / step | 0 / 0 | 0 / 0 | igual |
| BTCUSDT | MARKET_LOT_SIZE maxQty | 100 | 142.98370104 | **diverge** (declarado menor) |
| ETHUSDT | MARKET_LOT_SIZE maxQty | 2000 | 3741.28963125 | **diverge** (declarado menor) |
| ambos | NOTIONAL min / applyMinToMarket | 5 / true | 5 / true | igual |
| ambos | NOTIONAL max / applyMaxToMarket | 9000000 / false | 9000000 / false | igual |
| ambos | NOTIONAL avgPriceMins | não modelado | 5 | limite já declarado |
| ambos | MIN_NOTIONAL (legado) | ausente | ausente | igual |

Tick, step e mínimo de 5 USDT, que são os valores que afetam ordens de ~USD 200, conferem.

## Decisão técnica sobre as divergências

`MARKET_LOT_SIZE.maxQty` não foi alterado:

1. É um valor que a Binance recalcula periodicamente (números quebrados como 142.98370104 mostram isso); qualquer valor fixo fica desatualizado.
2. O declarado é **mais restritivo** que o real, então a simulada nunca aceita uma ordem que a corretora recusaria por esse filtro. Com capital virtual de 10.000 USDT (D-037) ou real de ~USD 200, o limite de 100 BTC / 2000 ETH nunca é tocado.
3. Mudar o arquivo muda o SHA-256 (`cea297…`), que entra no `run_id` e nos IDs de ordem: quebraria a retomada das execuções de 2024 já registradas ([TB-011-E](TB-011-E-SIMULATED-ACCOUNT-2024-RUNTIME-RESULT.md)) e exigiria regenerar a fixture da UI, sem ganho de comportamento.

O valor real deve vir do `exchangeInfo` em tempo de uso no adaptador TB-008, não de arquivo.

## Limites

- `verified_against_exchange` continua `false`: um snapshot armazenado de 2026-10-20 não é verificação conectada (TB-008). O limite `DECLARED_FILTERS_UNVERIFIED` continua valendo, agora com os valores estáticos conferidos.
- `avgPriceMins` (preço médio de 5 min usado pela Binance para NOTIONAL em ordens a mercado) não é modelado; a simulada usa o fechamento da vela.
- Taxa (10 bps) e slippage (5 bps) não vêm do `exchangeInfo` e não foram conferidos aqui.
- Vale só para BTCUSDT e ETHUSDT. Nenhuma autorização de negociação.
