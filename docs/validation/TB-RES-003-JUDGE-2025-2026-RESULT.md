# TB-RES-003 — Juiz 2025–2026 do carry de funding

**Estado: EXECUTADO EM RUNTIME OFFLINE NA MÁQUINA DO OWNER (2026-12-07), rodada única. Resultado NEGATIVO: 0 de 4 variantes passaram. As 4 falharam só no J5 (retorno ≥ 4% a.a.).** Pela regra do [protocolo](../research/TB-RES-003-JUDGE-PROTOCOL.md), fixada antes dos dados, **a família C1 é arquivada** e o juiz fica gasto para ela. Isto não é autorização de nada, e a D-001 não muda.

**Regras:** [protocolo do juiz](../research/TB-RES-003-JUDGE-PROTOCOL.md) (D-046), com a janela fechada em 2026-10-31 pelo Owner antes de qualquer cálculo, porque 2026-11 ainda não tinha sido publicado. **Código:** `claude/project-thread-bx4ear@b1f3ab5`, variantes congeladas `53c4dde5…2072`; 47 testes OK antes da rodada. **Relatório:** [`data/TB-RES-003-JUDGE-report.json`](../research/data/TB-RES-003-JUDGE-report.json). **Console:** [`data/TB-RES-003-JUDGE-run-console.txt`](../research/data/TB-RES-003-JUDGE-run-console.txt). **Ledger:** +4 linhas `REJECTED` (`study = TB-RES-003-JUDGE`). O N continua 87.

## Entrada

Coleta pública anônima, só BTCUSDT e ETHUSDT, na pasta separada `judge_tb_res003`: Spot 1h de 2024-07 a 2026-10 (56 arquivos), funding, velas do perpétuo e mark price de 2024-10 a 2026-10 (50 + 50 + 50 arquivos). Nenhum ausente e nenhum erro de formato depois da correção dos microssegundos. Nada de 2025–2026 foi para a pasta de pesquisa. Conjunto `fd49b2f4…`, 669 dias de decisão.

## Resultado (2025-01-01 a 2026-10-31, 10.000 USDT, custo base)

| Variante | Retorno a.a. | Adverso | Severo | Sharpe (validação) | Queda máx. | Liquid. | Corr. BTC / D4 | J1 | J2 | J3 | J4 | **J5** |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| btc always L1 | +2,05% | +1,95% | +1,76% | 10,4 (9,1) | 0,16% | 0 | −0,03 / −0,01 | ✓ | ✓ | ✓ | ✓ | **✗** |
| btc always L2 | +2,32% | +2,15% | +1,84% | 9,8 (8,8) | 0,17% | 0 | −0,03 / −0,01 | ✓ | ✓ | ✓ | ✓ | **✗** |
| btc+eth always L1 | +1,81% | +1,72% | +1,52% | 10,4 (8,9) | 0,17% | 0 | −0,05 / −0,06 | ✓ | ✓ | ✓ | ✓ | **✗** |
| btc+eth always L2 | +2,04% | +1,91% | +1,60% | 9,7 (8,8) | 0,18% | 0 | −0,04 / −0,06 | ✓ | ✓ | ✓ | ✓ | **✗** |

No mesmo período, o BTC comprar-e-manter caiu 17,1% e o D4 `sma50` BTC subiu 17,1%. Em 2025 o carry rendeu de 2,5% a 3,2%, e em 2026 (até outubro) de 0,8% a 1,1%.

**Decomposição (`btc always L1`):** funding recebido de 439 USDT e pago de 49; basis +2; taxas e slippage de 12; nenhuma liquidação. O retorno caiu porque **o prêmio encolheu**, não por custo, basis ou risco. Em 2020–2024 o funding líquido rendeu cerca de 14% a.a. sobre o nocional; aqui rendeu cerca de 4%.

## Leitura

- O mecanismo se comportou como o modelo previa: retorno quase só de funding, queda máxima de 0,2%, correlação zero com o BTC num período em que o BTC caiu. **O que falhou foi o tamanho do prêmio.** Com cerca de 2% a.a., ele fica abaixo da referência de caixa em dólar de 4% fixada no pré-registro, e o risco de contraparte (não modelado) não se paga.
- Isso confirma o H0 do pré-registro: o prêmio existe, mas não sobra o suficiente. A queda do funding depois de 2024 é compatível com mais capital fazendo a mesma operação (ETFs e fundos de basis). Essa é uma hipótese de explicação, não algo medido aqui.
- **Com 200 USDT:** `btc always L1` teve 100% das entradas recusadas (nocional de 100 USDT menos taxas, abaixo do mínimo de 100 do perpétuo BTCUSDT), e `btc+eth` teve 50% (a fatia BTC). Só `btc always L2` cabe nos mínimos, com +2,3% a.a.

## Decisão (D-048)

Pela regra fixada no protocolo antes dos dados, **a família C1 está arquivada**: nenhuma variante, filtro, janela ou limite novo sobre 2020–2026, e o juiz está gasto para ela. Uma hipótese nova de carry (por exemplo, com outra referência de caixa, ou com o rendimento do USDT parado somado ao funding) exigiria um pré-registro novo e entraria no N. O carry **não** entra no paper trading do TB-011, e a D-001 fica como está.

## Limites

Os do [resultado 2020–2024](TB-RES-003-FUNDING-CARRY-2020-2024-RESULT.md), mais: amostra de 22 meses; janela encurtada em um mês por falta de publicação (decisão do Owner, antes do cálculo); `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
