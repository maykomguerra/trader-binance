# TB-009-E — P5 (família D3): portões 1–3 com dados reais, 2020–2024

**Estado: EXECUTADO EM RUNTIME OFFLINE NA MÁQUINA DO OWNER (2026-12-06). Resultado NEGATIVO:** nenhum gatilho real passou no portão 1 em nenhum tempo gráfico, e o regime falhou no portão 3 em BTC e ETH. Pelo pré-registro, todos os portões precisam passar; logo **nenhuma variante da confluência P5 pode ser aprovada** e a grade de 48 (portões 4–11, TB-009-F) não é executada. Não é validação de estratégia nem autorização operacional.

**Regras:** [pré-registro TB-009-D](../research/TB-009-D-P5-CONFLUENCE-PREREGISTRATION.md) (D-023, aprovado antes de qualquer dado) e adendo 7.1, sem mudança. **Código:** `develop@c5258cb` (PRs #36, #38, #39), CLI `examples/research_tb009_events.py`. **Evidência:** [`data/TB-009-E-report.json`](data/TB-009-E-report.json), transcrição do relatório gerado na máquina do Owner (original `tb009e-report.json`, SHA-256 `a361c7a4…c5c3`; a transcrição tem os mesmos campos e valores, mas o SHA difere pela regravação). Ledger: as 12 linhas novas foram copiadas byte a byte; o arquivo resultante tem SHA-256 `51b61a04…1a37`, idêntico ao da máquina; cadeia íntegra, 58 linhas, **N = 40 variantes distintas**.

## Entrada

- BTCUSDT e ETHUSDT Spot, 600 arquivos mensais públicos de `data.binance.vision` com `.CHECKSUM` conferido; 15m/1h/4h de 2019-01 a 2024-12, 1d de 2018-01 a 2024-12. 2025 selado.
- Falhas da corretora (contadas, nunca preenchidas): 291 velas de 15m, 68 de 1h e 18 de 4h por símbolo; 22/9/13 linhas descartadas pelas regras de qualidade (inclui a linha de manutenção de 2020-12-21).
- Sinais só a partir de 2020-01-01; saída por invalidação, alvo ou 10 dias; custos 10+5 bps por lado; nulo de 1.000 sorteios, semente 20261206.

## Portão 1 — cada gatilho sozinho contra entradas aleatórias (BTC + ETH)

| Tempo | Setup | Eventos | R médio | Nulo | Percentil | Veredito |
| --- | --- | --- | --- | --- | --- | --- |
| 15m | fib_pullback | 11.005 | −0,385 | −0,413 | 0,998 | FAIL (R < 0) |
| 15m | breakout | 5.854 | −0,292 | −0,305 | 0,871 | FAIL |
| 15m | fib_placebo | 10.829 | −0,390 | −0,420 | 1,000 | FAIL (R < 0) |
| 1h | fib_pullback | 2.750 | −0,181 | −0,212 | 0,948 | FAIL (R < 0) |
| 1h | breakout | 1.506 | −0,154 | −0,139 | 0,233 | FAIL |
| 1h | fib_placebo | 2.589 | −0,195 | −0,220 | 0,906 | FAIL (R < 0) |
| 4h | fib_pullback | 696 | −0,092 | −0,094 | 0,522 | FAIL |
| 4h | breakout | 387 | −0,042 | −0,054 | 0,606 | FAIL |
| 4h | fib_placebo | 627 | −0,063 | −0,095 | 0,799 | FAIL |
| 1d | fib_pullback | 217 | +0,049 | +0,020 | 0,686 | FAIL |
| 1d | breakout | 131 | +0,011 | +0,027 | 0,377 | FAIL |
| 1d | fib_placebo | 185 | +0,103 | +0,023 | 0,919 | PASS (controle) |

## Portão 2 — Fibonacci contra placebo (0,45/0,55)

Fibonacci acima do placebo em 15m e 1h (ambos com R negativo); abaixo em 4h e 1d. Os níveis "mágicos" não mostram vantagem consistente.

## Portão 3 — o regime separa comportamentos?

| Símbolo | Limiar de direção (2018–19) | 2020–21 UP×DOWN | 2022 | 2023–24 | Duração mediana | Veredito |
| --- | --- | --- | --- | --- | --- | --- |
| BTCUSDT | 26,9% em 91 dias | +8,9% × +10,0% | só DOWN | só UP | 3 barras | FAIL |
| ETHUSDT | 38,9% em 91 dias | só UP | −17,5% (n = 2) × +17,1% | +0,5% × +18,3% (n = 1) | 3 barras | FAIL |

O regime troca de rótulo a cada 3 dias em mediana (mínimo exigido: 5) e não separa os retornos seguintes de forma estável.

## Leitura

1. **Custos dominam os tempos gráficos curtos.** Em 15m e 1h até as entradas aleatórias perdem 0,2–0,4 R por operação; o gatilho só reduz a perda um pouco.
2. **No 1d nada supera o acaso** com segurança. O único aprovado é o placebo: com 12 testes no percentil 90, cerca de 1,2 aprovação é esperada por sorte. Isso reforça a leitura de ruído.
3. **O filtro de regime de Tharp, com limiares de 2018–19, não serve como camada C1** neste mercado: oscila demais e quase não há dias UP e DOWN no mesmo subperíodo.

## Decisão

**D-026:** arquivar a confluência P5 (família D3 do TB-010) como candidata: setups `fib_pullback` e `breakout`, e o regime Tharp/DMI como filtro de entrada. Não rodar a grade de 48. Não reotimizar sobre 2019–2024 sem hipótese nova documentada. O código (pivôs, Fibonacci, regime, funil, estudo de evento) continua disponível como **features** para as famílias D1/D2 do TB-010, contando no N. 2025–2026 não é aberto.

## Avisos

`UNVERIFIED_SIDECAR_ORIGIN`, `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`, `IDEALIZED_NEXT_OPEN_FILLS`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
