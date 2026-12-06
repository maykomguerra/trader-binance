# TB-RES-004 — Estudo de evidências para uma carteira multiestratégia

**Data:** 2026-12-06 · **Estado:** DOCUMENTED (pesquisa). Não é decisão, não muda a frente única (TB-011), não autoriza rodar estratégia nem abrir o juiz 2025–2026 (D-036). A recomendação final é **proposta** para o Architecture Owner.
**Base interna:** `trader-binance/develop@b19678b`; resultados TB-005-L, TB-006-C/E/F, TB-009-E, TB-010-C/D/E/F e auditoria D-035; relatório de fundo TB-RES-002 (pasta do projeto `pesquisa-consistencia/`), que **não é repetido aqui**.
**O que esta tarefa não fez:** não criou variante, não rodou estratégia, não mudou parâmetro, não abriu dados de 2025–2026, não usou Binance, credenciais ou ordens.

---

## 1. Resposta curta

1. **A tese do Owner tem apoio na evidência**: a vantagem documentada de tendência em cripto vem sobretudo de **reduzir a queda ficando em caixa**, não de escolher a moeda certa. Isso já aparece nos nossos próprios dados (P1 `tsmom30`, D4) e nos estudos verificados abaixo.
2. **A unidade "sistema que escolhe exposição e pode ficar em caixa" é a certa, mas hoje só existe UMA fonte de retorno candidata** (tendência temporal). Reversão à média, rompimento e momentum transversal long-only foram reprovados por nós; carry de funding exige derivativo. Uma carteira multiestratégia **não pode ser montada antes de existir uma segunda fonte aprovada e descorrelacionada**; montar antes seria somar o mesmo risco (BTC) várias vezes.
3. **O que a literatura sugere e ainda não testamos** é a versão "larga" da tendência: **conjunto (ensemble) de vários horizontes Donchian, aplicado a cada uma das ~20 moedas mais líquidas, com dimensionamento por volatilidade e o resto em USDT**. Nós testamos tendência em 1–2 ativos e **escolhendo** um horizonte (o que gerou PBO alto); nunca testamos o conjunto sem escolha, em muitas moedas.
4. **O horizonte de 15 min a 3 h não tem evidência sólida** de sinal lucrativo líquido de custos em Spot com taxa de varejo. Todos os estudos sérios de tendência em cripto são diários/semanais; os nossos testes intradiários (EMA 1h, P5 15m/1h/4h, D1 h = 4) foram negativos. Recomendo que o horizonte do **sinal** seja diário e o intradiário fique para **execução e risco**. Isso muda o objetivo declarado do Owner, então é decisão dele.
5. **Recomendação:** pré-registrar como próxima família a **H1 — tendência temporal multi-moeda em conjunto, com volatilidade-alvo e caixa**, com **uma única configuração principal** fixada antes dos dados (seção 6). Antes de rodar, o Owner decide (a) se aceita sair da frente TB-011 para isso ou faz depois do TB-011-C, e (b) se um aprovado poderá ir ao juiz 2025–2026.

---

## 2. Verificação das fontes citadas na análise colada

Cada fonte foi aberta diretamente (resumo, página do periódico ou PDF). "Força" = quanto vale como evidência para **nós** (Binance Spot, long-only, ~USD 200, taxa de varejo).

