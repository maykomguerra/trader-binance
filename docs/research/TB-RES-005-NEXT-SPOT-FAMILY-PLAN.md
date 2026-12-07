# TB-RES-005 — Planejamento da próxima família de estratégias Spot

**Data:** 2026-12-07 · **Estado:** DOCUMENTED (pesquisa e planejamento). Não é decisão, não é pré-registro, não muda a frente única e não autoriza rodar nada. A recomendação final é **proposta** para o Architecture Owner.
**Base interna:** `trader-binance/develop@5081aa2`; `docs/STATUS.md`, `docs/DECISIONS.md` (até D-042), ledger `docs/research/ledger/TB-RESEARCH-TRIALS.jsonl` (N = 87), [TB-RES-002](TB-RES-002-CONSISTENCIA-NO-MERCADO.md), [TB-RES-004](TB-RES-004-MULTI-STRATEGY-EVIDENCE-STUDY.md), [TB-RES-003](TB-RES-003-FUNDING-CARRY-PREREGISTRATION.md) e os resumos `livros/` (pasta do projeto, fora do Git).
**O que esta tarefa não fez:** não leu nem calculou nenhum dado de mercado, não rodou estratégia, não criou tentativa no ledger (N continua 87), não abriu 2025–2026 (juiz selado, D-036), não usou Binance, credenciais ou ordens, não tocou o CODEX Trader nem o estudo de carry C1 em andamento.

---

## 1. Resposta curta

1. **O que já foi gasto:** tendência (P1, D4, H1), momentum transversal long-only (P4, D1, D1b, D2), reversão temporal e regras de livros (P2a/P2b, P3 ETHBTC), confluência/Fibonacci/regime (P5) e sinais de 15 min a 4 h. Todos rejeitados pelos portões. Repetir qualquer um deles sem hipótese nova viola a D-026/D-028/D-030/D-032/D-034/D-042.
2. **Todas essas famílias têm o mesmo formato de pagamento:** compram força e ficam em caixa na fraqueza (pagamento **convexo**, "comprado em volatilidade"). A única fonte diferente em estudo é o carry de funding (C1), que depende do perpétuo e fica fora da D-001 para operar.
3. **Candidata nº 1 (recomendada para pré-registrar primeiro): F1 — mix constante BTC/ETH/USDT com rebalanceamento por bandas** ("colheita de volatilidade"). É o oposto do que testamos: compra fraqueza e vende força em nível de carteira (pagamento **côncavo**). Roda 100% no Spot, gira pouco, cabe em 200 USDT com mínimo de 5 USDT, não precisa de dado novo e quase não precisa de código novo.
4. **Candidata nº 2: F2 — redutor de exposição Spot por alavancagem lotada** (funding e open interest do perpétuo como **informação**, nunca operado). Tem a evidência externa mais forte (BIS: carry alto prevê quedas), mas é um gestor de risco sobre o mesmo BTC, não uma fonte nova de retorno, e convém esperar o resultado do C1.
5. **Não recomendado agora:** paridade de stablecoins (eventos raros e risco de cauda do emissor), sazonalidade de hora/dia (efeito não persiste), grid/market making com 1 h de dados, efeito de listagem, arbitragem triangular, rendimento do caixa (Simple Earn, que exige mandato e não é estratégia).

---

## 2. O que já está fora da mesa (não repetir)

| Família testada | Onde | Resultado | O que isso exclui |
| --- | --- | --- | --- |
| Cruzamento EMA/SMA 1h | TB-005-L | perdeu antes dos custos | sinais de média em velas intradiárias |
| TSMOM, Donchian, SMA longa, vol-alvo em BTC/ETH | P1, TB-006-C | 18/18 rejeitadas | tendência em 1–2 ativos com horizonte escolhido |
| RSI(2), Bollinger, Carter/Singh/Elder; ETHBTC Didi | P2a/P2b/P3, TB-006-E | todas rejeitadas | reversão **temporal** diária e regras de livro (fichas F-01 a F-12) |
| Momentum transversal das 20 maiores | P4, TB-006-F | 6/6 rejeitadas | ranking long-only semanal |
| Confluência Dow/Fibonacci/regime 15m–1d | P5, TB-009-E | nenhum gatilho passou; Fibonacci perdeu para o placebo | setups e regime Tharp/DMI |
| Ridge transversal 1h (inclui funding e hora do dia como indicadores) | D1/D1b, TB-010-C/D | 20/20 rejeitadas; venceu o nulo **antes** dos custos | previsão transversal de curto prazo; funding **transversal**; hora do dia como indicador |
| Regras geradas por programação genética | D2, TB-010-E | finalista rejeitada | busca ampla de regras sobre os mesmos 19 indicadores |
| Filtro de média móvel BTC/ETH/caixa | D4, TB-010-F | 12/12 rejeitadas; menos queda em todas | tendência como estratégia (D-040 propõe outro papel) |
| Tendência multi-moeda em conjunto | H1, TB-012 | rejeitada; 13% do retorno do BTC | amplitude de tendência em cripto (D-042) |
| Carry de funding Spot + perpétuo | C1, TB-RES-003 | **em execução em outro tópico** | não redefinir aqui |

