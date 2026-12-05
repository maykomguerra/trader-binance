# TB-006-D — P2a: reversão à média (RSI(2) e Bollinger)

**Estado: IMPLEMENTADO + TESTADO com dados sintéticos.** Sem resultado com dados reais ainda. Não é autorização operacional.

**Decisões:** D-015 (P1 arquivada) e D-016 (P2a aprovada), ambas do Owner em 2026-12-05.

## Delta

| Arquivo | Mudança |
| --- | --- |
| `indicators.py` | `close_stdev`: desvio padrão populacional dos últimos N fechamentos (banda de Bollinger) |
| `strategy_families.py` | `RsiReversion` (Connors e Alvarez, 2009) e `BollingerReversion` (Bollinger, 2001; Chan, 2013) |
| `strategy_library.py` | Famílias P1 passam a `ARCHIVED`; `rsi_reversion` e `bollinger_reversion` entram como `ACTIVE` |
| `library_research.py` | Sem mudança de plano: roda as famílias `ACTIVE`, que agora são as 4 variantes P2a |

## Regras (decisão no fechamento, fill na próxima abertura, comprado/caixa)

| Variante | Entrada | Saída |
| --- | --- | --- |
| `rsi2_10_sma200` | RSI(2) de Wilder < 10 e fechamento > SMA 200 | RSI(2) > 70 |
| `rsi2_5_sma200` | RSI(2) < 5 e fechamento > SMA 200 | RSI(2) > 70 |
| `boll20_2_sma200` | Fechamento < SMA 20 − 2 desvios e fechamento > SMA 200 | Fechamento ≥ SMA 20 |
| `boll20_2` | Fechamento < SMA 20 − 2 desvios (controle sem filtro) | Fechamento ≥ SMA 20 |

As bandas incluem a barra da decisão, como na convenção de Bollinger. Nenhuma das regras tem stop, como nas publicações originais. O filtro SMA 200 só vale na entrada.

## Como rodar (Windows, dados já baixados na TB-006-C)

```powershell
$env:PYTHONPATH = "src"
python examples/research_strategy_library.py `
  --bundle C:\TraderBinanceData\bundles\BTCUSDT-1d-2018-2024 `
  --expected-csv-sha256 0a8a2a615f2b0db0ee99b51837b1f43ca710583d3bb4db7777cb44107802666d `
  --report-out C:\TraderBinanceData\reports\tb006-p2a-btc.json
python examples/research_strategy_library.py `
  --bundle C:\TraderBinanceData\bundles\ETHUSDT-1d-2018-2024 `
  --expected-csv-sha256 a9b20174a14a627722058fa3229089ad8c84e4e1a8aa4df8dfe6668bcc0c53cf `
  --report-out C:\TraderBinanceData\reports\tb006-p2a-eth.json
```

Rode a partir da `develop` atualizada, com o ledger versionado de 21 registros, para que N = 16. Depois, faça commit do ledger.

## Testes

300 testes locais. Cobrem: entrada no recuo acima da tendência, bloqueio abaixo da tendência, saída no repique, permanência enquanto RSI está baixo, entrada abaixo da banda inferior, saída na média, filtro de tendência, recusa de P1 como candidata e estudo de ponta a ponta só com P2a.

## Limites

Reversão à média gira mais que tendência, então os custos e os estresses pesam mais. Com RSI(2) < 5 há poucas entradas, e o critério 8 (≥ 30 fills) pode reprovar. Em mercado de baixa, o filtro SMA 200 deixa a estratégia quase sempre em caixa.