| Fonte | O que de fato diz (verificado) | Correções ao resumo colado | Força para nós |
| --- | --- | --- | --- |
| **Moskowitz, Ooi e Pedersen, "Time Series Momentum"**, *J. Financial Economics* 104(2):228–250, 2012 [1] | 58 futuros e forwards líquidos (ações, moedas, commodities, títulos); retorno passado de 1–12 meses prevê o retorno futuro; reverte parcialmente em horizontes mais longos | Correto. **Não inclui cripto** e é mensal; não diz nada sobre 15 min | **Sólida** como hipótese econômica; **nenhuma** como prova em cripto |
| **Zarattini, Pagani e Barbon, "Catching Crypto Trends"** (Concretum Research, abr. 2025) [2] | Donchian em 9 horizontes (5 a 360 dias) em conjunto, só compra; vol-alvo 25% a.a. com peso até 200%; 2015–mar. 2025, diário; top 20 por volume mediano com filtros de listagem; BTC só: Sharpe 1,58, queda máx. 19% (**antes de custos**); carteira top 20: Sharpe 1,57, queda máx. 11%, CAGR 18% com 10 bps; correlação ~7% com índice SG Trend | Resultados "após custos" valem só para a carteira (10 bps; testam 25 e 50 bps). **Não há teste fora da amostra formal**; preços agregados do CoinMarketCap, não executáveis; slippage não modelado; peso até 200% é **alavancagem** (fora do nosso mandato); autores vendem estratégias quantitativas; preprint sem revisão | **Média**: desenho reproduzível e coerente com a literatura, mas backtest de quem vende o produto, sem holdout |
| **Han, Kang e Ryu, "Time-Series and Cross-Sectional Momentum in the Cryptocurrency Market…"** (Sungkyunkwan, dados até ago. 2023) [3] | Diário, 2014–2023, moedas com ≥ USD 1 mi; 15 bps por operação (taxa, tick e slippage da Binance); marcação diária para detectar liquidação. Momentum temporal (comprar o mercado quando o retorno passado está no terço superior) forte: melhor 28/5 dias, Sharpe 1,51 contra 0,85 do mercado, ganho vindo de **menos queda** e concentrado em alta. Transversal fraco: 5 de 21 carteiras liquidadas, só 6 batem o mercado | Conferido o working paper. **Não confirmei** que o artigo do link (*Review of Asset Pricing Studies*, advance article) seja esta mesma versão. Caso base usa **alavancagem 2x** e venda a descoberto; há casos sem alavancagem | **Média-alta**: fricções realistas e conclusão consistente com os nossos dados (P4 transversal falhou) |
| **Yang, "Cryptocurrency market risk-managed momentum strategies"**, *Finance Research Letters* 85, 2025 [4] | Aplica o momentum com risco gerido de Barroso e Santa-Clara a cripto: Sharpe 1,12 → 1,42, retorno semanal 3,18% → 3,47%; resiste a custos, restrição de venda e horizontes | O resumo colado sugere momentum genérico: é momentum **transversal semanal long-short**. O ganho vem de **escalar pela volatilidade realizada** | **Média**: periódico revisado, mas desenho transversal com lado vendido; ensina a técnica (escala por volatilidade), não o sinal |
| **Dobrynskaya, "Cryptocurrency Momentum and Reversal"** (SSRN 3913263; HSE) [5] | ~2.000 moedas, 2014–2020; momentum em ordenação/manutenção < 1 mês (mais forte em 2 semanas); **reversão a partir de 4–6 semanas** | Correto. Periódico de 2023 não confirmado por mim (bloqueio de acesso) | **Média**: amostra grande, mas transversal, de moedas pequenas e sem fricções de Spot |
| **Tzouvanas, Kizys e Tsend-Ayush**, *Economics Letters* 191, 2020 [6] | 12 moedas, ~3 anos diários; momentum significativo em carteiras de curto prazo, não no longo; carteiras servem de diversificação para ativos tradicionais | Correto | **Fraca**: 12 moedas e 3 anos são amostra pequena |
| **AQR, "Understanding Style Premia"** (2014) [7] | Texto de divulgação da AQR: valor, momentum, carry e defensivo têm prêmios de longo prazo e baixa correlação entre si; combinar estilos diversifica | **O documento não fala de redução dos prêmios fora da amostra.** Esse achado é de McLean e Pontiff (2016) e Harvey, Liu e Zhu (2016), já em TB-RES-002. É material de gestora, com aviso de que "não é pesquisa" | **Fraca** como evidência; útil como princípio (combinar fontes descorrelacionadas) |
| **Bailey, Borwein, López de Prado e Zhu, "The Probability of Backtest Overfitting"**, *J. Computational Finance*, 2015/2017 [8] | Define PBO e o método CSCV; mostra que holdout simples é pouco confiável quando muitas configurações são testadas | Correto. **Já implementado por nós** (TB-006-B) e usado em todos os portões | **Sólida** (metodologia) |
| **MetaTrader 5, "How to choose a signal"** [9] | Lista métricas (crescimento, queda máx., fator de lucro, Sharpe, carga de depósito, MFE/MAE, slippage esperado) e avisa: poucas operações podem ser acaso; sinais novos exigem cautela; provedor pode arriscar mais em conta demo; gráficos cobrem só o período monitorado | Correto. A própria MetaQuotes diz não prestar serviço de investimento | **Nenhuma** como prova de vantagem (sem auditoria de sobrevivência; forex/CFD alavancado) |

