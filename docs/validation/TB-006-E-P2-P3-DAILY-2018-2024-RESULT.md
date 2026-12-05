# TB-006-D/E — Estudos P2a, P2b e P3 diários, 2018–2024

**Estado: EXECUTADO EM RUNTIME OFFLINE NA MÁQUINA DO OWNER (2026-12-05). Resultado NEGATIVO: todas as variantes foram REJEITADAS pelos critérios D-014.** Não é validação de estratégia nem autorização operacional.

**Código:** `develop@b2d6913` (PR #23), CLI `examples/research_strategy_library.py`, sem alteração. Variantes pré-registradas no commit `a50ce5b` (D-016, D-017).

**Fonte desta evidência:** a execução foi conduzida em outra sessão do projeto, no computador do Owner. Os números abaixo foram repassados por ela. Os relatórios JSON ficam fora do repositório e não foram relidos por esta sessão. O ledger versionado foi relido e verificado aqui (ver abaixo).

## Entrada

| Par | Período | CSV SHA-256 | Relatórios locais (`C:\TraderBinanceData\reports\`) |
| --- | --- | --- | --- |
| BTCUSDT 1d | 2018-01 a 2024-12 | `0a8a2a615f2b0db0ee99b51837b1f43ca710583d3bb4db7777cb44107802666d` | P2a `9f789ff9…5228`; P2a+P2b `c1d990fc…3e8e` |
| ETHUSDT 1d | 2018-01 a 2024-12 | `a9b20174a14a627722058fa3229089ad8c84e4e1a8aa4df8dfe6668bcc0c53cf` | P2a `be0dbf4d…ce3a`; P2a+P2b `6614069e…938e` |
| ETHBTC 1d | 2018-01 a 2024-12 (84 ZIPs conferidos) | `29bc3197d34a33ee54991040ab5f21e761b126f604bd7091e69bbd459c41ea81` | P3 `5276b664…2630` |

Mesmo plano da D-014/TB-006-C: 365 barras de aquecimento, 24 segmentos de 90 dias, 200 USDT (ou 0,003 BTC no ETHBTC) virtuais por segmento, custos 10+5 bps, estresses 20+15 e 40+35 bps, 2025 selado. **N = 22** para o Deflated Sharpe.

## Resultado P2 (9 variantes: P2a + P2b)

| | BTCUSDT soma / Sharpe | ETHUSDT soma / Sharpe |
| --- | --- | --- |
| Buy-and-hold | 1023,8 / 1,09 | 1044,8 / 1,05 |
| Melhor variante | `elder_triple_screen_d`: 624,5 / 1,04 | `elder_triple_screen_d`: 665,5 / 0,87 |
| Pior variante | `boll20_2_sma200`: −10,1 / 0,06 | `carter_bb20_slope`: −185,8 / −0,39 |
| PBO (CSCV) | 0,45 | 0,43 |

- Nenhuma variante superou o Sharpe do buy-and-hold, nenhuma teve DSR ≥ 0,95 e todas falharam no PBO < 0,25.
- Rodada só com as 4 da P2a: todas rejeitadas; a melhor foi `boll20_2_sma200` no ETH, Sharpe 0,88.

## Resultado P3 (rotação ETH/BTC, `didi_ethbtc_3_8_20`)

| Medida | Estratégia | Buy-and-hold ETH |
| --- | --- | --- |
| Soma dos segmentos | +0,0020 BTC | +0,0012 BTC |
| Sharpe anualizado | 0,39 | 0,26 |

- Positiva em 13 de 24 segmentos, 172 operações.
- Passou: custos, estresse adverso, regimes e mínimo de 30 operações.
- **Falhou no Deflated Sharpe: 0,83 (mínimo 0,95).** No estresse severo a soma fica negativa (−0,0011 BTC).
- Com uma variante só, PBO e vizinhança não são avaliados.
- Leitura: é o único resultado próximo, mas não é evidência. A vantagem desaparece com custo severo e o Sharpe não se distingue do acaso depois de 22 tentativas.

## Ledger

`docs/research/ledger/TB-RESEARCH-TRIALS.jsonl`: **40 registros, 22 variantes distintas, cadeia verificada** por `read_trials` e por `examples/strategy_library_status.py`.

A branch de origem (`claude/tb006e-ledger-1796510575`, commit `dbb60dc`) empilhava dois apêndices feitos a partir da mesma linha 21: a primeira rodada P2a (commit `86de9f5`, 8 linhas) e a rodada completa P2a+P2b+P3 (19 linhas), que reexecutou as mesmas 4 variantes P2a com o mesmo resultado. Concatenados, quebravam a cadeia na linha 30 e o ledger deixava de abrir. Nenhum registro foi alterado ou recalculado:

- o ledger principal ficou com as linhas 1–21 e a rodada completa (cadeia contínua, idêntica ao ledger local do Owner);
- as 8 linhas da primeira rodada P2a estão preservadas sem alteração em `TB-RESEARCH-TRIALS-FORK-TB006D.jsonl` (o `prev_sha256` da primeira linha aponta para a linha 21 do principal).

As variantes são as mesmas nos dois ramos, então N não muda.

## Limites

- Diário apenas; 4h excede o limite de 10 mil barras do replay.
- Sem stops/limites dentro da barra e sem estado de entrada (alvos em R, SafeZone, Chandelier, saída por tempo), o que simplifica Elder e Singh em relação aos livros.
- Números dos relatórios repassados, não relidos aqui.
- **Nenhuma autorização financeira.**
