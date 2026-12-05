# TB-006-F — Pré-registro P4: momentum transversal semanal entre as moedas líquidas

**Estado: PRÉ-REGISTRO (DOCUMENTED).** Escrito em 2026-12-05, **antes** de coletar ou olhar qualquer preço ou volume para esta hipótese. Até este commit nenhum candle das moedas do universo foi baixado; a única consulta feita foi a **lista de nomes** de pastas do arquivo público (`data/spot/monthly/klines/`), usada só para fixar as listas de exclusão abaixo. Nenhum código desta família existe ainda.

**Aprovação de escopo:** Owner, 2026-12-05 ("aprovo"), sobre a candidata 1 do relatório [Estratégias públicas com evidência verificável](https://claude.ai/artifact/B87egu2Pb7RZhvVT1XrPDg). As regras abaixo passam a valer quando este PR for aprovado; depois disso só mudam com nova decisão e novo pré-registro, contando as tentativas extras.

## Hipótese

Entre as ~20 moedas Spot mais negociadas na Binance, as que mais subiram nas últimas semanas continuam, em média, a render mais na semana seguinte. A perna **só comprada** dessa carteira, sem alavancagem, com o motor de risco TB-007-A e custos realistas, tem Sharpe acima do BTC e acima de manter o próprio universo em pesos iguais.

**Por que é nova em relação ao que já foi rejeitado:** P1 (D-015) testou momentum **de série temporal** em um ativo por vez (BTC ou ETH). Aqui o sinal é **relativo entre ativos**, e a carteira tem várias moedas.

**Fontes (candidatas, não evidência nossa):** Liu, Tsyvinski e Wu, *Common Risk Factors in Cryptocurrency*, J. Finance 2022 (NBER w25882); survey *Cryptocurrency as an Investable Asset Class*, arXiv 2510.14435 (momentum de 2 semanas significativo após 2020); *Momentum and liquidity in cryptocurrencies*, arXiv 1904.00890 (o efeito aparece só nas líquidas). Os artigos são long-short e em outras amostras; o resultado deles não vale como prova aqui.

## Dados

- **Fonte:** arquivo público `data.binance.vision`, klines Spot **1d**, arquivos mensais, pela CLI de coleta (D-012), com `.CHECKSUM` por arquivo e recibo de custódia. Nenhuma API, chave ou conta.
- **Símbolos candidatos:** **todos** os pares `*USDT` presentes na listagem do arquivo no momento da coleta, **inclusive os já deslistados**. A lista coletada é congelada num manifesto com SHA-256 antes do estudo.
- **Período baixado:** de 2017-08 a **2024-12**. **Nenhum arquivo de 2025 é baixado** para esta família (holdout selado, D-014).
- **Volume:** coluna *quote asset volume* (volume em USDT) de cada candle diário.

### Exclusões fixadas antes dos dados

1. **Stablecoins, moedas fiduciárias e ativos lastreados em ouro** (base asset): `USDC`, `BUSD`, `TUSD`, `PAX`, `USDP`, `DAI`, `FDUSD`, `USDS`, `USDSB`, `UST`, `USTC`, `SUSD`, `USDE`, `USD1`, `RLUSD`, `XUSD`, `BFUSD`, `AEUR`, `EUR`, `EURI`, `GBP`, `AUD`, `BKRW`, `PAXG`, `XAUT`, e qualquer base cujo nome contenha `USD`.
2. **Tokens alavancados:** base terminada em `UP`, `DOWN`, `BULL` ou `BEAR` cujo radical é vazio ou é outro base asset listado contra USDT. Na listagem de 2026-12-05 isso dá 50 bases (`BTCUP`, `BTCDOWN`, `BULL`, `BEAR`, `ETHBULL`, … `YFIDOWN`). `JUP` e `SYRUP` **não** são excluídas (radicais `J` e `SYR` não são pares USDT).
3. Nada mais é excluído. Em particular, nenhuma moeda é tirada por ter caído, sido deslistada ou "ser golpe" depois.

### Épocas de listagem (tickers reaproveitados)

Um mesmo ticker pode voltar a ser usado por outro ativo (ex.: `LUNAUSDT` antes e depois de maio de 2022). Regra: **um buraco de 7 ou mais dias consecutivos sem candle encerra a época** do símbolo; o candle seguinte inicia uma época nova, com idade zero. Retornos, ATR e volume nunca atravessam épocas.

## Regras da estratégia

Todas as datas em UTC. "Domingo t" = candle diário de domingo, que fecha às 00:00 de segunda.

1. **Universo (no fechamento de cada domingo t).** Um símbolo é **elegível** se, na época atual: (a) tem pelo menos 90 candles diários até t; (b) os 30 candles que terminam em t estão todos presentes; (c) os F+1 fechamentos necessários ao sinal estão todos presentes. Os elegíveis são ordenados pela **média do volume em USDT dos 30 candles** que terminam em t (decrescente; empate por ordem alfabética do símbolo). O universo da semana são os **20 primeiros** (menos, se houver menos de 20 elegíveis).
2. **Sinal.** `R_F = fechamento(t) / fechamento(t − F dias) − 1`.
3. **Seleção.** Ordenar o universo por `R_F` (decrescente; empate por símbolo). Alvo da semana = os **K primeiros com `R_F > 0`**. Se nenhum tiver `R_F > 0`, a carteira fica toda em USDT.
4. **Execução.** Na **abertura de segunda** (próximo candle), primeiro as vendas, depois as compras:
   - vende inteira toda posição que não está no alvo;
   - **mantém sem reajuste** a posição que continua no alvo (não rebalanceia peso, para economizar custos);
   - para cada moeda nova no alvo, pede `quantidade = min(patrimônio/K, caixa disponível / nº de entradas novas) ÷ fechamento(t)`, na ordem do ranking. O pedido passa pelo motor de risco (abaixo), que só pode reduzir ou recusar.
5. **Entre rebalanceamentos** a estratégia não entra nem sai. Só o stop do motor de risco pode fechar uma posição no meio da semana; a moeda volta a poder entrar no rebalanceamento seguinte.
6. **Sem dado na abertura de execução** (deslistagem ou buraco): a posição é vendida ao **último fechamento disponível com 200 bps de custo extra**, além do custo do cenário. É uma penalidade conservadora; o arquivo não mostra o preço real de saída.

### Grade fixa (N = 6)

| variant_id | F (dias) | K |
| --- | --- | --- |
| `xsmom_f7_k3` | 7 | 3 |
| `xsmom_f7_k5` | 7 | 5 |
| `xsmom_f14_k3` | 14 | 3 |
| `xsmom_f14_k5` | 14 | 5 |
| `xsmom_f28_k3` | 28 | 3 |
| `xsmom_f28_k5` | 28 | 5 |

Família `xs_momentum`. Rebalanceamento sempre semanal. Nenhum outro valor de F, K, tamanho de universo (20), janela de volume (30), idade mínima (90) ou dia de rebalanceamento será testado sem novo pré-registro.

## Motor de risco (TB-007-A, sem mudança de parâmetro)

`RiskPolicy()` padrão: 2% de risco por operação com stop em 2×ATR(20) de Wilder do próprio símbolo, trava mensal de 6% da carteira, −20% de tamanho a cada −10% de drawdown, grupo BTCUSDT+ETHUSDT ≤ 50% do patrimônio, sem piramidação. O stop é verificado em cada fechamento diário e executado na abertura seguinte.

- **Mínimos declarados** (iguais para todos os pares, não lidos da Binance): notional mínimo **10 USDT**, passo de quantidade `0.00000001`, quantidade mínima 0. Abaixo do mínimo, a compra é recusada.
- O motor recebe a carteira inteira (`AccountSnapshot` com todas as posições), então a trava mensal e o drawdown são da carteira, não por moeda.
- Toda decisão do motor vai para a trilha de auditoria SHA-256.

Com 2% e stops de altcoins típicos, o motor vai **reduzir** boa parte das compras abaixo de 1/K. Isso é intencional: o teste é da estratégia como a plataforma a operaria, não da carteira teórica dos artigos.

## Simulação e custos

- **Caixa virtual:** 200 USDT por segmento, carteira vazia no início de cada segmento.
- **Segmentos:** 13 semanas (91 dias), começando numa segunda. O fim exclusivo do estudo é **2024-12-30 00:00** (última segunda cuja semana termina antes de 2025). Os segmentos são contados de trás para frente a partir desse fim. O início mínimo é a primeira segunda, a partir de 2018-01-01, em que **20 ou mais símbolos são elegíveis**; isso depende só de datas de listagem e presença de candles, não de retornos. Sobras mais antigas que um segmento inteiro são descartadas.
- **Marcação:** patrimônio marcado em cada fechamento diário (posições abertas pelo fechamento, sem custo de liquidação no fim do segmento, como nos estudos anteriores). Retornos diários concatenados entre segmentos.
- **Custos:** base 10 bps de taxa + 5 bps de slippage por lado; estresse **adverso** 20+15 e **severo** 40+35. Preenchimento na abertura, sem ordem dentro da barra.

## Referências de comparação

- **BTC comprar-e-manter**: 100% em BTCUSDT na primeira abertura de cada segmento, mesmos custos.
- **Universo em pesos iguais**: todas as moedas do universo da semana, 1/n cada, rebalanceado toda semana na mesma abertura, mesmos custos, **sem** motor de risco. É o controle direto: mostra se escolher as vencedoras adiciona algo além de estar comprado em altcoins líquidas.

## Critérios de aceite (D-014, adaptados à carteira)

Uma variante só fica `PENDING_SEALED_HOLDOUT` se passar em **todos** os critérios computáveis; qualquer falha a rejeita.

| # | Critério |
| --- | --- |
| 1 | Nenhum dado de 2025 usado |
| 2 | Parâmetros fixos, sem reotimização por segmento |
| 3 | Soma dos resultados dos segmentos > 0 com custo base **e** com estresse adverso |
| 4 | Sharpe diário > Sharpe do BTC comprar-e-manter **e** > Sharpe do universo em pesos iguais |
| 5 | Deflated Sharpe ≥ 0,95 com **N = 28** (22 do ledger + 6 desta grade) |
| 6 | PBO (CSCV, 16 blocos) < 0,25 entre as 6 variantes |
| 7 | Positiva em pelo menos 2 de 3 regimes (alta 2020–2021, baixa 2022, lateral 2019 e 2023; ano do meio do segmento) |
| 8 | Pelo menos 30 compras executadas fora da amostra |
| 9 | Vizinhança: todas as 6 variantes com soma > 0 no custo base |
| 10 | Holdout 2025: avaliado **uma única vez**, só se alguma variante passar de 1 a 9, e só com nova autorização do Owner |

Também serão reportados, sem virar critério: drawdown máximo por segmento, giro (turnover), número de compras reduzidas ou recusadas pelo motor e por qual motivo, e quantas vezes a regra de saída sem dado (item 6) foi usada.

## Contagem de tentativas

Ledger atual: N = 22 (D-017). Esta grade acrescenta **6**, totalizando **N = 28**. Toda execução sobre dados reais grava no ledger `docs/research/ledger/TB-RESEARCH-TRIALS.jsonl`, inclusive rejeitadas. Rodar a grade com outra lista de símbolos, outro período ou outro custo **não** cria variante nova, mas tem de ser declarado no relatório.

## O que fica fora

- Perna vendida, alavancagem, margem e futuros (D-001).
- Rebalanceamento diário, pesos por volatilidade, filtro de mercado (ex.: só comprar com BTC acima da média) e universo diferente de 20: cada um seria hipótese nova.
- Hipóteses 2 (tendência multi-moeda) e 3 (sazonalidade intradiária) do relatório: não fazem parte deste pré-registro.

## Limites conhecidos antes de rodar

- `ARCHIVE_COMPLETENESS_UNVERIFIED`: não há como provar que o arquivo da Binance guarda **todos** os pares que já existiram; pares ausentes viram viés de sobrevivência residual.
- `UNVERIFIED_SIDECAR_ORIGIN` e `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`, como nos estudos anteriores.
- `DECLARED_SYMBOL_RULES_NOT_HISTORICAL`: mínimos e passos de lote eram diferentes por par e ao longo do tempo.
- `DELISTING_EXIT_PENALTY_ASSUMED`: a saída de moeda deslistada usa uma penalidade fixa, não o preço real.
- `SEGMENTS_RESET_CASH_NOT_COMPOUNDED`, `IDEALIZED_NEXT_OPEN_FILLS`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
