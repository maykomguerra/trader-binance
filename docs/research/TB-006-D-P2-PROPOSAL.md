# TB-006-D — Proposta P2: reversão à média (não implementada)

**Estado: APROVADA pelo Owner em 2026-12-05 (D-016) e IMPLEMENTADA** (ver [TB-006-D](../implementation/TB-006-D-P2A-MEAN-REVERSION.md)). D-015 (arquivar P1) também aprovada.

## Por que P2 agora

As regras de tendência P1 foram rejeitadas em 2018–2024 (TB-006-C). Reversão à média é a hipótese oposta: comprar quedas curtas dentro de uma tendência de alta e vender na volta à média. Ela é pouco correlacionada com P1. Se funcionar, não seria a mesma vantagem testada de novo.

## Recomendação: P2a só com reversão à média, 4 variantes em barras diárias

| Variante | Regra (comprado/caixa, decisão no fechamento, fill na próxima abertura) | Fonte |
| --- | --- | --- |
| `rsi2_10_sma200` | Compra se RSI(2) < 10 **e** fechamento > SMA 200; sai quando RSI(2) > 70 | Connors e Alvarez (2009) |
| `rsi2_5_sma200` | Igual, com entrada em RSI(2) < 5 | Connors e Alvarez (2009) |
| `boll20_2_sma200` | Compra se o fechamento < média de 20 − 2 desvios **e** fechamento > SMA 200; sai ao voltar à média de 20 | Bollinger (2001); Chan (2013) |
| `boll20_2` | Igual, sem o filtro SMA 200 (controle) | Bollinger (2001) |

- Usa o mesmo motor, os mesmos dados (BTC e ETH 1d, 2018–2024 já coletados), o mesmo plano D-014 e os mesmos 10 critérios. 2025 continua selado.
- Indicadores: RSI de Wilder, SMA e desvio padrão do preço. RSI e SMA já existem; o desvio padrão do preço é um acréscimo pequeno.
- N para o Deflated Sharpe passa de 12 para **16**.

## Ficam fora por enquanto, com o motivo

- **Rompimento de volatilidade (Williams/Crabel):** a regra entra *durante* o dia quando o preço passa da abertura + k × amplitude. O simulador só executa na próxima abertura. Testar com sinal no fechamento seria outra regra, com outro resultado. Isso exige primeiro um modelo de ordem stop dentro da barra (TB-005-B ampliado) ou dados de 1h.
- **Barras de 4h:** 2018–2024 em 4h dá cerca de 15.300 candles, acima do limite atual de 10.000 slots do replay. Exige aumentar o limite ou reduzir o período.
- **Momentum entre ativos (P3):** exige coletar e alinhar 10 a 20 pares e tratar viés de sobrevivência.

## Riscos conhecidos

- Reversão à média opera mais vezes que tendência. O custo de 10+5 bps por lado pesa mais, e os estresses de 20+15 e 40+35 bps tendem a reprovar.
- Com poucas operações por segmento (RSI(2) < 5 é raro), o critério 8 (≥ 30 fills) pode reprovar.
- Em mercado de baixa longo (2018, 2022), o filtro SMA 200 deixa a estratégia em caixa quase todo o tempo. Isso é esperado.

## Decisões pedidas

1. Aprovar P2a com as 4 variantes acima, fixadas agora (antes de olhar os dados).
2. Aprovar deixar o rompimento de volatilidade para depois de um modelo de ordem stop.
3. Arquivar as famílias P1 como candidatas (proposta D-015).