**Fontes adicionais encontradas nesta pesquisa (relevantes e mais fortes):**

| Fonte | Achado | Força |
| --- | --- | --- |
| **Fieberg, Liedtke, Poddig, Walker e Zaremba, "A Trend Factor for the Cross Section of Cryptocurrency Returns"**, *JFQA* 60(7), 2025 [10] | 28 indicadores técnicos combinados por elastic net, >3.000 moedas, 2015–2022, semanal: spread long-short 3,87%/semana, Sharpe 1,94; sobrevive a custos e aparece no decil mais líquido; absorve o momentum comum | **Alta** (periódico de topo). É quase o nosso D1, o que explica por que o D1 **venceu o nulo antes dos custos**. Mas depende do lado vendido e de giro semanal |
| **Shen, Urquhart e Wang, "Bitcoin intraday time-series momentum"**, *Financial Review* 57(2), 2022 [11] | A primeira meia hora (por volume) prevê a última; ganho em market timing, sobretudo em quedas | **Fraca para nós**: única evidência intradiária séria, mas o resumo não reporta resultado líquido de custos de varejo |

**Conclusão da verificação:** a análise colada está, no essencial, correta sobre a **direção** (tendência temporal > transversal; risco gerido melhora o Sharpe; horizonte muda o sinal). Três ajustes importam: (1) a AQR não sustenta a frase sobre queda dos prêmios; (2) o estudo de 2025 de risco gerido é transversal long-short; (3) os resultados da Concretum e de Han et al. usam alavancagem ou venda a descoberto no caso principal, que não temos.

---

## 3. Catálogo de evidências por hipótese

Legenda de evidência externa: **A** = periódico revisado, amostra larga, com fricções; **B** = revisado ou working paper sério, com limitações; **C** = preprint de gestora, divulgação ou amostra pequena; **—** = nenhuma identificável.