**Padrão comum:** todas as rejeitadas são variações de "comprar o que sobe, sair do que cai". Em cripto Spot, isso é praticamente um fator só (BTC). Uma família nova só vale o N se trouxer um **mecanismo econômico diferente**, não um indicador diferente.

---

## 3. Restrições que toda candidata precisa cumprir

| Restrição | Fonte | Consequência para a escolha |
| --- | --- | --- |
| Só Spot, sem margem, futuros ou alavancagem | D-001 | sem venda a descoberto; dado de futuros só como informação |
| ~200 USDT reais planejados; ordem mínima de 5 USDT (`NOTIONAL`) | instruções do projeto; [conferência TB-011-C](../validation/TB-011-C-DECLARED-FILTERS-PUBLIC-CHECK.md) | no máximo ~40 posições de 5 USDT; operações menores que 5 USDT são recusadas (a H1 teve 40.379 recusas em 200 USDT) |
| Custo base 10 + 5 bps por lado; estresses 20 + 15 e 40 + 35 | D-014, TB-010 | ida e volta custa 30 bps na base e 150 bps no severo; vantagem por operação precisa ser bem maior que isso |
| Sinal diário; intradiário só para execução e risco | TB-RES-004 §5; resultados TB-005-L, P5, D1 h = 4 | nada de sinal de 15 min a 3 h sem evidência nova |
| Medida em 2020–2024 (dados já usados, N cresce); 2025–2026 selados | D-036 | nenhuma candidata pode depender de dado de 2025+ |
| Reuso antes de código novo | TB-REUSE-001 | preferir o que roda no loop TB-011 (estratégia → RiskEngine → corretora simulada → ledger) |

---

## 4. Candidatas

Legenda de evidência externa (a mesma do TB-RES-004): **A** = periódico revisado, amostra larga, com fricções; **B** = revisado ou working paper sério, com limitações; **C** = divulgação, gestora ou amostra pequena; **—** = nenhuma.

### F1 — Mix constante BTC/ETH/USDT com rebalanceamento por bandas

