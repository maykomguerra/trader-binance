# TB-RES-003 — Carry de funding (família C1), 2020–2024

**Estado: EXECUTADO EM RUNTIME OFFLINE NA MÁQUINA DO OWNER (2026-12-06/07), rodada única.** Resultado **positivo nos portões para 4 de 12 variantes**: `ALWAYS` em `BTC` e em `BTC+ETH`, com `L = 1` e `L = 2`. **Isso não é autorização operacional nem validação de estratégia.** O perpétuo entrou só como dado histórico; a D-001 (só Spot, sem futuros, margem ou alavancagem) não mudou. O juiz 2025–2026 continua selado (D-036), e usá-lo é decisão do Owner.

**Regras:** [pré-registro TB-RES-003](../research/TB-RES-003-FUNDING-CARRY-PREREGISTRATION.md) (D-039), sem mudança de parâmetro, janela, custo ou portão. **Código:** `develop@f41103a` (PR #70, mergeado antes da rodada), `research/tb_res003/carry.py` e `research/run_tb_res003.py`; 40 testes OK na máquina do Owner antes da rodada. **Relatório:** [`data/TB-RES-003-report.json`](../research/data/TB-RES-003-report.json); no Windows o arquivo tem SHA-256 `6b17a71a…4095`, e no Git, depois da normalização de fim de linha, `a9288c25…5b72`. **Console:** [`data/TB-RES-003-run-console.txt`](../research/data/TB-RES-003-run-console.txt). **Ledger:** +12 linhas (4 `PASSED_GATES`, 8 `REJECTED`), N = 87.

## Entrada

- **C1-0, inventário do funding:** 252 símbolos, 3.025 arquivos e 291.407 registros, todos verificados de novo pelo checksum e pelo leitor estrito. Intervalos: 8 h em 245.322 registros, 4 h em 45.803 e 2 h em 282. Nenhum arquivo ≥ 2025 ([lista](../research/data/TB-RES-003-carry-symbol-months.json)).
- **C1-1, coleta pública anônima** pelo `data.binance.vision`, com os mesmos 3.025 símbolo-mês: velas 1h do perpétuo e mark price 1h, **3.025 + 3.025 `DOWNLOADED_VERIFIED`**, zero ausentes e zero erros de formato.
- **Aquecimento de 2019 não existe na fonte pública.** Para os 11 símbolos com funding em 2020-01, funding, velas e mark price de 2019-09 a 2019-12 deram 404 nos 44 arquivos de cada tipo. Pela regra de elegibilidade da seção 2, que exige 30 dias de funding e de velas do perpétuo, as primeiras posições abrem só no fim de janeiro de 2020. Até lá o capital fica em USDT, e esse período conta na medida. Não houve imputação nem mudança de regra.
- Painel: 252 símbolos, 46.776 horas, 1.827 dias de decisão, conjunto `96e1575c…`. Python 3.14.7, numpy 2.5.3, 6.375 s de execução, quase tudo nos 6.000 sorteios do nulo.

## Reprodução do D4 (série de comparação)

D4 `btc_sma50_novol` reproduzido exatamente: Sharpe 1,5218 e queda 58,47%, diferença zero para o arquivado. Serve só para a correlação do portão 5.

## Resultado (2020-01-01 a 2024-12-31, 10.000 USDT virtuais, custo base)

| Variante | Retorno a.a. | Sharpe | Queda máx. | Pior 30 d | 2022 | Adverso a.a. | Severo a.a. | Liquid. | DSR (N 87) | Veredito |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **btc always L1** | **+7,9%** | 9,1 | 0,6% | −0,5% | +1,4% | +7,8% | +7,5% | 0 | **0,997** | **PASSA** |
| **btc always L2** | **+9,2%** | 8,8 | 0,8% | −0,7% | +1,4% | +9,0% | +8,8% | 0 | **0,954** | **PASSA** |
| btc gated L1 | +7,1% | 8,2 | 0,5% | −0,3% | −0,2% | +6,3% | +4,8% | 0 | 0,459 | reprovada (3, 8) |
| btc gated L2 | +9,0% | 8,1 | 0,6% | −0,4% | −0,2% | +8,0% | +6,0% | 0 | 0,370 | reprovada (3, 8) |
| **btc+eth always L1** | **+8,4%** | 8,9 | 0,4% | −0,3% | +0,8% | +8,3% | +8,0% | 0 | **0,984** | **PASSA** |
| **btc+eth always L2** | **+9,9%** | 8,8 | 0,5% | −0,4% | +0,9% | +9,8% | +9,4% | 0 | **0,965** | **PASSA** |
| btc+eth gated L1 | +8,3% | 8,8 | 0,4% | −0,3% | −0,1% | +7,6% | +6,1% | 0 | 0,945 | reprovada (3, 8) |
| btc+eth gated L2 | +10,2% | 8,7 | 0,5% | −0,4% | −0,1% | +9,2% | +7,3% | 0 | 0,907 | reprovada (3, 8) |
| top10 always L1 | +5,6% | 2,5 | 5,5% | −2,0% | −2,2% | +4,1% | +1,4% | 2 | 0,000 | reprovada (2, 3) |
| top10 always L2 | +1,9% | 0,5 | 20,1% | −14,7% | −2,9% | −0,4% | −4,0% | 29 | 0,000 | reprovada (1, 2, 3, 7) |
| top10 gated L1 | +7,3% | 4,8 | 1,7% | −1,5% | −0,4% | +5,4% | +1,5% | 2 | 0,000 | reprovada (2, 3) |
| top10 gated L2 | +4,5% | 1,3 | 15,7% | −14,7% | −0,5% | +1,9% | −3,3% | 26 | 0,000 | reprovada (2, 3, 7, 8) |

BTC comprar-e-manter no mesmo período: +1.200%. **PBO = 0,237** (< 0,25, perto do limite). Com o N de 85 do pré-registro, os DSR mudam no máximo 0,03 e nenhum veredito muda.

**Portões das 4 aprovadas:**

1. Retorno de 7,9% a 9,9% a.a., acima de 4% no custo base, e positivo no adverso e no severo.
2. Queda máxima ≤ 0,8%, pior janela de 30 dias ≥ −0,7% e nenhuma liquidação simulada.
3. DSR de 0,954 a 0,997.
4. PBO de 0,237.
5. Correlação diária com o BTC entre −0,10 e −0,12 no período e entre −0,17 e −0,25 em 2022; com o D4, entre −0,05 e −0,08 no período e entre −0,08 e −0,09 em 2022.
6. Amplitude: em `BTC`, a mesma regra em ETH rende +53% a +66% no total; em `BTC+ETH`, sem o ETH (maior contribuição), rende +23% a +28%.
7. Positivas nas duas metades, e o pior ano foi 2022, entre +0,8% e +1,4%.
8. Não se aplica às `ALWAYS`.

**Filtro `GATED`:** venceu o nulo de tempo aleatório (p = 0,001 em BTC e BTC+ETH; 0,006 em top10 L1), mas **perdeu para a `ALWAYS` em Sharpe** em BTC e BTC+ETH. Pela regra do portão 8, **o filtro é descartado** nesses universos. Ele ficou fora do mercado em 2022, porém pagou mais custo de entrada e saída do que economizou em funding negativo.

**TOP10:** as altcoins trouxeram funding negativo maior (1.256 USDT pagos contra 231 em BTC), basis instável e, com `L = 2`, 26 a 29 liquidações. 2023 foi o pior ano, com −16,5% na `always L2`. A amplitude além de BTC/ETH **não** funcionou.

## Decomposição (USDT, 10.000 iniciais, custo base)

| Variante | Funding recebido | Funding pago | Basis e resíduo | Taxas + slippage | Liquidação | Resultado |
| --- | --- | --- | --- | --- | --- | --- |
| btc always L1 | 4.896 | 231 | −4 | 48 | 0 | **+4.614** |
| btc+eth always L1 | 5.243 | 204 | −8 | 59 | 0 | **+4.973** |
| btc+eth always L2 | 6.403 | 257 | −10 | 70 | 0 | **+6.067** |
| top10 always L2 | 5.801 | 1.513 | −1.918 | 821 | 549 | +1.001 |

**Teto de funding bruto** (soma das taxas sobre o nocional, sem custo nem basis): BTC 14,0% a.a., BTC+ETH 15,5% a.a. e TOP10 11,0% a.a. sobre o nocional. Com a divisão do capital, o teto fica em 7,0%/9,3% (BTC, L1/L2) e 7,8%/10,4% (BTC+ETH). O retorno das `always` ficou **perto do teto**, porque elas entram uma vez e carregam por 5 anos, com custo total de 0,5% do capital. Em BTC L1, o retorno passou um pouco do teto (7,9% contra 7,0%). Isso é efeito da regra do pré-registro: em alta, o nocional em USDT cresce até o reequilíbrio a 50% (seção 4), e o funding de 2020–2021 era alto justamente na alta.

## Auditoria do resultado (por que o Sharpe ~9 é coerente, e o que ele não prova)

O Sharpe perto de 9 chamou atenção e foi conferido antes desta proposta:

- **Fonte do retorno:** 101% do resultado das `always` BTC/BTC+ETH vem do funding líquido. Basis, taxas e slippage somados ficam abaixo de 1,5% do resultado. Um retorno quase todo em pagamentos pequenos e diários, com a direção do preço neutralizada, tem volatilidade diária baixa por construção. Daí o Sharpe alto. Não é um ganho de preço escondido.
- **Conferência cruzada:** o funding creditado (simulador hora a hora) bate com o teto calculado por outro caminho (soma diária das taxas do arquivo), e a diferença se explica pelo nocional variável descrito acima. A ordem de grandeza (BTC 14% a.a. no nocional, 2020–2024) é compatível com o prêmio descrito no [BIS WP 1087](https://www.bis.org/publ/work1087.htm).
- **Causalidade:** a decisão usa funding com `calc_time < t` e velas fechadas antes de *t*. O funding da hora de entrada e o da hora de saída nunca é recebido. O teste sintético de causalidade (dados futuros alterados não mudam decisões nem patrimônio anteriores) passou.
- **Custos:** com o cenário severo (40 + 35 bps no Spot e 20 + 35 no perpétuo), as `always` ainda rendem de 7,5% a 9,4% a.a., porque giram quase nada: 1 a 2 entradas e de 4 a 18 reequilíbrios em 5 anos.

**O que este resultado NÃO cobre (riscos reais fora do modelo):**

1. **Contraparte e corretora** (`NO_EXCHANGE_COUNTERPARTY_RISK_MODELLED`): a garantia fica na carteira de futuros. Falência, congelamento de saque ou mudança de regra da corretora (o caso FTX em 2022) podem levar a garantia inteira. Esse é o principal risco do carry e não aparece em nenhuma linha acima.
2. **Disponibilidade:** futuros USD-M para conta brasileira não foram verificados. Operar exigiria mudar a D-001.
3. **Dados ausentes:** 192 horas de mark price ausentes em BTC (240 em BTC+ETH) não foram checadas para liquidação, e 24 a 30 pagamentos de funding usaram a abertura do perpétuo no lugar do mark price. Com `L = 1`, a liquidação exigiria uma alta de cerca de 33% dentro de uma hora, a partir do pior ponto antes do reequilíbrio. Isso nunca ocorreu nos dados presentes, mas a lacuna é declarada.
4. **Margem de manutenção fixa em 1%**, sem níveis; preço de negociação em vez de bid/ask; nenhuma ordem dentro da hora.
5. **Funding futuro ≠ passado:** de 2022 a 2023, o carry rendeu de +0,8% a +2,7% ao ano. O prêmio depende da demanda por alavancagem e pode encolher com ETFs e com mais capital fazendo a mesma operação.
6. **TOP10 com dados de deslistagem:** 977 saídas ficaram adiadas por falta de preço de abertura (símbolos sem velas). Isso só afeta variantes já reprovadas.

## Execução com 200 USDT (relatada à parte; não aprova nem reprova)

Conforme a seção 5, a rodada usou a melhor e a pior variante por retorno base:

- **Melhor (`btc+eth gated L2`):** 55,6% das entradas foram recusadas pelo mínimo do perpétuo (100 USDT em BTCUSDT; ETH a 20 USDT passa). O retorno caiu para +5,8% a.a. **Inviável em 200 USDT** (> 20% de recusas).
- **Pior (`top10 always L2`):** 2,7% de recusas, +0,6% a.a.
- **Aprovadas (não rodadas a 200 USDT, aritmética):** em `btc always L1`, o nocional do perpétuo é 200/2 = 100 USDT menos as taxas. Fica abaixo do mínimo de 100 e seria recusado. Em `L2`, o nocional é 133 USDT e passa. Em `btc+eth`, a fatia BTC tem 100 USDT e o mesmo limite. Na prática, **com 200 USDT só `btc always L2` caberia nos mínimos declarados**, com uma posição única de cerca de 133 USDT.

## Decisão (D-046)

**Owner, 2026-12-07:** escolheu "Abrir o juiz uma vez" no cartão de decisão. Critérios no [protocolo do juiz](../research/TB-RES-003-JUDGE-PROTOCOL.md), escritos antes dos dados. Proposta original:

1. **Registrar** a família C1 como **primeira evidência offline aprovada nos portões do programa** (4 variantes `ALWAYS` em BTC e BTC+ETH; `GATED` e `TOP10` arquivadas sem ajuste). `PASSED_GATES` não é autorização.
2. **Próximo passo recomendado:** juiz 2025–2026 **uma única vez**, nas 4 variantes como estão, com coleta pública de funding, velas e mark price de 2025–2026. Abrir o juiz é decisão exclusiva do Owner (D-036). Se o juiz confirmar, aí sim faz sentido: (a) colocar o carry como segunda fonte no paper trading offline do TB-011; e (b) avaliar, em decisão separada, a mudança da D-001, a disponibilidade de futuros para conta no Brasil e um motor de risco de margem e de contraparte.
3. Nenhuma variante, filtro, universo ou limite novo sobre 2020–2024.

## Limites

`PUBLIC_ARCHIVE_ONLY`, `ASSUMED_AT_TIMESTAMP_NOT_OBSERVED`, `TRADE_PRICE_NOT_BID_ASK`, `DECLARED_COSTS_NOT_MEASURED`, `DECLARED_MAINTENANCE_MARGIN_NOT_TIERED`, `NO_INTRAHOUR_PATH`, `NO_EXCHANGE_COUNTERPARTY_RISK_MODELLED`, `NO_PERP_WARMUP_2019_UPSTREAM`, `MARK_PRICE_GAPS_NOT_CHECKED_FOR_LIQUIDATION`, `PERPETUAL_OUTSIDE_D001`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
