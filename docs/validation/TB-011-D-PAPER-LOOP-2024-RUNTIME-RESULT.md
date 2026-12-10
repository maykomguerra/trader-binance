# TB-011-D — Execução de 2024 na máquina do Owner (offline)

**Estado: RUNTIME_VALIDATED (offline).** Execução do loop da [TB-011-D](../implementation/TB-011-D-OFFLINE-PAPER-LOOP.md) sobre BTC/ETH 1h de 2024, na máquina do Owner, em 2026-12-06. Não é validação de estratégia, nem validação em corretora, nem autorização para operar.

## Como foi feito

- Código: commit `d973365` (PR #64), numa worktree temporária, já removida. O checkout do Owner não foi alterado.
- Dados: ZIPs públicos TB-010-A já coletados em `C:\TraderBinanceData\tb010\spot_1h`, de BTCUSDT e ETHUSDT 1h de 2023-10 a 2024-12 (2023-10 a 2023-12 só para aquecimento). Nada foi baixado. Conjunto `049fd3ec882e724cf0cefd6e2f6aa29fd34cc69d1a1366fb344b4932d9997c10`.
- Sem rede, API, credenciais ou ordens. Saídas em `C:\TraderBinanceData\paper\` (fora do Git).
- `tests/test_paper_loop.py`: 18 testes OK na máquina do Owner.

## Resultados

Todas as execuções terminaram com código 0, `status=COMPLETE` e último tick `2025-01-01T00:00Z`. Nenhuma acionou o kill switch, nenhuma teve rejeição da corretora e nenhuma ficou com posição abaixo do mínimo.

| Execução | Patrimônio final | Retorno | Queda máx. (marcada) | Ordens | Decisões de risco de entrada | Dias com/sem operação | Tempo |
| --- | --- | --- | --- | --- | --- | --- | --- |
| D4_MA50 (REJEITADA, exercício), 10.000 | 12.509,23 | +25,09% | 16,74% | 46 FILLED | 23 APPROVED / 23 REDUCED | 42 / 324 | 147 s com a de 200 |
| D4_MA50, 200 USDT | 250,19 | +25,10% | 16,69% | 46 FILLED | 23 / 23 | 42 / 324 | (incluído acima) |
| CASH, 10.000 | 10.000 | 0 | 0 | 0 | 0 | 0 / 366 | 54 s |
| BUY_HOLD_BTC, 10.000 | 12.419,57 (caixa 7.673,40) | +24,20% | 10,57% | 3 FILLED | 1 APPROVED / 2 REDUCED | 2 / 364 | 158 s com a de 200 |
| BUY_HOLD_BTC, 200 USDT | 248,18 (caixa 153,66) | +24,09% | 10,53% | 3 FILLED | 1 / 2 | 2 / 364 | (incluído acima) |

Retorno do preço do BTC no período, sem custos: +121,31%.

**Verificação em 200 USDT (D-037):** **zero** ordens recusadas por mínimo de ordem, tanto no risco quanto na corretora, em D4 e em BUY_HOLD_BTC. O motivo é que o tamanho vem do risco de 2% com stop de 2×ATR diário e do teto de 50% do grupo BTC+ETH; com isso cada ordem em 200 USDT fica entre dezenas de USDT e 100 USDT, muito acima do mínimo declarado de 5 USDT. O retorno em 200 USDT difere do de 10.000 só pelo arredondamento do passo de quantidade (cerca de 0,01 ponto percentual). Os testes sintéticos mostram que o mínimo passa a recusar ordens e a prender posições com capital bem menor (5 a 20 USDT).

**Por que o BUY_HOLD_BTC não acompanha o BTC:** aqui ele é "comprar e manter **através do motor de risco**", e não o benchmark puro. O RiskEngine (D-018, sem mudança) limita a entrada pelo risco de 2% e pelo teto de 50% em BTC+ETH, e não há rebalanceamento de posição aberta. Por isso ele termina com cerca de 62% em caixa e rende +24% contra +121% do preço. Isso é o comportamento esperado das regras atuais, não um defeito. O benchmark puro continua sendo o retorno do preço informado no resumo.

## Parar e retomar com dados reais

D4_MA50 em outra pasta: primeiro com `--until 2024-06-15` (PAUSED, 20 ordens, patrimônio 11.522,88), depois retomado até o fim (COMPLETE). Os 7 arquivos (`run.json`, `ledger.jsonl`, `orders.jsonl`, `risk_audit.jsonl`, `journal.jsonl`, `ticks.jsonl`, `summary.json`) têm SHA-256 **idênticos** aos da execução contínua (`summary.json` = `24C413C5…BF52`).

## SHA-256 de `summary.json`

| Execução | SHA-256 |
| --- | --- |
| d4-2024 (e d4-2024-resume) | `24C413C5FC6FBCC193D9A0386491C737719B012ECA4B42B2AAFC2ED6DEA5BF52` |
| d4-2024-200usdt | `17823EB39B7D954B203F65361CA27B558F84140642AE42D0D446DC6D9E34A8CF` |
| cash-2024 | `BF8A809463F606A0407BB99B6ADE42F6676D98FB18B06C40826671F1FACEB7CD` |
| bh-2024 | `B6A9D59625A92CD8230C3A25C8588C0A7289860C52AEB47AD5E943B9F6861977` |
| bh-2024-200usdt | `99FCE7CCF98F93C31617182EC817880C79E0527E0E060B5273207C5001409907` |

## Limites

Os resultados das estratégias de exercício **não** são evidência de lucro (D4 continua REJEITADA, D-034; 2024 foi um ano de alta e já foi usado em pesquisa). Valem também `DECLARED_FILTERS_UNVERIFIED`, `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`, `NO_PARTIAL_FILLS_NO_BOOK` e `NO_TRADING_AUTHORIZATION`. Os dados de 2025–2026 continuam selados.