| Item | Conteúdo |
| --- | --- |
| **Regra (esboço)** | Pesos-alvo fixos, por exemplo 1/3 BTC, 1/3 ETH, 1/3 USDT (escolha ingênua 1/N, sem otimizar). Verificação diária no fechamento UTC; rebalanceia todos os ativos ao alvo só quando algum peso se afasta mais que uma banda relativa fixa do alvo; execução na abertura seguinte pelo RiskEngine e pela corretora simulada |
| **Hipótese econômica** | Rebalancear vende o que subiu e compra o que caiu: o investidor fornece liquidez em nível de carteira e é pago quando os preços relativos **revertem**. Em ativos muito voláteis e pouco correlacionados com o caixa, o "retorno de volatilidade" (diferença entre média aritmética e geométrica) é grande. O pagamento é **côncavo**: ganha em mercado lateral e oscilante, perde para o comprar-e-manter em tendência forte. É o espelho exato das famílias já testadas, por isso tende a ter correlação baixa ou negativa com D4/H1 nos retornos **em excesso** |
| **Evidência externa verificada** | Teoria: Hallerbach, "Disentangling rebalancing return", *J. Asset Management* 15(5), 2014 [1] (decompõe o ganho em retorno de volatilidade e desconto de dispersão); Cuthbertson, Hayley, Motson e Nitzsche, "What Does Rebalancing Really Achieve?", *IJFE* 21(3), 2016 [2] (alerta: boa parte do que se chama de prêmio de rebalanceamento é retorno de **diversificação**, que o comprar-e-manter também tem; o ganho próprio do rebalanceamento depende de reversão relativa e o horizonte finito engana). Cripto: Quantpedia, "Estimating Rebalancing Premium in Cryptocurrencies" [3], 27 moedas, 2018-12 a 2021-10, rebalanceamento diário e mensal acima do benchmark sem rebalancear — **sem custos, 3 anos de alta, seleção de moedas não explicada** (força **C**). Reversão relativa em 4–6 semanas em cripto (Dobrynskaya, SSRN 3913263, já no TB-RES-004 [5]) é coerente com rebalancear em escala de semanas, mas é estudo transversal de moedas pequenas (**B**) |
| **Executável com 200 USDT?** | **Sim.** Com 3 posições de ~67 USDT e banda de, por exemplo, 25% relativos, cada ajuste move ≥ ~16 USDT, acima do mínimo de 5. Giro esperado baixo (dezenas de rebalanceamentos por ano, não centenas) |
| **Já testamos?** | **Não.** P3 (ETHBTC Didi) foi rotação por sinal, não mix constante; o D4 com vol-alvo rebalanceia, mas dentro de um filtro de tendência. O ledger não tem nenhuma tentativa de mix constante |
| **Dados e código** | Velas 1d BTCUSDT/ETHUSDT 2019–2024 já coletadas. Código novo mínimo: uma estratégia `CONSTANT_MIX` no loop TB-011-D (que já tem CASH e BUY_HOLD_BTC) e o benchmark "comprar-e-manter com os mesmos pesos iniciais" |
| **Riscos honestos** | (1) Em 2020–2024 o ETHBTC caiu por longos períodos e o BTC subiu muito; o mix tende a perder para o BTC em retorno e pode perder para o próprio comprar-e-manter de mesmos pesos (rebalancear "pega faca caindo" no ETH). (2) 1/3 em USDT reduz retorno e queda ao mesmo tempo; a comparação justa é com o mesmo mix **sem** rebalancear, senão a "vantagem" é só ter menos BTC. (3) Com dois ativos de correlação ~0,8, a amplitude é pequena (lei fundamental, TB-RES-002 §2). (4) Concavidade: em queda longa (2022) compra ETH e BTC no caminho todo para baixo; só o RiskEngine limita isso |
| **Multiplicidade** | Baixa se fixada antes: **1 principal** (pesos 1/N, banda única) + **1 controle** (o mesmo mix rebalanceado no calendário mensal). Pesos, banda e lista de ativos não são escolhidos sobre 2020–2024; sensibilidades só reportadas. N 87 → 89 |
| **O que provaria / refutaria** | Prova parcial: **retorno de rebalanceamento** (mix rebalanceado − mesmo mix sem rebalancear) positivo depois do custo severo, em ≥ 60% dos semestres e nas duas metades, mais queda bem menor que a do BTC. Refuta: retorno de rebalanceamento ≤ 0 líquido, ou explicado só pelo caixa |

### F2 — Redutor de exposição Spot por alavancagem lotada (funding/open interest como informação)

| Item | Conteúdo |
| --- | --- |
| **Regra (esboço)** | Exposição Spot em BTC (ou no mix da F1) reduzida a uma fração fixa quando o funding médio de 7 dias do perpétuo, anualizado, está acima de um limiar fixado por regra causal (por exemplo, acima do percentil 90 da própria série nos 365 dias anteriores) e, se houver cobertura, o open interest cresceu acima de um limiar equivalente. Volta à exposição normal quando sai da zona. Nenhuma posição em futuros |
| **Hipótese econômica** | Funding alto = muitos comprados alavancados pagando para manter posição. Isso torna o mercado frágil: uma queda pequena aciona liquidações em cascata. Sair antes reduz a cauda esquerda. Quem paga a "vantagem" são os alavancados liquidados; a estratégia só evita estar exposta nessa hora |
| **Evidência externa verificada** | Schmeling, Schrimpf e Todorov, "Crypto carry", **BIS Working Paper 1087** [4]: a seção de conclusões diz que **carry alto prevê quedas de preço futuras** e que o aumento do carry vem com seguro contra queda mais caro; atribui o carry a investidores pequenos alavancados que seguem tendência (**B**, instituição séria, working paper). Christin, Routledge, Soska e Zetlin-Jones, "The Crypto Carry Trade" (CMU, 2022) [5] estudam o lucro do carry na Binance 2020-08 a 2022-06, mas **não estimam** previsão de retorno Spot pelo funding: não serve como evidência para F2. Material de corretoras e blogs sobre "leverage flush" não conta como evidência |
| **Executável com 200 USDT?** | Sim (é só vender parte da posição para USDT), mas cada redução é uma operação; com poucas posições, ajustes pequenos podem cair abaixo de 5 USDT. Precisa de regra de passo mínimo |
| **Já testamos?** | Parcial. Funding entrou no D1/D2 como indicador **transversal** (qual moeda comprar), não como gestor de exposição no tempo. Nunca isolado |
| **Dados** | Funding 2019–2024 já coletado (TB-010-A). Métricas de open interest (`um_metrics`) existem no coletor, mas a cobertura de 2020–2024 **não foi confirmada**; se começarem tarde, a F2 fica só com funding |
| **Riscos honestos** | (1) Não é fonte nova de retorno: é outro freio de risco sobre o mesmo BTC, correlacionado com o D4. (2) Funding alto também aparece no início de altas longas (2020–2021): sair cedo pode custar muito retorno. (3) O C1 em execução vai expor publicamente a distribuição do funding 2020–2024; escolher limiar depois de ver isso contamina o pré-registro. (4) Poucos episódios independentes de "lotação" em 5 anos: o teste tem pouco poder estatístico |
| **Multiplicidade** | Média: limiar, janela e fração reduzida são três graus de liberdade. Precisa ser fixado por regra causal (percentil da própria série passada) e 1 configuração principal |

