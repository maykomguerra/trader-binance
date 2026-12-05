# TB-006-E — Estratégias dos livros: P2b (5 variantes) e P3 ETHBTC (1 variante)

**Estado: IMPLEMENTADO + TESTADO com dados sintéticos.** As regras foram pré-registradas no commit `a50ce5b` ([pré-registro](../research/TB-006-E-BOOK-STRATEGIES-PREREGISTRATION.md)), antes de qualquer dado real. Não é autorização operacional.

**Decisão:** D-017 (escopo aprovado pelo Owner em 2026-12-05).

## Delta

| Arquivo | Mudança |
| --- | --- |
| `strategy_families.py` | `CarterBb50Rsi3`, `SinghTrendBouncer`, `CarterBb20Slope`, `ElderRay`, `ElderTripleScreenDaily` (família `book_reversion`) e `DidiRatioRotation` (família `ratio_rotation`) |
| `strategy_library.py` | `FamilyEntry.quote_assets`: famílias de par USDT e a rotação em par BTC. As duas famílias novas entram `ACTIVE` |
| `library_research.py` | Caixa virtual por moeda de cotação: 200 USDT ou 0,003 BTC. Escolhe as variantes `ACTIVE` daquela cotação. **N = ledger ∪ todas as variantes registradas** (22), então a ordem dos estudos não reduz N |

Única interpretação adicionada ao pré-registro: no Singh, uma banda de largura zero (preços idênticos) não conta como "toque na banda superior". Isso só acontece com preço totalmente parado.

## Como rodar no Windows (depois do merge)

**P2a + P2b** (9 variantes nos pares USDT; o PBO cobre as 9). Use os bundles já coletados:

```powershell
$env:PYTHONPATH = "src"
python examples/research_strategy_library.py `
  --bundle C:\\TraderBinanceData\\bundles\\BTCUSDT-1d-2018-2024 `
  --expected-csv-sha256 0a8a2a615f2b0db0ee99b51837b1f43ca710583d3bb4db7777cb44107802666d `
  --report-out C:\\TraderBinanceData\\reports\\tb006-p2-btc.json
python examples/research_strategy_library.py `
  --bundle C:\\TraderBinanceData\\bundles\\ETHUSDT-1d-2018-2024 `
  --expected-csv-sha256 a9b20174a14a627722058fa3229089ad8c84e4e1a8aa4df8dfe6668bcc0c53cf `
  --report-out C:\\TraderBinanceData\\reports\\tb006-p2-eth.json
```

**P3** (coletar ETHBTC primeiro):

```powershell
python examples/collect_binance_spot_history.py --allow-public-download `
  --symbol ETHBTC --base ETH --quote BTC --interval 1d `
  --from 2018-01 --to 2024-12 --data-dir C:\\TraderBinanceData\\spot `
  --combine-out C:\\TraderBinanceData\\bundles\\ETHBTC-1d-2018-2024
python examples/research_strategy_library.py `
  --bundle C:\\TraderBinanceData\\bundles\\ETHBTC-1d-2018-2024 `
  --expected-csv-sha256 <sha impresso pelo coletor> `
  --report-out C:\\TraderBinanceData\\reports\\tb006-p3-ethbtc.json
```

Se a rodada P2a (4 variantes) já tiver sido feita, repetir com as 9 grava de novo as 4 P2a no ledger. N não muda (as variantes são as mesmas), mas o PBO passa a ser calculado sobre as 9. Depois, faça commit do ledger.

## Testes

308/308 locais. Cada regra é testada na entrada, no bloqueio e na saída, com velas sintéticas montadas para cada condição pré-registrada. A rotação roda em ETHBTC com resultado medido em BTC, e as contagens do registro e o roteamento por cotação também são testados.

## Limites

- Sem ordens stop ou limite dentro da barra: "toque" vira sinal no fechamento, e "stop" vira saída por fechamento, executada na abertura seguinte.
- Triple Screen em diário, com a tela semanal aproximada por EMA de 65 dias.
- Sem alvos em R, SafeZone, Chandelier ou saída por tempo: o contrato não tem estado de entrada.
- P3 com uma variante só: PBO e vizinhança ficam `NOT_EVALUATED`.