| # | Hipótese | Justificativa econômica | Evidência externa | Horizonte em que há evidência | Já testamos? (resultado) | Ainda não testado | Exige mandato novo? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| H1 | **Tendência temporal em cada moeda, conjunto de horizontes, vol-alvo, caixa** | Subreação e depois sobrerreação de investidores; demanda por proteção (convexidade) | B/C [1][2][3] | Diário a mensal | Parcial: P1 em BTC e ETH, horizonte **escolhido** (18/18 rejeitadas, PBO 0,63/0,29); D4 BTC/ETH (12/12 rejeitadas, mas todas positivas com custo severo, queda 33–64% vs 77%) | **Muitas moedas** (amplitude) e **conjunto sem escolha de horizonte** | Não |
| H2 | Momentum transversal long-only (comprar as mais fortes) | Mesma subreação, comparada entre ativos | A/B, mas **long-short** [4][5][10] | 1–4 semanas | Sim: P4 (6/6 rejeitadas), D1 (vence nulo antes de custos), D1b (8/8), D2 (rejeitada) | Só a perna vendida (fora do Spot) | Sim (venda a descoberto) |
| H3 | Reversão transversal 4–6 semanas | Sobrerreação corrigida | B [5] | 4–6 semanas | Não diretamente; P2 testou reversão **temporal** diária (rejeitada) | Sim, mas em moedas pequenas e sem custos nas fontes | Não (long-only perde metade) |
| H4 | Reversão à média de curto prazo em BTC/ETH (RSI, Bollinger) | Provisão de liquidez | C (livros) | Diário / intradiário | Sim: P2a/P2b (todas rejeitadas) | — | Não |
| H5 | Rompimento de volatilidade / confluência | Expansão após compressão | — independente | Intradiário | Sim: P5 15m–1d (nenhum gatilho passou; Fibonacci perdeu para o placebo) | — | Não |
| H6 | Regime explícito (Tharp, DMI, HMM) escolhendo família | Mudança de regime | C | — | Parcial: regime P5 falhou no portão 3 (duração mediana 3 barras) | HMM/volatilidade, mas sem evidência externa forte | Não |
| H7 | Carry de funding (Spot comprado + perpétuo vendido) | Prêmio pago por alavancados | A (BIS WP 1087, em TB-RES-002) | Dias a meses | Não; pré-registro C1 em andamento (PR #61, D-039) | Sim, regras no C1 | **Sim** (perpétuo) |
| H8 | Momentum intradiário (15 min–3 h) | Provisão de liquidez | C [11] | Meia hora (BTC) | Sim: EMA 1h, P5 15m/1h/4h, D1 h = 4 (todos negativos) | Variante de Shen et al. | Não |
| H9 | Sinais de terceiros (MQL5, Telegram, vitrines) | — | — (sem auditoria) [9] | — | Não | Não recomendado | — |

**Leitura:** só **H1** reúne ao mesmo tempo justificativa econômica, evidência externa identificável aplicável a long-only, compatibilidade com o mandato Spot e um ângulo **ainda não testado** (amplitude + conjunto). H7 é a melhor segunda fonte, mas precisa de mandato. H2–H6 e H8 já foram testadas por nós ou dependem de lado vendido.

---

## 4. Correlação esperada entre famílias (antes de medir)

Valores são **expectativas qualitativas** a partir da literatura e dos nossos resultados; nada foi calculado nesta tarefa.

| Par de famílias | Correlação esperada dos retornos | Em crises | Consequência |
| --- | --- | --- | --- |
| H1 multi-moeda × D4 (BTC/ETH) | **Alta** (> 0,7): mesma lógica, moedas correlacionadas ao BTC | Ambas em caixa | São **a mesma fonte**; H1 só vale se reduzir a queda ou aumentar a estabilidade em relação ao D4 |
| H1 × comprar-e-manter BTC | Moderada em alta, ~0 em baixa (fica em caixa) | Baixa | É a propriedade desejada |
| H1 × H2 (transversal long-only) | Alta em alta (as mesmas moedas sobem) | Ambas caem juntas se ficarem expostas | Somar H2 a H1 é **duplicar o risco** |
| H1 × H4/H3 (reversão) | Baixa a negativa | Reversão sofre em quedas fortes | Diversificaria, mas H4 já foi reprovada nos nossos dados |
| H1 × H7 (carry) | Baixa (carry é neutro em direção) | Carry sofre em quedas bruscas com funding negativo e liquidações | **Melhor candidata a segunda fonte**, condicionada a mandato |

**Implicação para a linha 4 (carteira multiestratégia):** o alocador (pesos por contribuição de risco, limite por estratégia, prioridade, suspensão) é engenharia útil, mas só tem o que alocar depois de **duas** fontes aprovadas com correlação medida baixa, **inclusive nos piores 10% dos dias do BTC**. Até lá, o "sistema que decide exposição" é a própria H1 + caixa + RiskEngine do TB-011.

---

## 5. Sobre o horizonte de 15 min a 3 h

- **Evidência externa:** nenhuma das fontes verificadas mostra sinal de tendência lucrativo líquido de taxa de varejo nesse horizonte em Spot. A única intradiária séria [11] é de meia hora em BTC, sem resultado líquido de custos no resumo.
- **Evidência interna:** EMA/SMA 1h perdeu até antes dos custos (D-013); P5 não teve gatilho aprovado em 15m, 1h ou 4h (D-026); D1 com h = 4 h foi rejeitado (D-028).
- **Aritmética de custo:** 10 bps por lado mais spread e slippage dão ~25–30 bps por ida e volta; em movimentos típicos de 0,2–0,5% por hora, o custo come a maior parte da vantagem plausível.
- **Proposta:** sinal **diário** (decisão no fechamento UTC), com **execução e controle de risco em barras de 1 h ou 15 min** (entrar em partes, stop e kill switch intradiários do RiskEngine). Mantém a plataforma operando em tempo curto sem exigir uma vantagem que não está demonstrada. **Isso altera o objetivo declarado do Owner e é decisão dele.**

---

## 6. Rascunho de pré-registro da próxima família (H1)

**Nome proposto:** TB-012-H1 — tendência temporal multi-moeda em conjunto, com volatilidade-alvo e caixa. **Estado: PROPOSTA.** Só vira pré-registro válido com o aceite do Owner e o commit **antes** de qualquer execução.

| Item | Regra fixada agora |
| --- | --- |
| **Hipótese** | Uma carteira long-only que, em cada moeda líquida, fica exposta só quando há tendência em vários horizontes e escala a exposição pela volatilidade, tem queda máxima bem menor que a do BTC com retorno líquido aceitável, e é mais estável que o filtro D4 de 1–2 moedas |
| **Justificativa econômica** | Subreação seguida de sobrerreação (Moskowitz et al.; Han et al. atribuem a sobrerreação); ficar em caixa nas quedas é onde a vantagem aparece |
| **Evidência externa** | [1], [2], [3]; técnica de escala por volatilidade [4] |
| **Universo** | Pares `*USDT` Spot do arquivo público com deslistados (o mesmo de P4/D1); no fim de cada mês, os **20** com maior volume mediano em USDT nos 30 dias anteriores, listados há ≥ 365 dias, sem stablecoins, tokens alavancados ou embrulhados; saem se o volume mediano de 30 dias cair abaixo de 1/2 do corte de entrada |
| **Sinal por moeda** | Para cada horizonte L ∈ {5, 10, 20, 30, 60, 90, 150, 250, 360} dias: Donchian de L com entrada no fechamento acima da máxima de L e saída no fechamento abaixo do stop móvel (máx. do stop anterior e meio do canal), como em [2]. Sinal = fração dos 9 horizontes em posição comprada (0 a 1). **Sem escolha de horizonte** |
| **Dimensionamento** | Peso bruto = sinal × (25% / volatilidade anualizada de 90 dias da moeda) / 20; **soma limitada a 100%** (Spot, sem alavancagem); o resto fica em USDT; rebalanceamento só quando o alvo muda > 20% relativos |
| **Decisão e execução** | Uma vez por dia, no fechamento UTC; execução na abertura seguinte (sem look-ahead); toda entrada passa pelo RiskEngine (D-018), que só reduz ou recusa |
| **Custos** | Base 10 + 5 bps; estresses 20 + 15 e 40 + 35 bps (como D-014); arredondamento e mínimos de ordem com 10.000 USDT e verificação em 200 USDT (D-037) |
| **Janela** | Aquecimento de 365 dias; medida de 2020-07 a 2024-12 (todos os dados já usados em famílias anteriores, por isso o N cresce); **2025–2026 selados** |
| **Configurações** | **1 principal** (acima) + **1 controle** (o mesmo só em BTC). Nada mais é escolhido; análises de sensibilidade (15 e 30 moedas, vol-alvo 20% e 30%) são reportadas mas **não podem virar a escolhida** |
| **N** | +2 sobre o N vigente na data do pré-registro (73 → 75 se nada mais rodar antes; 85 → 87 se o C1 de carry, PR #61, rodar primeiro) |
| **Benchmarks** | BTC comprar-e-manter; pesos iguais das 20 comprar-e-manter; D4 BTC+ETH média 50 com vol 50% (melhor resultado interno); controle só-BTC |
| **Critérios de aprovação (todos)** | 1) Sharpe líquido > 0 e retorno líquido > 0 no estresse severo; 2) **mesmo portão 2 do D4**: queda máx. ≤ 60% da do BTC e retorno ≥ 50% do retorno do BTC no período; 3) DSR ≥ 0,95 com o N acumulado; 4) nulo de entradas aleatórias com a mesma exposição média: p ≤ 0,05; 5) positivo em ≥ 60% dos semestres; 6) nenhuma moeda responde por > 30% do lucro; 7) queda máx. **e** Sharpe melhores que os do D4 de referência (senão é a mesma fonte, sem ganho) |
| **Reprovação** | Falhar em qualquer critério. Sem reajuste de horizontes, vol-alvo, universo ou janela sobre 2020–2024 |
| **Controle de múltiplas tentativas** | Ledger `docs/research/ledger/`; PBO não se aplica a uma configuração única, por isso não há "melhor de N"; DSR com o N acumulado |
| **Correlação a medir** | Contra BTC, D4 e (se houver mandato) carry de funding, inteira e nos 10% piores dias do BTC |
| **Juiz 2025–2026** | **Decisão do Owner** antes da execução: se aprovada, a configuração congelada pode ou não ser levada ao juiz selado (D-036 o mantém intocado) |
| **Reuso** | Coletor público e painel do TB-010-A/B, avaliador de carteira com caixa e RiskEngine (TB-011-A), ledger (TB-011-B). Código novo: só o sinal Donchian em conjunto e o seletor mensal de universo |