### F3 — Reversão de paridade em stablecoins (USDC/USDT, FDUSD/USDT e similares)

| Item | Conteúdo |
| --- | --- |
| **Hipótese econômica** | Stablecoins voltam a 1,00 porque arbitradores com acesso a emissão/resgate corrigem o desvio; quem compra o desconto fornece liquidez a quem foge em pânico |
| **Evidência externa verificada** | Lyons e Viswanath-Natraj, "What Keeps Stablecoins Stable?", NBER WP 27136 (publicado no *J. International Money and Finance*) [6]: arbitragem é o mecanismo principal; spreads de arbitragem caíram de ~70 para ~30 bps após a migração do Tether para Ethereum; prêmios passaram de 100 bps em março de 2020 (**B**) |
| **Por que não agora** | Desvios típicos (dezenas de bps) estão na mesma ordem do custo de ida e volta (30 bps na base). Os desvios grandes são **raros** (poucos episódios em 5 anos), então nenhum portão estatístico (DSR, nulo) tem poder. E o desvio grande às vezes **não volta** (perda total ou parcial do emissor; pares que deixaram de existir). Pagamento: ganhos pequenos frequentes com perda rara e grande, o pior perfil para 200 USDT |

### Descartadas nesta rodada (com motivo)

| Ideia | Motivo |
| --- | --- |
| Sazonalidade de hora do dia / dia da semana | Baur, Cahill, Godfrey e Liu, *Finance Research Letters* 31, 2019 [7]: anomalias de retorno por horário **não persistem**; o que persiste é volume. Hansen, Kim e Kimbrough (arXiv 2109.12142) [8]: a periodicidade forte é de **volatilidade e liquidez** (picos às 0h e 16h UTC; iliquidez ~30% maior na madrugada asiática na Binance), sem estratégia de retorno. Hora do dia já foi indicador no D1. **Uso útil:** regra de **execução** (evitar horas ilíquidas), não sinal |
| Grid trading / market making com ordens limitadas | É a F1 discretizada com giro alto. Com velas de 1 h não dá para simular fila e preenchimento de ordem limitada sem inventar resultado; precisaria de `aggTrades` e de modelo de fila. Só faz sentido depois de a F1 mostrar retorno de rebalanceamento positivo |
| Efeito de listagem/deslistagem | O efeito documentado (moedas novas caem depois da listagem) só se explora vendendo. Comprar no anúncio exige dado ponto-no-tempo de anúncios que os arquivos públicos não têm. O universo da H1 já exclui moedas com < 365 dias |
| Reversão transversal 4–6 semanas long-only | Evidência só long-short em moedas pequenas (Dobrynskaya); long-only perde metade do efeito e gira muito. A F1 captura a mesma reversão relativa de forma mais barata, em 2 ativos líquidos |
| Arbitragem triangular, market making de verdade | Latência e taxa de maker fora do alcance (TB-RES-002 §2) |
| Rendimento do caixa (Simple Earn em USDT) | Não é estratégia de negociação; é risco de contraparte e exige decisão de mandato do Owner (não é ordem Spot). Pode virar item da camada de caixa depois, nunca por inferência |
| Sinais de terceiros, robôs, livros sem regra objetiva | Sem auditoria de sobrevivência (TB-RES-002 §3, TB-RES-004 §7) |

---

## 5. Comparação e prioridade

