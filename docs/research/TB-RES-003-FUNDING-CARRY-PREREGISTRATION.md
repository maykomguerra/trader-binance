# TB-RES-003 — Pré-registro: estudo offline de carry de funding (família C1)

**Estado: DOCUMENTED. Pré-registro escrito em 2026-12-06, ANTES de qualquer cálculo de carry.** Nenhuma taxa de funding, preço de perpétuo ou retorno de carry foi lido ou calculado para escrever este documento; só foram listados os nomes das pastas de dados na máquina do Owner. Pesquisa independente, por direção do Owner sobre o [TB-RES-002](TB-RES-002-CONSISTENCIA-NO-MERCADO.md); **não muda a frente única (TB-011)**.

**O que este documento NÃO é:** não é decisão de operar carry, não amplia a D-001 (só Spot, sem futuros, margem ou alavancagem), não autoriza conexão à Binance, credenciais, ordens, capital, Testnet/Demo nem abertura do juiz 2025–2026 (selado, D-036). O estudo usa **somente arquivos históricos públicos já baixados ou a baixar anonimamente** (D-012/D-025), offline. Operar carry exigiria, no mínimo, decisão expressa do Owner mudando a D-001, verificação de disponibilidade de futuros USD-M para conta brasileira e um motor de risco próprio para margem.

## 1. Hipótese e justificativa econômica

