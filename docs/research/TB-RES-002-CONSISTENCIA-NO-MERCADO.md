# TB-RES-002 — Como quem é consistente no mercado consegue isso, e o que isso significa para o Trader Binance

> **Versionado no repositório em 2026-12-06** a partir de `pesquisa-consistencia/TB-RES-002-CONSISTENCIA-NO-MERCADO.md` (arquivos do projeto), sem mudança de conteúdo abaixo desta nota. Continua **pesquisa documentada**: não é decisão ratificada nem autorização operacional.
>
> **Leitura do Owner (2026-12-06):** manter o TB-011 como frente prioritária; próxima pesquisa independente = pré-registro do estudo offline de carry de funding ([TB-RES-003](TB-RES-003-FUNDING-CARRY-PREREGISTRATION.md)); não abrir nova rodada de indicadores e combinações de velas. Três ressalvas do Owner valem sobre o texto abaixo: (1) o D4 **não** é estratégia aprovada, continua reprovado pelos portões, e usá-lo como camada de proteção exige decisão documentada (registrado só como proposta, D-040); (2) o carry precisa de avaliação própria de custos, funding negativo, margem, liquidação e correlação, e retorno histórico positivo não basta; ele depende de perpétuos, fora do mandato atual (D-001), então só dados históricos offline; (3) Spot com ~US$ 200 não é "impossível", mas custos e frequência são restrições centrais. Os caminhos `livros/` citados abaixo estão nos arquivos do projeto, não no Git.

**Data:** 2026-12-06 · **Estado:** DOCUMENTED (pesquisa de fundo). Não é decisão, não muda frente, não autoriza nada. Recomendações são propostas para o Architecture Owner.
**Base interna:** `trader-binance/develop@b19678b` (STATUS de 2026-12-06), resultados TB-005-L, TB-006-C/E/F, TB-009-E, TB-010-C/D/E/F e os resumos de livros em `livros/`.

---

## 1. Resposta curta

1. **Quem tem consistência quase nunca a tem porque achou um padrão de gráfico melhor.** Ela vem de uma de quatro fontes: (a) ser **pago por um serviço** ao mercado (market making, arbitragem, carregar risco que outros querem passar adiante, como o *carry*); (b) **muitas apostas pequenas e independentes** (milhares por dia, ou dezenas de mercados descorrelacionados), de modo que a lei dos grandes números alise o resultado; (c) **gestão de risco e dimensionamento** que cortam as perdas grandes; (d) **custos e infraestrutura** muito menores que os do varejo.
2. **"Perder 2–3 dias e ganhar 4–5" não é sinal de uma estratégia genial; é o que uma vantagem pequena repetida muitas vezes produz.** A Virtu (market maker) ganhou dinheiro em 1.277 de 1.278 dias acertando só 51–52% das operações. Um seguidor de tendência, ao contrário, acerta 35–45% das operações e tem meses ruins seguidos; a consistência dele aparece em anos, não em dias.
3. **A evidência sobre varejo é dura.** No Brasil, 97% dos que fizeram day trade de mini-índice por mais de 300 dias perderam dinheiro, e só 1,1% ganhou mais que um salário mínimo. Na Europa, 74–89% das contas de CFD perdem. Backtests de algoritmos de varejo explicam só 1–2% do resultado fora da amostra. Sinais compartilhados (MQL5, copy trading) não têm auditoria de sobrevivência pública e aumentam o risco de quem copia.
4. **Nossos testes não falharam por falta de esforço; falharam porque testaram exatamente o tipo de vantagem que a literatura diz que não sobrevive** (sinais de preço públicos, em poucos ativos líquidos, com giro alto em relação aos custos), e porque nossos portões são honestos. Mesmo assim, o D4 (filtro de tendência em BTC/ETH) reproduziu o único efeito que a literatura considera robusto: **menos queda, não mais retorno**.
5. **Recomendação:** parar de procurar "o sinal" em velas de 1h e mudar o objetivo da plataforma para **exposição a cripto com queda controlada**, montada em camadas: (1) filtro de tendência D4 como gestor de exposição, (2) uma segunda fonte de retorno descorrelacionada, sendo o **carry de funding** a candidata com melhor evidência (estudo offline primeiro; operar exige mandato do Owner porque usa perpétuo), (3) o motor de risco e o paper trading do TB-011, que é onde a consistência é de fato construída.