| Critério | F1 mix constante | F2 freio por alavancagem | F3 paridade de stablecoins |
| --- | --- | --- | --- |
| Mecanismo diferente do já testado | **Sim** (côncavo, contrário à tendência) | Parcial (novo sinal, mesmo ativo e mesmo papel do D4) | Sim |
| Evidência externa | Teoria A/B; cripto só C | B (BIS) | B |
| Só Spot, sem nova permissão | Sim | Sim (dado de futuros só como informação, já previsto na D-012/D-025) | Sim |
| Cabe em 200 USDT com mínimo de 5 | **Sim, folgado** | Sim, com passo mínimo | Sim, mas perfil de cauda ruim |
| Giro e custo | Baixo | Baixo | Alto em relação ao ganho |
| Dados novos | Nenhum | Talvez `um_metrics` | Velas de pares de stablecoins |
| Código novo | Mínimo (estratégia no loop TB-011-D) | Pequeno | Pequeno |
| Graus de liberdade | 2 (pesos, banda), fixáveis por regra ingênua | 3 | 2, com poucos eventos |
| Poder estatístico em 2020–2024 | Médio (rebalanceamentos frequentes) | Baixo (poucos episódios) | Muito baixo |
| Dependência do C1 | Nenhuma | Alta (contaminação do limiar) | Nenhuma |

**Recomendação: pré-registrar a F1 primeiro.** Motivos: é a única candidata que traz um formato de pagamento oposto ao de tudo que já foi rejeitado, roda inteira no mandato atual, cabe com folga nos 200 USDT, não precisa de dado novo e reaproveita quase todo o TB-011. Se falhar, falha barato (N + 2) e encerra de forma limpa a pergunta "existe prêmio de rebalanceamento líquido em BTC/ETH Spot". Se passar, ela é a segunda fonte que o TB-RES-004 dizia faltar para uma carteira (D4/H1 convexas + F1 côncava), e a correlação entre elas passa a ser medida, não suposta.

**F2 fica em segundo**, a pré-registrar só depois do resultado do C1, com limiar fixado por regra causal e escrito antes de qualquer leitura dos números do C1 sobre distribuição de funding. **F3 fica arquivada como ideia** até haver forma de medir poder estatístico com poucos eventos.

**Expectativa honesta:** a F1 tem chance real de ser rejeitada. Em 2020–2024 o BTC dominou e o ETHBTC caiu, o cenário menos favorável para rebalancear entre os dois. A pergunta certa não é "bate o BTC?" (quase certamente não), e sim "o rebalanceamento adiciona retorno sobre o mesmo mix parado, depois dos custos, com queda controlada?".

---

## 6. Rascunho do pré-registro F1 (para o Owner aceitar ou ajustar antes de qualquer dado)

**Estado: PROPOSTA.** Só vira pré-registro válido com o aceite do Owner e o commit **antes** de qualquer execução, como foi com a H1 (D-041).

| Item | Regra proposta |
| --- | --- |
| Nome | TB-013-F1 — mix constante BTC/ETH/USDT com bandas |
| Ativos e pesos-alvo | BTCUSDT 1/3, ETHUSDT 1/3, USDT 1/3 (1/N ingênuo, sem otimização) |
| Gatilho | Verificação diária no fechamento UTC; rebalanceia **todos** ao alvo se algum peso estiver a mais de 25% relativos do alvo (fora de 25%–41,7%). Valor da banda fixado agora, não sobre os dados |
| Execução | Abertura da vela seguinte, via RiskEngine (D-018, reportado à parte como na D-042) e corretora simulada TB-011-C; operações abaixo de 5 USDT não são enviadas (registradas como recusa) |
| Capital | 10.000 USDT virtuais e verificação em 200 USDT (D-037) |
| Custos | Base 10 + 5 bps; estresses 20 + 15 e 40 + 35 bps |
| Janela | Medida 2020-01-01 a 2024-12-31 (igual ao D4 e ao C1, para correlação); juiz 2025–2026 selado; levar ao juiz é decisão separada do Owner |
| Configurações | 1 principal + 1 controle (mesmo mix, rebalanceamento mensal no 1º dia UTC); sensibilidades (bandas 15% e 40%, pesos 40/40/20) só reportadas, nunca escolhidas. N 87 → 89 |
| Benchmarks | Mesmo mix sem rebalancear (benchmark principal); BTC comprar-e-manter; D4 `sma50` BTC; H1 arquivada (só correlação) |
| Portões propostos (todos) | 1) retorno e Sharpe líquidos > 0 no custo severo; 2) **retorno de rebalanceamento** (principal − mix parado) > 0 no custo base **e** no severo; 3) queda máxima ≤ 60% da do BTC; 4) DSR ≥ 0,95 com o N acumulado; 5) retorno de rebalanceamento positivo em ≥ 60% dos semestres e nas duas metades (2020–2022, 2023–2024); 6) nulo: rebalanceamentos nas mesmas quantidades em datas aleatórias, p ≤ 0,05 para o retorno de rebalanceamento; 7) em 200 USDT, recusas por mínimo ≤ 5% dos rebalanceamentos |
| Medir e reportar (não é portão) | Correlação dos retornos diários e do excesso sobre o mix parado com BTC, D4 e H1, inteira e nos 10% piores dias do BTC |
| Reprovação | Falhar qualquer portão. Sem reajuste de pesos, banda, ativos ou janela sobre 2020–2024 |
| Reuso | `paper_loop.py` (TB-011-D), `ledger.py` (TB-011-B), `paper_broker.py` (TB-011-C), RiskEngine (TB-007-A/TB-009-A), DSR e nulo do TB-006-B/TB-010-B. Código novo: estratégia `CONSTANT_MIX` e benchmark do mix parado |