**Mecanismo.** No perpétuo USD-M, quando há mais demanda por posição comprada alavancada do que vendida, o preço do perpétuo fica acima do spot e os comprados pagam funding aos vendidos a cada intervalo (em geral 8 h). Uma posição **comprada no Spot e vendida no perpétuo na mesma quantidade** não tem direção de preço: ganha o funding recebido e perde/ganha a variação do basis (perpétuo − spot), menos custos. É um prêmio por fornecer alavancagem a quem a quer, não um padrão de gráfico ([BIS WP 1087](https://www.bis.org/publ/work1087.htm), citado no TB-RES-002).

**H1 (o que precisaria ser verdade para a família passar):** em 2020–2024, depois de taxas, slippage, basis, funding negativo, reequilíbrio de margem e liquidações simuladas, a carteira de carry tem retorno líquido acima de um mínimo de caixa, risco de queda pequeno, e **baixa correlação com o BTC e com o D4**, sendo assim uma fonte de retorno diferente das já testadas.

**H0 (resultado válido e esperado como possível):** o prêmio bruto existe, mas não sobra o suficiente depois dos custos, do capital parado como margem, dos períodos de funding negativo (2022) e das caudas (liquidação, basis abrindo em pânico); ou ele só existe em poucas moedas/períodos. Então a família é arquivada como as anteriores.

**Retorno histórico positivo não basta.** Os portões da seção 8 exigem custos adversos, queda pequena, zero liquidação, estabilidade nas duas metades, correlação baixa e Deflated Sharpe com o N do programa.

## 2. Universo (ponto-no-tempo)

Elegível na data de decisão *t* um símbolo `XUSDT` que tenha, **com dados disponíveis antes de *t***: (a) par Spot `XUSDT` com velas 1h nos últimos 30 dias; (b) perpétuo USD-M `XUSDT` com pelo menos 30 dias de funding e velas; (c) sem buraco de velas > 6 h em nenhum dos dois nas últimas 24 h. Ranking pelo volume em USDT do Spot nos 30 dias anteriores. Deslistados entram enquanto existiram (o universo de 322 símbolos do TB-010-A já os inclui).

Três universos fixos (fator `U` da grade):

- `BTC`: só BTCUSDT.
- `BTC+ETH`: BTCUSDT e ETHUSDT em fatias iguais.
- `TOP10`: as 10 primeiras do ranking, reavaliadas toda segunda-feira 00:00 UTC, fatias iguais.

## 3. Dados

| Conjunto | Onde está | Estado |
| --- | --- | --- |
| Spot 1h, 322 símbolos, 2019–2024 | `C:\TraderBinanceData\tb010\spot_1h` (TB-010-A) | coletado; usado em D1/D1b/D2 |
| Funding USD-M (`fundingRate` mensal), 2019–2024 | `C:\TraderBinanceData\tb010\um_funding` (pastas por símbolo, BTCUSDT a ZRXUSDT) | coletado: 3.025 arquivos, 291.407 registros (conjunto `af34de6f…`, [resultado D1](../validation/TB-010-C-D1-RIDGE-XS-2019-2024-RESULT.md)) |
| **Velas 1h do perpétuo** (`futures/um/monthly/klines`) | — | **falta**; necessário para basis e P&L da perna vendida |
| **Mark price 1h do perpétuo** (`futures/um/monthly/markPriceKlines`) | — | **falta**; necessário para liquidação e valor do funding |

Os dois conjuntos que faltam são arquivos públicos do mesmo `data.binance.vision`, baixados anonimamente pela mesma via da D-012/D-025 (que já cobre os prefixos de futuros só para leitura de arquivos). Nenhum arquivo com data ≥ 2025-01-01 é baixado ou lido. Sem esses dois conjuntos o estudo **não roda**: medir carry só com a soma do funding ignora basis e liquidação e seria exatamente o "retorno histórico positivo" que não basta.

**Pontos-no-tempo:** funding vale no instante `fundingTime` e só entra em decisões posteriores; vela 1h fica disponível no fechamento. O intervalo de funding **não é assumido** como 8 h: cada registro é somado no seu próprio horário (vários símbolos passaram a 4 h em 2023–2024).

**Período:** aquecimento de 2019-09 (primeiros perpétuos) a 2019-12; **medida de 2020-01-01 a 2024-12-31**, igual ao D4, para permitir a correlação. Um símbolo-mês sem velas do perpétuo ou sem mark price fica **fora** (não se imputa); a cobertura excluída é relatada.

## 4. Regras (fixas, nada ajustado aos dados)

- **Posição por símbolo:** comprado `q` no Spot e vendido `q` no perpétuo, mesma quantidade de moeda.
- **Divisão do capital da fatia `C`:** perna Spot = `C · L/(L+1)`; garantia em USDT na carteira de futuros = `C/(L+1)`; nocional do perpétuo = perna Spot. Assim `L` é a alavancagem só da perna vendida; a posição combinada não tem direção.
- **Decisão diária às 00:00 UTC** com dados disponíveis antes; execução das duas pernas na abertura da vela 1h seguinte (mesmo instante para Spot e perpétuo).
- **Regra de entrada `E`:**
  - `ALWAYS`: carrega sempre que o símbolo é elegível.
  - `GATED`: entra se a média dos registros de funding dos últimos 7 dias, anualizada, for ≥ 10% a.a.; sai se ficar < 0. Entre os dois limites mantém o estado anterior.
- **Funding:** em cada registro com a posição aberta, a perna vendida recebe `q × mark price no fundingTime × taxa` (paga se a taxa for negativa). Sem mark price naquele instante, usa a abertura da vela do perpétuo e marca a ocorrência.
- **Reequilíbrio de margem (diário):** se a garantia somada ao lucro/prejuízo não realizado da perna vendida cair abaixo de 50% da garantia inicial, vende-se Spot e transfere-se para a garantia até voltar à divisão inicial, reduzindo `q` nas duas pernas na mesma proporção. Paga custo nas duas pernas. Transferência entre carteiras: custo zero.
- **Liquidação (verificada a cada hora):** se o máximo do mark price na hora atingir o preço de liquidação da perna vendida com margem de manutenção declarada de **1,0%** para todos os símbolos (acima do primeiro nível publicado para BTC/ETH, escolha conservadora), a garantia daquela fatia é perdida inteira, mais 1,0% do nocional de taxa de liquidação; a perna Spot é vendida na abertura da hora seguinte com custo. A fatia volta a ser elegível no dia seguinte, com o capital que sobrou.
- **Saída de universo:** quando o símbolo sai do universo ou deixa de ser elegível, fecham-se as duas pernas na abertura seguinte.
- **Caixa:** o que não está em fatia fica em USDT rendendo zero (como no TB-011-A).

## 5. Custos (por lado, por perna)

| Cenário | Spot | Perpétuo |
| --- | --- | --- |
| Base | 10 bps taxa + 5 bps slippage | 5 bps taxa (taker VIP0, [tabela pública da Binance](https://www.binance.com/support/faq/360033544231)) + 5 bps slippage |
| Adverso | 20 + 15 | 10 + 15 |
| Severo | 40 + 35 | 20 + 35 |

Sem desconto de BNB nem rebate de maker. Entrada e saída completas custam 4 operações (2 pernas × 2 lados).

**Execução em 200 USDT (D-037):** uma rodada extra do melhor e do pior variante em 200 USDT virtuais, com mínimo de ordem declarado de 5 USDT no Spot e no perpétuo, exceto **100 USDT para BTCUSDT e 20 USDT para ETHUSDT no perpétuo** (valores conservadores a conferir na documentação pública antes de rodar; se houver dúvida, vale o maior). Ordem abaixo do mínimo é **recusada**, nunca arredondada para cima.

## 6. Grade e controle de múltiplas tentativas

`U ∈ {BTC, BTC+ETH, TOP10}` × `E ∈ {ALWAYS, GATED}` × `L ∈ {1, 2}` = **12 variantes**. Família `tb_res003_c1_funding_carry`.

- Ledger antes: **N = 73** (último registro D4). Com esta grade: **N = 85**. As 12 linhas entram no ledger encadeado quando o estudo rodar, passem ou não.
- Rodar **uma vez**. Não há segunda rodada com outros limites (10% a.a., 50% de margem, 7 dias, `L`), outra margem de manutenção ou outro universo sobre 2020–2024. Qualquer variante nova é nova família, com novo pré-registro e entra no N.
- Os limites de `GATED` (10% a.a. para entrar, 0 para sair) foram escolhidos por raciocínio de custo (uma entrada+saída completa custa ~0,5% do nocional no cenário base, coberta por ~2–3 semanas a 10% a.a.), não por dados.
- A reprodução do D4 `sma50` sobre os mesmos dados, usada só para correlação, é reprodução sem mudança e não conta no N (como o P4 no TB-011-B).

## 7. Validação fora da amostra

Não há parâmetro calibrado nos dados, então não há janela de treino. A robustez vem de:

1. **Duas metades cronológicas fixas:** 2020-01 a 2022-12 (inclui alta de 2021 e queda de 2022) e 2023-01 a 2024-12. O portão 7 exige resultado positivo nas duas.
2. **PBO** por CSCV entre as 12 variantes (retornos semanais, 16 blocos, como no TB-010).
3. **Deflated Sharpe** com o N total do programa (85), sobre retornos diários.
4. **Juiz 2025–2026 fica selado.** Se a família passar, usar o juiz nela é decisão do Owner, registrada à parte.

## 8. Critérios de aprovação e reprovação (fixos antes dos resultados)

Uma variante **passa** só se cumprir **todos**, no período de medida, com capital virtual de 10.000 USDT:

1. **Retorno:** retorno anualizado líquido ≥ **4% a.a.** com custo base **e** > 0 com custo adverso. (4% é a referência de caixa em dólar; abaixo disso o risco não se paga.)
2. **Funding negativo e caudas:** queda máxima ≤ **15%** do capital; pior janela de 30 dias ≥ **−8%**; **nenhuma liquidação simulada**.
3. **Deflated Sharpe ≥ 0,95** com N = 85.
4. **PBO < 0,25** entre as 12.
5. **Correlação:** correlação dos retornos diários ≤ **0,30** com o BTC comprar-e-manter **e** com o D4 `sma50` BTC reproduzido, no período inteiro e em 2022.
6. **Amplitude:** para `BTC+ETH` e `TOP10`, sem a fatia que mais contribuiu o retorno continua > 0; para `BTC`, a mesma regra em ETH tem retorno > 0.
7. **Estabilidade:** retorno líquido com custo base > 0 em **cada** metade (2020–2022 e 2023–2024) e nenhum ano calendário abaixo de **−5%**.
8. **Valor do filtro (só `GATED`):** vence a `ALWAYS` do mesmo `U` e `L` em Sharpe líquido **e** vence o nulo de tempo aleatório (mesma fração de tempo investido em intervalos deslocados por sorteio circular, 1.000 sorteios, p < 0,05). Se a `GATED` não vencer, o filtro é descartado e só a `ALWAYS` pode passar.

**Reprovação:** falhar qualquer portão reprova a variante. **Nenhuma variante aprovada = família C1 arquivada**, com a mesma regra das famílias anteriores (não reotimizar sobre 2020–2024 sem hipótese nova).

**Viabilidade com 200 USDT** é relatada à parte e não aprova nem reprova: proporção de entradas recusadas por mínimo de ordem, retorno líquido e peso dos custos fixos. Se mais de 20% das entradas forem recusadas, a variante é marcada **inviável em 200 USDT** (custos e mínimos como restrição central, conforme o Owner).

## 9. Benchmarks relatados (não são portões, exceto onde indicado)

- USDT parado (0% a.a.) e a referência de 4% a.a. (portão 1).
- BTC comprar-e-manter e D4 `sma50` BTC (portão 5).
- `ALWAYS` como referência da `GATED` (portão 8).
- **Funding bruto acumulado sem custos nem basis**, só como teto, para mostrar quanto do prêmio os custos, o basis e a margem consomem.
- Decomposição do resultado de cada variante: funding recebido, funding pago, basis, taxas, slippage, perdas de liquidação.

## 10. Plano de execução offline

| Passo | O que | Onde | Aceite |
| --- | --- | --- | --- |
| C1-0 | Inventário dos arquivos de funding já coletados: cobertura por símbolo-mês, intervalos de funding, checksums, nada ≥ 2025 | máquina do Owner, leitura | relatório de cobertura no PR do C1-2 |
| C1-1 | Estender o coletor público do TB-010-A para `um_klines` 1h e `um_markprice` 1h, 2019-09 a 2024-12, mesmos símbolos; leitor que recusa cabeçalho desconhecido | `src/`/`examples/` como no TB-010-A; testes só com arquivos gerados | CI verde; nenhuma rede em `src/`; coleta real roda na máquina do Owner |
| C1-2 | Avaliador `research/tb_res003/carry.py` com testes sintéticos: sinal do funding (recebe positivo, paga negativo), intervalo variável, basis, reequilíbrio, liquidação, causalidade (nenhum dado depois de *t*), recusa por mínimo, recusa de datas ≥ 2025 | `research/` (numpy), fora de `src/` | testes verdes; código congelado por commit antes da rodada |
| C1-3 | Rodada única das 12 variantes + reprodução do D4 `sma50` + execução em 200 USDT | máquina do Owner | relatório JSON em `docs/research/data/`, 12 linhas no ledger |
| C1-4 | Documento de resultado e decisão (arquivar ou registrar como evidência) | `docs/validation/` | sem mudança de regra depois de ver números |

Passar na C1-3 **não** autoriza operar. O máximo que permite é propor ao Owner: (a) incluir o carry como segunda fonte no paper trading **offline** do TB-011, e (b) avaliar, em decisão separada, a mudança da D-001 e a disponibilidade de futuros para conta no Brasil.

## 11. Relação com o D4 e com outros estudos

- **D4 não é estratégia aprovada:** as 12 configurações continuam reprovadas pelos portões (D-034). Aqui o D4 `sma50` entra só como série de comparação para correlação. O uso do D4 como camada de proteção (gestor de exposição) fica registrado como **proposta** na D-040, pendente de decisão do Owner.
- O estudo de evidências para carteira multiestratégia ([TB-RES-004](TB-RES-004-MULTI-STRATEGY-EVIDENCE-STUDY.md)) cobre a estrutura da carteira; este pré-registro cobre só a família C1. Se aquele estudo propuser outra fonte de retorno, ela tem pré-registro próprio e entra no mesmo N.

## 12. Limites

`PUBLIC_ARCHIVE_ONLY`, `ASSUMED_AT_TIMESTAMP_NOT_OBSERVED`, `TRADE_PRICE_NOT_BID_ASK`, `DECLARED_COSTS_NOT_MEASURED`, `DECLARED_MAINTENANCE_MARGIN_NOT_TIERED`, `NO_INTRAHOUR_PATH` (liquidação pelo máximo da hora, sem ordem dos eventos dentro dela), `NO_EXCHANGE_COUNTERPARTY_RISK_MODELLED` (falência ou congelamento da corretora não simulados), `PERPETUAL_OUTSIDE_D001`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
