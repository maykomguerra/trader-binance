# TB-006-E — Pré-registro das estratégias dos livros (P2b e P3)

**Estado: PRÉ-REGISTRO (DOCUMENTED), depois implementado sem mudança de regra ([TB-006-E](../implementation/TB-006-E-BOOK-STRATEGIES.md)).** Escrito em 2026-12-05, **antes** de qualquer execução destas regras sobre dados reais. Nenhum dado de ETHBTC foi coletado até este commit. Aprovação de escopo: Owner, 2026-12-05 ("pode seguir" para incluir as estratégias dos livros na próxima rodada).

**Origem:** fichas F-01 a F-12 de `FICHAS-ESTRATEGIAS.md`, produzidas a partir da biblioteca de livros do Owner. São resumos, sem cópia de texto. As fichas são candidatas e **não** são evidência: os resultados dos autores (forex, futuros, ações) não valem para cripto.

## Restrições do motor que moldam as regras

- **Um tempo gráfico por estudo, diário.** O Triple Screen usa a "tela semanal" aproximada por EMA de 5 × 13 = 65 dias, seguindo o fator 5× do próprio Elder. Os 4h ficam fora: 2018–2024 em 4h passa do limite de 10.000 slots.
- **Decisão no fechamento, execução na próxima abertura.** Não há ordem stop nem limite dentro da barra. "Compra no toque" vira sinal no fechamento da barra que tocou. "Stop" vira saída quando o **fechamento** passa do nível, executada na abertura seguinte.
- **Sem estado de entrada.** O contrato não informa preço nem data de entrada, então alvos em R (1R/2R/3R), SafeZone, Chandelier e saída por tempo (F-11) **ficam fora**. Eles dependem de ampliar o contrato (proposta futura). Todos os alvos abaixo são níveis de indicador.
- **Spot comprado/caixa.**

## P2b — reversão em tendência (pares USDT; 5 variantes)

| ID | Ficha / fonte | Entrada (no fechamento t) | Saída (no fechamento t) |
| --- | --- | --- | --- |
| `carter_bb50_rsi3` | F-04, Carter, *20 Forex Trading Strategies*, Sistema #8 | Em t−1: fechamento < banda inferior BB(50, 2σ) **e** RSI(3) < 20. Em t: fechamento > banda inferior BB(50, 2σ) **e** RSI(3) > 20 | Fechamento ≥ SMA 50 (alvo) **ou** fechamento < banda inferior BB(50, 3σ) (stop) |
| `singh_bb12_bouncer` | F-03, Singh, *17 Proven Currency Trading Strategies*, Estratégia 8 | Algum fechamento ≥ banda superior BB(12, 2σ) nas 10 barras anteriores a t, **e** em t a mínima ≤ SMA 12 ≤ máxima (toque da média) | Fechamento ≥ banda superior BB(12, 2σ) (substitui os alvos em R) **ou** fechamento < banda inferior BB(12, 4σ) (stop) |
| `carter_bb20_slope` | F-05, Carter, Sistema #4 | SMA 20(t) > SMA 20(t−5) **e** fechamento(t−1) > SMA 20(t−1) **e** mínima(t) ≤ SMA 20(t) | Fechamento ≥ banda superior BB(20, 2σ) **ou** fechamento < banda inferior BB(20, 2σ) |
| `elder_ray` | F-02, Elder, *Come Into My Trading Room* | EMA 13(t) > EMA 13(t−1) **e** Bear Power(t−1) < 0 **e** Bear Power(t) > Bear Power(t−1), com Bear Power = mínima − EMA 13 | EMA 13(t) ≤ EMA 13(t−1) (tendência parou de subir) |
| `elder_triple_screen_d` | F-01, Elder, *The New Trading for a Living*, cap. 39 | Tela 1: EMA 65(t) > EMA 65(t−1). Tela 2: EMA 2 do Force Index (Δfechamento × volume) < 0 **e** mínima(t) > menor mínima das 20 barras anteriores | Tela 1 vira: EMA 65(t) ≤ EMA 65(t−1) |

- Bandas BB(n, kσ) = SMA n ± k × desvio padrão populacional dos últimos n fechamentos, incluindo a barra t.
- RSI de Wilder; EMAs semeadas por SMA sobre o prefixo admitido (mesmo contrato da TB-003).
- **F-06 (Morris) fica fora**: a seleção de padrões de candle multiplicaria as tentativas, e a ficha não define saída. **F-12 (Impulse)** fica como filtro futuro, sem contar como variante.

## P3 — rotação ETH/BTC (par ETHBTC; 1 variante)

| ID | Ficha / fonte | Regra |
| --- | --- | --- |
| `didi_ethbtc_3_8_20` | F-10, Didi Aguiar, "Indexação" | No par **ETHBTC** (base ETH, cotação BTC): manter ETH quando SMA 3 > SMA 8 > SMA 20; caso contrário, voltar para BTC |

- Comprado em ETHBTC = carteira em ETH; caixa = carteira em BTC. Os resultados são medidos **em BTC**, e o benchmark é manter ETH contra manter BTC.
- Caixa virtual: **0,003 BTC** por segmento (cerca de US$ 200 na ordem de grandeza do capital planejado). Os retornos não dependem da escala.
- A variante "USDT quando os dois estão fracos" fica fora: exige carteira com dois ativos e três estados.

## Contagem para múltiplos testes

Antes: 12 variantes no ledger (3 EMA/SMA, 9 P1) + 4 P2a (D-016) = 16. Este pré-registro acrescenta **6** (5 P2b + 1 P3), totalizando **N = 22**. Toda execução real grava no ledger, inclusive as rejeitadas.

## Plano de avaliação

O plano é o mesmo da D-014: diário, 2018-01 a 2024-12, 365 barras de aquecimento, segmentos de 90 dias, custos de 10+5 bps e estresses de 20+15 e 40+35 bps. 2025 continua selado.

- **P2a + P2b** (9 variantes, porque o estudo roda todas as famílias ativas): BTCUSDT e ETHUSDT, com os bundles já coletados. O PBO é calculado sobre as 9.
- **P3**: ETHBTC 1d, 2018-01 a 2024-12, a coletar. Com uma variante só, o PBO não se aplica (critério 6 `NOT_EVALUATED`), e o Deflated Sharpe usa N = 22.

## Fora deste pré-registro (para não inflar tentativas)

F-07, F-08 e F-09 são família P1 já arquivada (D-015). A exceção citada nas fichas, Bollinger Breakout long-only, só entra como hipótese nova numa decisão separada. F-11 (saídas com estado de entrada) depende de mudança de contrato.