**Risco honesto desta hipótese:** moedas líquidas têm correlação alta com o BTC, então a amplitude rende menos que em futuros tradicionais (a própria Concretum mostra Sharpe parecido entre BTC só e top 20, com queda menor). O critério 7 existe para impedir que uma versão mais complexa do D4 seja aprovada sem ganho real.

---

## 7. Linha 5: MQL5, fóruns, GitHub e vitrines

- **Uso permitido:** fonte de ideias de regras. Cada ideia entra no catálogo da seção 3 só se tiver justificativa econômica e evidência independente.
- **Não é evidência:** histórico de sinal, ranking, assinantes ou "anos sem perda". A própria página da MetaTrader avisa que poucas operações podem ser acaso, que provedores arriscam mais em demo e que os gráficos cobrem só o período monitorado [9]. Não há estudo independente de sobrevivência dos sinais (TB-RES-002, seção 3).
- **Código do GitHub:** só sob TB-REUSE-001 (licença, SHA, testes) e com escopo de implementação aprovado. Nada foi copiado nesta tarefa.

---

## 8. Recomendação e próximo passo único

**Recomendação:** H1 é a próxima família a pré-registrar, com uma configuração principal e um controle, critérios da seção 6 e N acumulado + 2. Não recomendo abrir agora reversão, rompimento, regime explícito ou alocador multiestratégia: os três primeiros já foram reprovados em nossos dados sem hipótese nova, e o alocador não tem duas fontes para alocar.