**Pontos que o Owner pode querer mudar antes de congelar:** incluir ou não USDT no mix (sem caixa a queda chega perto da do BTC); 2 ativos (BTC/ETH) ou mais (aumenta amplitude, mas reabre seleção de universo); se o RiskEngine D-018 entra nos portões ou fica à parte, como na H1.

---

## 7. Decisões do Owner

1. Aceitar a F1 como próxima família e quando rodá-la (sugestão: agora, porque não disputa a máquina com o C1 e usa só velas 1d já coletadas).
2. Aceitar ou ajustar os pontos da seção 6 antes do commit do pré-registro.
3. Confirmar que a F2 espera o resultado do C1.

**Próximo passo único:** com o aceite do Owner, commitar o pré-registro TB-013-F1 como documento próprio, antes de qualquer código ou dado.

---

## Limites

- Fontes conferidas pelo resumo, página do periódico ou PDF público; não reproduzi nenhum resultado externo. Em [3] as figuras são imagens e não foram lidas; os números citados são só os do texto.
- Não confirmei a cobertura de `um_metrics` em 2020–2024 nem a disponibilidade dos pares de stablecoins no arquivo público.
- Expectativas de correlação e de resultado são qualitativas; nada foi medido.
- Nada aqui é promessa de lucro, autorização operacional ou ampliação da D-001.

## Fontes

1. Hallerbach, "Disentangling rebalancing return", *Journal of Asset Management* 15(5):301–316, 2014: https://ideas.repec.org/a/pal/assmgt/v15y2014i5d10.1057_jam.2014.29.html
2. Cuthbertson, Hayley, Motson e Nitzsche, "What Does Rebalancing Really Achieve?", *International Journal of Finance & Economics* 21(3):224–240, 2016: https://ideas.repec.org/a/wly/ijfiec/v21y2016i3p224-240.html
3. Quantpedia, "Estimating Rebalancing Premium in Cryptocurrencies": https://quantpedia.com/estimating-rebalancing-premium-in-cryptocurrencies/
4. Schmeling, Schrimpf e Todorov, "Crypto carry", BIS Working Paper 1087: https://bis.org/publ/work1087.htm
5. Christin, Routledge, Soska e Zetlin-Jones, "The Crypto Carry Trade", 2022: https://www.andrew.cmu.edu/user/azj/files/CarryTrade.v1.0.pdf
6. Lyons e Viswanath-Natraj, "What Keeps Stablecoins Stable?", NBER WP 27136: https://www.nber.org/papers/w27136
7. Baur, Cahill, Godfrey e Liu, "Bitcoin time-of-day, day-of-week and month-of-year effects in returns and trading volume", *Finance Research Letters* 31:78–92, 2019: https://ideas.repec.org/a/eee/finlet/v31y2019icp78-92.html
8. Hansen, Kim e Kimbrough, "Periodicity in Cryptocurrency Volatility and Liquidity", arXiv 2109.12142: https://arxiv.org/abs/2109.12142
9. Internos: `docs/STATUS.md`, `docs/DECISIONS.md` (D-001 a D-042), ledger N = 87, TB-RES-002/003/004, `livros/FICHAS-ESTRATEGIAS.md` e `livros/CONCEITOS-PARA-A-PLATAFORMA.md` (pasta do projeto).