---

## 2. De onde vem a consistência de quem a tem

| Fonte | Quem usa | Por que é consistente | Evidência | Acessível a nós? |
| --- | --- | --- | --- | --- |
| **Market making / provisão de liquidez** | Virtu, Jump, Wintermute | Ganha o *spread* em milhões de operações; cada uma vale centavos, mas o número é enorme. Risco de mercado baixo | Virtu: 1 dia de perda em 1.278 (prospecto do IPO, 2014), com 51–52% de acerto por operação [1] | **Não.** Exige latência, acesso direto, taxas de maker zero ou negativas e capital. Com USD 200 e taxas de varejo, o *spread* do BTC é menor que a taxa |
| **Estatística de alta frequência com enorme amplitude** | Renaissance (Medallion) | Milhares de sinais fracos e descorrelacionados, horizonte curto, alavancagem, custos mínimos | Cerca de 66% a.a. bruto 1988–2018, nenhum ano negativo bruto; fechado a investidores externos desde 1993 e limitado a ~USD 10 bi porque a vantagem **não escala** [2] | **Não.** A lição útil é o princípio, não a estratégia: muitos sinais fracos independentes > um sinal "forte" |
| **Prêmios de risco (carry)** | Fundos de arbitragem, mesas de basis | É pago para carregar um risco que outros querem evitar (ou para fornecer alavancagem a quem a quer) | Cripto: o carry entre futuro e spot passa de 10% a.a. em média e chega a 60%; quem paga são pequenos investidores alavancados em alta; o risco real são margem e liquidação em quedas [3] | **Parcial.** Precisa de posição vendida em perpétuo; fora do mandato atual. Estudo offline é possível com o funding já coletado no TB-010-A |
| **Tendência de longo prazo em muitos mercados** | CTAs, AQR, Man AHL | Tendência funciona fraco em cada mercado, mas em 60+ mercados descorrelacionados o resultado agregado é estável; brilha nas grandes quedas | 110 anos de dados, positivo em todas as décadas, inclusive em crises [4] | **Parcial.** Só temos cripto, que é quase um fator só (BTC). Nosso D4 reproduziu o efeito de proteção |
| **Gestão de risco e dimensionamento** | Todos os acima, Turtles, Elder, Tharp | Não cria vantagem, mas impede que uma sequência ruim destrua a conta. Volatilidade e queda são as únicas métricas que se preveem bem fora da amostra [5] | Livros já resumidos em `livros/CONCEITOS-PARA-A-PLATAFORMA.md`; TB-007-A implementou | **Sim.** Já temos; é onde mais rende o trabalho |
| **Custos e execução** | Todos | Uma vantagem de 0,05% por operação some com 0,1% de taxa | Nosso D1 venceu o nulo **antes** dos custos e perdeu depois | **Sim, controlando o giro** |

**Princípio que une tudo (a "lei fundamental" de Grinold):** a qualidade de uma carteira ativa é aproximadamente *habilidade por aposta × √(número de apostas independentes)* [6]. Quem é consistente tem ou habilidade alta (raro e caro) ou **muitas apostas independentes**. Duas moedas que andam juntas (BTC e ETH, correlação ~0,8) dão quase uma aposta só. Por isso cripto Spot long-only é um ambiente difícil para consistência diária.

---

## 3. O que a evidência diz sobre varejo, sinais compartilhados e "estratégias prontas"

