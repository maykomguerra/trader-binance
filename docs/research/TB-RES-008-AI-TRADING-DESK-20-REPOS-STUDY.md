# TB-RES-008 — Estudo: "mesa de operações com 20 repositórios + IA" e o A/B de filtro de IA

**Natureza:** pesquisa documentada (DOCUMENTED). Não decide, não instala nada, não roda estratégia e não muda o N (continua 89; 91 na rodada da F2).
**Data:** 2026-12-10. **Baseline:** `trader-binance/develop@ab9db23`. CODEX Trader não consultado nem alterado (nada aqui depende dele).
**Origem:** pedido do Architecture Owner (2026-12-08): estudar um post que lista 20 repositórios do GitHub e um método — rodar a mesma regra duas vezes, sozinha e com um filtro de IA, com os mesmos candles, taxas e dimensionamento, e mostrar as operações adicionadas, puladas e o custo dessas decisões, em datas fora da calibração.

## 0. Resumo

1. **O método do post é bom e já é quase o nosso.** A ablação "funil com e sem o veto" está escrita na TB-ARCH-002 (§4.1, camada C4), com nulo aleatório de mesma frequência (§4.2 item 3). O que falta é **uma ferramenta que compare duas execuções operação por operação** e mostre, com um clique, o que o filtro pulou e quanto isso custou. Essa é a recomendação principal (seção 5).
2. **Os 20 repositórios quase não acrescentam código ao Trader Binance hoje.** Dados (coletor `data.binance.vision` com checksum), motor de backtest, corretora simulada com filtros reais, ledger, motor de risco, paper trading offline e monitoramento já existem e estão validados offline. Nenhum dos 20 é adoção imediata; dois são candidatos a **filtro** (Kronos e FinBERT), alguns são referência, e a maioria não serve ao escopo Spot/Binance/offline.
3. **O ponto mais perigoso do post:** um filtro de IA (LLM ou modelo pré-treinado) testado em candles **anteriores ao fim do seu treino** não prova nada. O modelo pode ter "visto" o que aconteceu. A literatura mostra isso para LLMs ([Lopez-Lira, Tang e Zhu, 2025](https://arxiv.org/abs/2504.14765v2): "LLMs cannot be trusted for economic forecasts during periods covered by their training data"), e a TB-ARCH-002 §5.1 já proíbe LLM em notícias históricas no backtest. Para o nosso caso, **"datas fora da calibração" para um filtro de IA significa: depois de 2026-10-31 (nosso juiz) e depois do corte de treino do modelo**, ou seja, paper trading para frente.

## 1. Os 20 repositórios (verificados em 2026-12-10)

Fontes: página do repositório no GitHub e metadados do PyPI (versão e data de publicação). Estrelas são contexto, não prova de qualidade. "Atividade" = última versão publicada ou, quando não há pacote, sinais da página.

### 1.1 Dados de mercado e corretoras

| # | Repositório | O que é | Licença | Atividade | Utilidade real para o TB (Spot, offline, sem credenciais) |
| --- | --- | --- | --- | --- | --- |
| 1 | [ccxt/ccxt](https://github.com/ccxt/ccxt) | API unificada para 100+ corretoras (JS/Python/…) | MIT | ativo: `ccxt` 4.5.97 publicado em dez/2026; ~45k estrelas | **Baixa agora.** Nosso coletor usa os arquivos públicos `data.binance.vision` com `.CHECKSUM` e custódia por fonte (TB-005-G/L, TB-010-A), que é melhor que candles via API para reprodução. CCXT é SDK de negociação: instalar é vedado pelo AGENTS.md. Referência possível para o adaptador TB-008, só com mandato |
| 2 | [alpacahq/alpaca-py](https://github.com/alpacahq/alpaca-py) | SDK oficial da Alpaca (corretora dos EUA) | Apache-2.0 | ativo: 0.45.0 (nov/2026) | **Nenhuma.** Outra corretora, foco em ações dos EUA |
| 3 | [ib-api-reloaded/ib_async](https://github.com/ib-api-reloaded/ib_async) | Ponte Python para a Interactive Brokers | BSD-2-Clause | ativo: 3.1.0 (dez/2026) | **Nenhuma, e vedado:** importar infraestrutura IBKR é proibido pelo AGENTS.md |
| 4 | [alpacahq/alpaca-mcp-server](https://github.com/alpacahq/alpaca-mcp-server) | Servidor MCP que expõe a Alpaca a agentes | MIT | ativo (V2 reescrita) | **Nenhuma, e contrário às permissões:** o próprio README avisa que "pode colocar operações reais"; basta `ALPACA_PAPER_TRADE=false` |
| 5 | [OpenBB-finance/OpenBB](https://github.com/OpenBB-finance/OpenBB) | Plataforma de dados e pesquisa financeira | Apache-2.0 (pacote `openbb` 5.0.0) | ativo: 5.0.0 (out/2026); ~75k estrelas | **Baixa.** Agregador de provedores (muitos pagos ou com chave), forte em ações. Não traz nada para BTC/ETH Spot que o coletor próprio não tenha |

### 1.2 Indicadores, previsões e sentimento

| # | Repositório | O que é | Licença | Atividade | Utilidade real |
| --- | --- | --- | --- | --- | --- |
| 6 | [TA-Lib/ta-lib-python](https://github.com/TA-Lib/ta-lib-python) | Wrapper Python da biblioteca C TA-Lib (200+ indicadores) | BSD-2-Clause | ativo: 0.8.x (dez/2026); wheels com a lib C embutida, inclusive Windows | **Baixa, opcional.** Temos indicadores próprios em `Decimal` com teste de truncamento e de repintura no CI. Uso possível: **oráculo de teste** (comparar RSI/ATR nossos com os da TA-Lib) num teste de desenvolvimento, sem virar dependência do núcleo |
| 7 | [shiyu-coder/Kronos](https://github.com/shiyu-coder/Kronos) | Modelo de fundação para candles (tokenizador OHLCV + Transformer autorregressivo); mini 4,1M, small 24,7M, base 102,3M parâmetros abertos; scripts de fine-tuning | MIT (código; pesos no Hugging Face) | ativo; artigo [arXiv 2508.02739](https://arxiv.org/abs/2508.02739), AAAI 2026; ~44k estrelas | **Candidato a filtro, só para frente.** Roda em CPU nos tamanhos pequenos. Mas o artigo diz só "12 bilhões de observações de 45 bolsas", **sem datas de início e fim do pré-treino** e sem dizer se há cripto. Sem corte declarado, qualquer backtest antes da publicação dos pesos (ago/2025) é presumido contaminado. Exige `torch` (dependência pesada) |
| 8 | [ProsusAI/finBERT](https://github.com/ProsusAI/finBERT) | BERT ajustado para sentimento de frases financeiras (positivo/negativo/neutro) | Apache-2.0 **só para o código**; pesos e dados (Financial PhraseBank, TRC2 da Reuters) com termos próprios | parado: "projeto de estágio", "AS IS", sem releases | **Candidato a filtro de notícias, só para frente.** Modelo antigo (BERT, 2019), então o risco de "saber o futuro" de 2026 é baixo; o problema é outro: **não temos arquivo de notícias ponto-no-tempo**. Depende da coleta própria de notícias da TB-ARCH-002 §5. Termos dos pesos a conferir antes de usar |
| 9 | [AI4Finance-Foundation/FinGPT](https://github.com/AI4Finance-Foundation/FinGPT) | LoRAs de LLMs de 7–13B para tarefas financeiras | MIT ("licença educacional") | último anúncio datado: nov/2023 | **Nenhuma agora.** Modelos de 2023, pesados (GPU), foco em ações dos EUA/China; o problema de memorização vale integralmente |
| 10 | [AI4Finance-Foundation/FinRL](https://github.com/AI4Finance-Foundation/FinRL) | Aprendizado por reforço para trading | MIT | pacote `finrl` 0.3.7 publicado há ~2 anos | **Baixa.** RL em séries financeiras curtas tende ao excesso de ajuste; ML já é candidata de menor prioridade no TB-RES-007 |

### 1.3 Executar a estratégia e acompanhar cada execução

| # | Repositório | O que é | Licença | Atividade | Utilidade real |
| --- | --- | --- | --- | --- | --- |
| 11 | [freqtrade/freqtrade](https://github.com/freqtrade/freqtrade) | Bot cripto com backtest, dry-run, hyperopt e FreqAI | GPL-3.0 | ativo: 2026.11; ~57k estrelas | **Referência, sem cópia** (já P3 no TB-REUSE-001, GPL). Vale estudar os comandos `lookahead-analysis` e `recursive-analysis` como checklist dos nossos testes de truncamento. O `hyperopt` é o contrário da nossa disciplina de pré-registro |
| 12 | [hummingbot/hummingbot](https://github.com/hummingbot/hummingbot) | Formador de mercado e execução com conectores | Apache-2.0 | ativo: 20261118 | **Referência para o adaptador futuro** (já P2 no TB-REUSE-001). Formação de mercado com ~USD 200 e taxa de tomador não é estratégia viável |
| 13 | [jesse-ai/jesse](https://github.com/jesse-ai/jesse) | Framework cripto de backtest e otimização | MIT | ativo: 3.7.4 (dez/2026) | **Baixa.** Sobrepõe-se ao nosso motor; otimização de parâmetros sem DSR/PBO |
| 14 | [Lumiwealth/lumibot](https://github.com/Lumiwealth/lumibot) | Backtest e live com o mesmo código, várias corretoras | GPL-3.0 | ativo: 4.6.x (dez/2026) | **Nenhuma.** GPL, foco em ações/opções, nada que falte |
| 15 | [nautechsystems/nautilus_trader](https://github.com/nautechsystems/nautilus_trader) | Motor orientado a eventos (núcleo Rust), ordens, fills e taxas | LGPL-3.0 | ativo: 1.231; ~32k estrelas | **Referência** (já P3 no TB-REUSE-001: reconciliação). O post sugere rodar a regra nele; para nós a corretora simulada TB-011-C já modela filtros reais da Binance (conferidos com o `exchangeInfo` público, TB-008-A), fill no próximo open e taxas. Trocar de motor custaria mais que o ganho |

### 1.4 Camada de agentes

| # | Repositório | O que é | Licença | Atividade | Utilidade real |
| --- | --- | --- | --- | --- | --- |
| 16 | [TauricResearch/TradingAgents](https://github.com/TauricResearch/TradingAgents) | Equipe de agentes LLM (analistas, pesquisadores otimista/pessimista, trader, risco, gestor) sobre LangGraph; backtest por grade de datas | Apache-2.0 | ativo: v0.7.1 (out/2026) | **Referência de papéis, não de evidência.** A separação de papéis já existe aqui (estratégia ≠ risco independente ≠ execução). O backtest usa LLMs comerciais em datas passadas: memorização (seção 3). Dados de Yahoo/redes sociais, não ponto-no-tempo |
| 17 | [virattt/ai-hedge-fund](https://github.com/virattt/ai-hedge-fund) | Agentes "investidores famosos" para ações | MIT | ativo | **Nenhuma.** Ações e fundamentos, API de dados paga; "educacional, não opera" |
| 18 | [HKUDS/AI-Trader](https://github.com/HKUDS/AI-Trader) | Plataforma onde agentes publicam sinais e copiam operações (paper de USD 100 mil) | MIT | ativo (changelog jun/2026) | **Nenhuma.** A página não descreve controle de antecipação nem dados ponto-no-tempo; placar de desempenho não é evidência |
| 19 | [AI4Finance-Foundation/FinRobot](https://github.com/AI4Finance-Foundation/FinRobot) | Agentes para relatórios de análise de empresas | Apache-2.0 | ativo | **Nenhuma.** Análise de ações; não cita cripto |
| 20 | [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) | Orquestração de fluxos de agentes com estado | MIT | muito ativo: 1.3.1 (dez/2026) | **Baixa agora.** Útil só se houver vários agentes de IA em produção. Hoje o fluxo é determinístico (estratégia → risco → corretora simulada → ledger), e é melhor assim |

**Contagem:** 0 adoção imediata; 2 candidatos a filtro para frente (Kronos, FinBERT); 6 referência (CCXT, TA-Lib como oráculo de teste, Freqtrade, Hummingbot, NautilusTrader e os papéis do TradingAgents); o resto não serve ao escopo ou contraria as permissões.

## 2. O que o Trader Binance já tem e cobre o "passo a passo" do post

| Passo do post | No Trader Binance | Estado |
| --- | --- | --- |
| Baixar candles (CCXT/Alpaca) | Coletor público `data.binance.vision` + `.CHECKSUM`, custódia por fonte, 1h/1d, 322 moedas | RUNTIME_VALIDATED offline (TB-005-L, TB-010-A) |
| Rodar a regra num motor de eventos (Nautilus) | Motor `StrategySpec` (TB-006-A), avaliadores de pesquisa (TB-010-B), corretora simulada com filtros reais e fill no próximo open (TB-011-C) | RUNTIME_VALIDATED offline |
| Taxas e dimensionamento iguais | Custos base/adverso/severo da D-014; capital virtual 10.000 USDT e verificação em 200 USDT (D-037); mínimo de 5 USDT | IMPLEMENTED |
| Guardar a decisão e os dados que o agente tinha | `DecisionRecord` encadeado com `policy_sha256` e motivos (TB-009-B/C); diário diário encadeado (TB-009-A); ledger financeiro SHA-256 (TB-011-B) | IMPLEMENTED |
| Datas reservadas fora da calibração | Pré-registro antes dos dados, ledger de tentativas com N = 89, juiz de uso único; juiz 2025-01 a 2026-10 já gasto pelo C1 (D-048); daqui para frente o juiz é paper trading após 2026-10-31 (F2, §8) | DOCUMENTED + aplicado |
| Uma tela com P&L líquido, maior queda, taxas e operações | Página "Conta simulada" (`#/paper`), relatório relido do ledger (TB-011-E) | RUNTIME_VALIDATED offline |
| Abrir as operações puladas com um clique | **Não existe.** Hoje comparamos variantes por métricas agregadas, não operação por operação | **Falta (seção 5)** |
| Nulo: o filtro bate pular ao acaso? | Nulo aleatório de mesma frequência já é regra (TB-ARCH-002 §4.2 item 3; nulos dos portões) | IMPLEMENTED nos estudos |
| Excesso de ajuste | DSR com N acumulado, PBO, White's Reality Check como portão (D-047) | IMPLEMENTED |

## 3. O problema que o post não menciona: o filtro de IA "já viu" o passado

- **LLMs memorizam dados de mercado** anteriores ao corte de treino, e pedir "ignore o que veio depois" ou mascarar datas não resolve ([Lopez-Lira, Tang e Zhu, 2025](https://arxiv.org/abs/2504.14765v2); ver também [arXiv 2512.23847](https://arxiv.org/abs/2512.23847v1), teste de viés de antecipação em previsões de LLM). Um A/B com LLM sobre 2020–2024 mede memória, não habilidade.
- **Modelos de séries pré-treinados (Kronos)** têm o mesmo risco se o pré-treino cobriu as datas do teste. O artigo não publica as datas; tratar como contaminado até a publicação dos pesos.
- **Sentimento (FinBERT)** tem modelo antigo, mas precisa de manchetes com `published_at` confiável. Fontes revisam o passado (TB-ARCH-002 §5.1); só a coleta própria para frente, com hash, é ponto-no-tempo de verdade.
- **Nossos próprios olhos também contaminam:** o BTC de 2025-01 a 2026-10 já foi visto em agregado no juiz do C1 (caiu 17%). Por isso a F2 já usa paper trading para frente como juiz, e o mesmo vale aqui.

**Consequência:** para o Trader Binance, o A/B de filtro de IA é um experimento **para frente**. O histórico 2020–2024 serve só para engenharia (provar que a ferramenta compara certo), nunca para julgar a IA.

## 4. Como aplicar o A/B respeitando pré-registro e controle de excesso de ajuste

**Regra base (braço A):** uma regra já existente e congelada, com hash da especificação. Recomendado: a principal da F2 depois da rodada única, ou o `BUY_HOLD_BTC` do paper loop (TB-011-D) se a F2 for rejeitada. O braço A não é otimizado de novo.

**Filtro (braço B):** braço A + filtro que **só pode vetar ou reduzir** uma entrada (TB-ARCH-002: camadas só restringem; o risco continua independente e o filtro não o altera). Assim "operações adicionadas" ficam em zero por construção, e qualquer adição aparece como erro no relatório.

**Pré-registro, antes de qualquer decisão gravada:**

1. Modelo e versão exata: repositório@SHA, hash dos pesos, data de publicação dos pesos; para LLM, provedor, nome do modelo, corte de treino declarado, temperatura 0, hash do prompt.
2. Entrada do filtro: quais dados (ex.: 512 velas 1h até o fechamento de t), formato e hash da entrada gravados junto com a decisão.
3. Regra do veto fixa (ex.: Kronos-small prevê retorno mediano de 24 h < 0 → pula), **sem limiar ajustado**. Uma configuração principal; N sobe 1 (ou 2 com um controle).
4. Janela: começa no primeiro fechamento depois do merge do pré-registro, sempre após 2026-10-31 **e** após o corte de treino do modelo. Duração mínima e mínimo de entradas puladas fixados antes (proposta: ≥ 30 entradas puladas; abaixo disso o veredito é INCONCLUSIVE).
5. Mesmos candles, custos (D-014, três níveis), dimensionamento, corretora simulada e motor de risco nos dois braços; a ferramenta **recusa** comparar execuções cujos manifestos (hash dos dados, custos, filtros declarados, capital) diferem.
6. Portões: braço B melhora a queda máxima **sem** piorar o Sharpe líquido além do ruído (critério C4 da TB-ARCH-002); **vence o nulo** de pular ao acaso com a mesma taxa (p < 0,05); White's Reality Check contra o braço A (D-047); DSR com o N acumulado.
7. Uma rodada, sem segunda tentativa. Mudar modelo, prompt ou limiar é tentativa nova, com pré-registro próprio.

**O que o relatório mostra (o "um clique" do post):**

- Por operação do braço A: tomada ou pulada pelo B, motivo gravado, entrada do filtro (hash e resumo), P&L líquido da operação no braço A.
- **Custo das decisões:** soma do P&L das operações puladas com sinal invertido (perdas evitadas − ganhos perdidos), em valor fixo por operação e também no nível da carteira (pular muda o patrimônio e, portanto, o tamanho das operações seguintes; os dois números são mostrados).
- As 5 maiores operações puladas em cada direção (ex.: "evitou 3 perdas, mas pulou o maior ganho").
- P&L líquido, maior queda, total de taxas e número de operações dos dois braços lado a lado, e a distribuição do nulo.

**Poder estatístico, sem ilusão:** com decisões diárias, 6 meses dão poucas dezenas de entradas puladas. O resultado mais provável do primeiro ciclo é INCONCLUSIVE, e isso deve ser aceito como resposta, não motivo para afrouxar portões.

## 5. Recomendação priorizada

| Prioridade | O quê | Por quê | Custo/risco |
| --- | --- | --- | --- |
| **1** | **Comparador A/B de filtro** (`filter_ab`), operação por operação, no núcleo, com aba na UI "Conta simulada" | É a parte valiosa do post e a única que falta; serve para qualquer filtro (IA ou não), inclusive para ler a F2 (freio por funding é um filtro sobre o BTC) | stdlib, sem rede, sem modelo; reaproveita ledger, diário e relatório da TB-011 |
| 2 | Pré-registro do filtro Kronos-small para frente (sombra no paper loop, decisões gravadas no momento) | Único candidato de "previsão" com licença MIT, tamanho que roda em CPU e sem chave de API | Dependência `torch` isolada em `research/`; pesos com hash; só depois do comparador |
| 3 | Coleta própria de manchetes ponto-no-tempo (TB-ARCH-002 §5) e FinBERT como veto | Pré-requisito do sentimento; sem ela não há teste honesto | Fontes e termos a confirmar; meses até haver amostra |
| 4 | TA-Lib como oráculo de teste dos indicadores | Verificação cruzada barata | Só teste de desenvolvimento |
| — | Não adotar: Alpaca, Alpaca MCP, ib_async, OpenBB, FinGPT, FinRL, Jesse, Lumibot, ai-hedge-fund, AI-Trader, FinRobot; LangGraph/TradingAgents só como referência | Fora do escopo Spot/Binance, licença GPL, corretora errada, permissões contrárias ou evidência contaminada | — |

**Isto não muda a frente atual:** a rodada única da F2 na máquina do Owner continua sendo o próximo passo. O comparador é proposto como a tarefa seguinte, e pode ser feito em paralelo por ser só engenharia offline.

## 6. Próxima tarefa proposta (Definition of Ready)

**TB-015-A — Comparador A/B de filtro (offline, sem IA).**

- **Objetivo:** dado o braço A e o braço B de execuções do paper loop (TB-011-D) ou dos avaliadores de pesquisa, produzir o relatório da seção 4 e uma aba "A/B de filtro" na página `#/paper`.
- **Estado inicial:** `develop@ab9db23`; paper loop, ledger, diário e relatório da TB-011 RUNTIME_VALIDATED offline.
- **Reuso:** `paper_loop.py`, `ledger.py`, `daily_journal.py`, `paper_report.py`, `DecisionRecord`; nulo aleatório dos estudos existentes. Nenhum código externo.
- **Mudanças:** módulo `filter_ab.py` (casamento de operações por `client_order_id`/data, verificação de manifesto, custo das decisões nos dois níveis, nulo de pulo aleatório com a mesma taxa); exportação JSON; aba na UI com lista clicável de operações puladas.
- **Critérios de aceite:** recusa manifestos diferentes; filtro que pula tudo reproduz o caixa; filtro que não pula nada reproduz o braço A byte a byte; soma das contribuições = diferença de P&L em valor fixo; nulo determinístico com semente; qualquer operação "adicionada" é sinalizada.
- **Testes:** sintéticos no CI; demonstração em 2024 com um filtro já conhecido (D4 `sma50` sobre `BUY_HOLD_BTC`, rejeitado pela D-034) **só como prova de engenharia**: dados já usados, nenhum veredito novo, N inalterado.
- **Permissões e restrições:** sem rede, sem modelo de IA, sem dados de 2025–2026, sem credenciais, sem ordens. RUNTIME_VALIDATED offline no máximo.
- **Resultado esperado:** a ferramenta pronta para avaliar honestamente qualquer filtro para frente (Kronos, sentimento ou o próprio freio da F2).

## 7. Limites deste estudo

- Atividade e licença foram lidas das páginas dos repositórios e do PyPI em 2026-12-10, sem clonar código nem rodar testes. Contagens de estrelas são aproximadas.
- Licença de pesos de modelos (Kronos, FinBERT) não foi auditada; precisa ser conferida antes de qualquer uso.
- Nada aqui mostra que algum filtro de IA funciona. A hipótese só pode ser julgada para frente, com amostra que leva meses.