**Decisões do Owner antes de qualquer execução:**
1. Aceitar H1 como próxima família, e quando: depois do TB-011-C (recomendado, para que rode já na corretora simulada) ou agora em paralelo.
2. Aceitar sinal diário com execução intradiária (seção 5) em vez de sinal de 15 min–3 h.
3. Se uma configuração aprovada poderá ir ao juiz 2025–2026.
4. O estudo offline de carry de funding (H7) já tem pré-registro próprio em outra frente: família C1, `docs/research/TB-RES-003-FUNDING-CARRY-PREREGISTRATION.md` (PR #61, D-039). Este estudo não redefine suas regras; a correlação H1 × C1 deve ser medida quando os dois tiverem resultado. Operar carry continua exigindo mandato de derivativos.

**Próximo passo único:** com o aceite do Owner, commitar o pré-registro da seção 6 como documento próprio, antes de qualquer código ou dado.

---

## Limites

- Fontes conferidas pelo resumo, página do periódico ou PDF público; para [4] e [10] li só o resumo, não as tabelas completas. Não reproduzi nenhum resultado externo.
- Não confirmei o periódico de [5] nem que o artigo do *Review of Asset Pricing Studies* citado pelo Owner seja a versão de [3].
- Correlações da seção 4 são expectativas, não medidas.
- Nada aqui é promessa de lucro nem autorização operacional.

## Fontes

1. Moskowitz, Ooi e Pedersen, "Time Series Momentum", *JFE* 104(2), 2012: https://econpapers.repec.org/RePEc:eee:jfinec:v:104:y:2012:i:2:p:228-250
2. Zarattini, Pagani e Barbon, "Catching Crypto Trends: A Tactical Approach for Bitcoin and Altcoins", Concretum Research, 2025: https://concretumgroup.com/wp-content/uploads/2026/02/Catching-Crypto-Trends.pdf
3. Han, Kang e Ryu, "Time-Series and Cross-Sectional Momentum in the Cryptocurrency Market: A Comprehensive Analysis under Realistic Assumptions": https://acfr.aut.ac.nz/__data/assets/pdf_file/0009/918729/Time_Series_and_Cross_Sectional_Momentum_in_the_Cryptocurrency_Market_with_IA.pdf
4. Yang, "Cryptocurrency market risk-managed momentum strategies", *Finance Research Letters* 85, 2025, doi:10.1016/j.frl.2025.107879: https://ideas.repec.org/a/eee/finlet/v85y2025ipas1544612325011377.html
5. Dobrynskaya, "Cryptocurrency Momentum and Reversal", SSRN 3913263; resumo HSE: https://hse.ru/en/news/559533243.html
6. Tzouvanas, Kizys e Tsend-Ayush, "Momentum trading in cryptocurrencies: Short-term returns and diversification benefits", *Economics Letters* 191, 2020: https://ideas.repec.org/a/eee/ecolet/v191y2020ics0165176519303647.html
7. AQR, "Understanding Style Premia", 2014: https://www.aqr.com/insights/research/journal-article/understanding-style-premia
8. Bailey, Borwein, López de Prado e Zhu, "The Probability of Backtest Overfitting", *J. Computational Finance*: https://papers.ssrn.com/abstract=2326253
9. MetaTrader 5 Help, "How to Choose a Signal": https://www.metatrader5.com/en/terminal/help/signals/signal_monitoring
10. Fieberg, Liedtke, Poddig, Walker e Zaremba, "A Trend Factor for the Cross Section of Cryptocurrency Returns", *JFQA* 60(7), 2025: https://www.cambridge.org/core/services/aop-cambridge-core/content/view/S0022109024000747
11. Shen, Urquhart e Wang, "Bitcoin intraday time-series momentum", *Financial Review* 57(2), 2022: https://research.birmingham.ac.uk/en/publications/bitcoin-intraday-time-series-momentum/
12. Internos: `docs/STATUS.md`, `docs/DECISIONS.md` (D-013 a D-038), `docs/validation/TB-006-C`, `TB-006-E`, `TB-006-F`, `TB-009-E`, `TB-010-C/D/E/F`; TB-RES-002 na pasta do projeto.