| Achado | Número | Fonte |
| --- | --- | --- |
| Day traders brasileiros (mini-índice, 2013–2015) que persistiram > 300 dias | 97% perderam dinheiro; 1,1% ganhou mais que um salário mínimo | Chague, De-Losso e Giovannetti (FGV/USP) [7] |
| Contas de varejo em CFD na União Europeia | 74% a 89% perdem dinheiro | ESMA, intervenção de produto de 2018 [8] |
| 888 algoritmos da Quantopian | Sharpe do backtest explica 1–2% do Sharpe fora da amostra; quanto mais backtests, maior a decepção; volatilidade e queda máxima são previsíveis | Wiecki et al., 2016 [5] |
| Anomalias publicadas | Retorno cai cerca de 26% fora da amostra e cerca de 58% depois da publicação | McLean e Pontiff, *Journal of Finance* 2016 [9] |
| Mineração de fatores | Com centenas de testes, o corte de significância deveria ser t > 3, não t > 2; boa parte dos "fatores" publicados é provavelmente falsa | Harvey, Liu e Zhu, *RFS* 2016 [10] |
| Copy trading | Ver o desempenho dos outros e poder copiá-los aumenta muito a tomada de risco excessiva | Apesteguia, Oechssler e Weidenholzer, *Management Science* 2020 [11] |

**Sobre o MetaTrader/MQL5 e similares:** não encontramos nenhum estudo independente e auditado da sobrevivência dos sinais do MQL5. O que existe são páginas de sinais individuais (que mostram só quem ainda está vivo) e textos de autores do próprio site sobre viés de sobrevivência com números **ilustrativos**, não medidos [12]. O mecanismo, porém, é conhecido: se 20 sinais começam e 16 quebram, a vitrine mostra só os 4 sobreviventes com ganhos bonitos. Somado aos estudos acima, a conclusão honesta é: **um sinal ou robô compartilhado com histórico curto, alavancagem de forex e sem auditoria não é evidência de vantagem**. Os que realmente têm vantagem quase nunca a vendem por assinatura; vender o sinal é mais lucrativo e mais seguro que operá-lo.

**Cursos, vídeos e livros de traders famosos:** nosso estudo dos 57 perfis (`livros/TRADERS-MUNDIAIS-ANALISE.md`) já mostrou o padrão: o que é **objetivo e replicável** nos livros é gestão de risco, diário e disciplina; as regras de entrada, quando testadas sem discricionariedade e com custos, não sobreviveram nos nossos dados (P2b, P3, P5). Isso é compatível com a literatura: o trader famoso é amostra de sobrevivente, e boa parte da vantagem dele era discricionária, de época ou de estrutura (acesso, custo, informação).

---

## 4. Cruzando com os nossos resultados

| Nossa família | O que testou | Resultado | Leitura à luz da evidência |
| --- | --- | --- | --- |
| EMA/SMA 1h (TB-005-L) | Cruzamento de médias em BTC 1h | Perdeu até antes dos custos | Sinal público, horizonte curto, um ativo: o caso mais arbitrado que existe |
| P1 (TB-006-C) | TSMOM, Donchian, SMA longa, vol-alvo, BTC/ETH 1d | 18/18 rejeitadas | Tendência em 2 ativos correlacionados = pouca amplitude; portões exigentes |
| P2/P3 (TB-006-D/E) | Reversão à média, estratégias dos livros, ETHBTC | Todas rejeitadas | Confirma que regras de entrada de livros não carregam a vantagem do autor |
| P4 (TB-006-F) | Momentum transversal das 20 maiores USDT, long-only | 6/6 rejeitadas | Literatura cripto acha momentum [13], mas long-only, semanal, com custos e deslistados incluídos o efeito some. Sem lado vendido, perde metade do fator |
| P5/D3 (TB-009-E) | Confluência (Dow, Fibonacci, regime) | Nenhum gatilho passou no portão 1 | Fibonacci não venceu o placebo: é narrativa, não vantagem mensurável |
| D1/D1b (TB-010-C/D) | Ridge transversal em 322 moedas 1h | Venceu o nulo **antes dos custos**; rejeitado depois | É o achado mais instrutivo: **havia sinal, mas menor que o custo**. Exatamente o cenário em que só quem tem custo de market maker ganha |
| D2 (TB-010-E) | Programação genética, 3.394 regras | 1 finalista, rejeitada (nulo p = 0,075) | Busca grande + amostra pequena = sobreajuste; o portão fez o seu trabalho |
| **D4 (TB-010-F)** | Filtro de média móvel + vol-alvo em BTC/ETH/caixa | 12/12 rejeitadas pelos portões, mas **todas positivas com custo severo, todas com queda menor que a do BTC (33–64% contra 77%), DSR 0,96–0,97 nas de 50 dias** | É o efeito que os profissionais exploram: tendência como **proteção**. Falhou no limite de queda (49% contra 46% exigidos) e no PBO, que mostra que *qual* média é melhor não se mantém, embora *todas* funcionem |

**Três razões estruturais para o placar:**

1. **Escolhemos o terreno mais difícil.** Sinais de preço em velas, poucos ativos líquidos, long-only, taxas de varejo. Esse é o terreno onde a concorrência é máxima e a vantagem mínima.
2. **Nossos portões são mais rigorosos que os da indústria de sinais.** DSR, PBO, nulo aleatório, pré-registro e ledger de N = 73 tentativas. A maioria dos robôs vendidos não passaria em nenhum deles. Isso é uma qualidade: evita perder os USD 200 numa ilusão.
3. **Medimos a coisa errada como sucesso.** O alvo implícito foi bater o BTC. Os profissionais consistentes não tentam bater o ativo na alta; tentam ter **retorno aceitável com queda pequena**, e somar fontes descorrelacionadas. Por esse critério, o D4 é um resultado parcial, não um fracasso.

---

## 5. O que é realisticamente acessível com ~USD 200 em cripto Spot

| Abordagem | Realista? | Por quê |
| --- | --- | --- |
| Day trade / scalping em 1m–1h | **Não** | Taxa de 0,1% por lado contra movimentos de 0,2–0,5%; mesmo terreno dos 97% que perdem |
| Market making / arbitragem entre corretoras | **Não** | Latência, taxas e capital fora de alcance |
| Comprar robô/sinal (MQL5, Telegram, cursos) | **Não** | Sem auditoria de sobrevivência; risco de alavancagem e fraude; forex/CFD, não cripto Spot |
| **Filtro de tendência em BTC/ETH (D4)** com vol-alvo | **Sim** | Baixo giro (dezenas de trocas por ano), já implementado e com a melhor evidência interna e externa. Objetivo: reduzir queda, não multiplicar retorno |
| **Carry de funding** (Spot comprado + perpétuo vendido, sem direção) | **Talvez** | Evidência sólida de prêmio médio [3], mas: exige derivativo (fora do mandato), risco de liquidação, funding pode ficar negativo, e com USD 200 os mínimos de ordem e as taxas pesam. Estudar offline primeiro |
| Rebalanceamento periódico BTC/ETH/caixa | **Sim** | Simples, barato; não é vantagem, é disciplina e controle de risco |
| DCA (aportes regulares) | **Sim** | Não é estratégia de trading, mas é o que mais protege capital pequeno contra timing ruim |

**Honestidade sobre o tamanho:** mesmo uma estratégia excelente rendendo 20% ao ano sobre USD 200 dá USD 40. Nesta fase, o valor do projeto está em construir uma plataforma correta, segura e auditável, que funcione igual com USD 200 ou USD 20.000, e não no lucro inicial.

---

## 6. Recomendação: próxima direção concreta

**Mudar a pergunta** de "qual sinal bate o BTC?" para "**como montar exposição a cripto com queda controlada, a partir de fontes descorrelacionadas, com risco independente?**". Em ordem:

1. **Continuar o TB-011 como está** (corretora simulada, loop de paper trading offline, kill switch, monitoramento). É ali que se constrói a consistência: dimensionamento, limites diários e mensais, caixa explícito. Nada aqui muda a frente única atual.
2. **Ligar o D4 ao loop do TB-011 como "gestor de exposição"** em vez de "estratégia que precisa bater o BTC". Proposta para o Owner decidir: (a) aceitar o D4 como camada de proteção com o portão de queda revisto **antes** de olhar o juiz 2025–2026, documentado como nova decisão, ou (b) manter o portão como está e usar o D4 só em paper trading offline. Não ajustar parâmetros sobre 2020–2024.
3. **Estudo offline do carry de funding (nova família, pré-registrada).** Usar o funding 2019–2024 já coletado no TB-010-A para medir: retorno líquido de Spot comprado + perpétuo vendido, frequência de funding negativo, pior queda por margem, correlação com o D4. Só pesquisa offline; **operar carry exige mandato explícito do Owner** (usa derivativo, ainda que sem alavancagem direcional). Se a correlação com o D4 for baixa e o retorno líquido positivo, temos a segunda fonte de que a lei fundamental precisa.
4. **Parar:** novas buscas de padrões em velas de 1h, confluência/Fibonacci, estratégias de livros sem hipótese nova, e qualquer robô ou sinal de terceiros sem histórico auditado.

**Próximo passo único sugerido** (depois do TB-011-C, ou em paralelo se o Owner quiser): pré-registro do estudo offline de carry de funding, com critérios de aceite escritos antes de rodar.

---

## Limites desta pesquisa

- Fontes acadêmicas e regulatórias foram conferidas nas páginas citadas; números de Medallion e Virtu são declarados pelas empresas ou por jornalistas, não auditados por nós.
- Não há estudo independente sobre a sobrevivência dos sinais do MQL5; a conclusão sobre eles é inferida de estudos de varejo e copy trading.
- Nenhum dado de 2025–2026 foi usado. Nenhuma conexão à Binance, credencial ou ordem.
- Nada aqui é promessa de lucro nem autorização operacional.

## Fontes

1. Virtu Financial — prospecto do IPO (SEC, 2014) e resumo: https://sec.gov/Archives/edgar/data/1592386/000104746914003675/filename2.pdf ; https://en.wikipedia.org/wiki/Virtu_Financial
2. Institutional Investor sobre a análise de Bradford Cornell dos números do Medallion (dados do livro de G. Zuckerman, 2019): https://www.institutionalinvestor.com/article/b1k2fymby99nj0/Famed-Medallion-Fund-Stretches-Explanation-to-the-Limit-Professor-Claims
3. Schmeling, Schrimpf e Todorov, "Crypto carry", BIS Working Paper 1087: https://bis.org/publ/work1087.htm
4. Hurst, Ooi e Pedersen, "A Century of Evidence on Trend-Following Investing", AQR: https://www.aqr.com/insights/research/journal-article/a-century-of-evidence-on-trend-following-investing
5. Wiecki et al., "All that Glitters Is Not Gold" (Quantopian, 2016); resumo: https://www.cxoadvisory.com/big-ideas/in-sample-vs-out-of-sample-performance-of-888-trading-strategies
6. Grinold e Kahn, lei fundamental da gestão ativa (CFA Institute): https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2025/analysis-active-portfolio-management
7. Chague, De-Losso e Giovannetti, "Day Trading for a Living?": https://ideas.repec.org/p/fgv/eesptd/525.html ; resumo: https://quantpedia.com/retail-day-trading-is-an-uphill-battle/
8. ESMA, restrição de CFDs e proibição de opções binárias (2018): https://www.esma.europa.eu/node/84933
9. McLean e Pontiff, "Does Academic Research Destroy Stock Return Predictability?", *J. Finance* 2016: https://econpapers.repec.org/RePEc:bla:jfinan:v:71:y:2016:i:1:p:5-32
10. Harvey, Liu e Zhu, "...and the Cross-Section of Expected Returns", *RFS* 2016: https://nber.org/papers/w20592
11. Apesteguia, Oechssler e Weidenholzer, "Copy Trading", *Management Science* 2020: https://bse.eu/research/publications/copy-trading
12. Exemplo de texto sobre viés de sobrevivência no MQL5 (números ilustrativos, não medidos): https://www.mql5.com/en/blogs/post/777995
13. Liu e Tsyvinski, "Risks and Returns of Cryptocurrency", *RFS* 2021: https://nber.org/papers/w24877
14. Documentos internos: `docs/STATUS.md`, `docs/validation/TB-010-*-RESULT.md`, `TB-006-*-RESULT.md`, `TB-009-E-*-RESULT.md` em `trader-binance/develop@b19678b`; `livros/CONCEITOS-PARA-A-PLATAFORMA.md`, `livros/TRADERS-MUNDIAIS-ANALISE.md`.
