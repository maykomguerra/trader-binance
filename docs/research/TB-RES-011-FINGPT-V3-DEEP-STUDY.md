# TB-RES-011 — Estudo profundo do FinGPT v3 (AI4Finance-Foundation/FinGPT)

**Origem:** pedido do Architecture Owner em 2026-12-20 ("busca profunda sobre FinGPT v3 e o repositório").
**Tipo:** pesquisa documental offline (D-024). Nada instalado, nenhum modelo baixado ou rodado, nenhum código copiado. N continua o mesmo.
**Antes:** o [TB-RES-008](TB-RES-008-AI-TRADING-DESK-20-REPOS-STUDY.md) (item 9) já classificou o FinGPT como "nenhuma utilidade agora", numa linha. Este estudo verifica essa conclusão no código e na literatura, sem repetir o resto do TB-RES-008.

**Fonte verificada:** `AI4Finance-Foundation/FinGPT@f45ebb2accc4f7d60359fa4e9966cf59a910af53` (commit de 2026-12-15), clonado e lido em 2026-12-20. Hugging Face não estava acessível desta sessão: cartões de modelo e do conjunto de dados foram lidos só por citação de terceiros.

## 0. Veredito

**Confirma o TB-RES-008: não adotar o FinGPT v3 no Trader Binance.** Quatro motivos, em ordem de peso:

1. **Não há onde aplicá-lo hoje.** O gargalo do sentimento é a falta de um arquivo de manchetes ponto-no-tempo (TB-ARCH-002 §5), e a D-056 pausou a busca de sinal. Um classificador melhor não resolve isso.
2. **O que ele classifica não é o que importa para preço.** O próprio repositório agora avisa que o modelo mede o tom do texto, não o impacto no mercado (§3.1). Em BTC, rótulos de sentimento linguístico acertam pouco a direção do preço (§4.2).
3. **Os números de destaque são frágeis.** Na receita publicada, as frases de teste de FPB e FiQA-SA estão dentro do treino (§3.2). TFNS e NWGI parecem limpos, e no NWGI o v3.3 já foi superado com folga.
4. **Custo e licença.** 13 bilhões de parâmetros exigem GPU de ~16 GB em 8 bits; o pacote depende da licença do Llama 2, não só da MIT (§5). O FinBERT (110 milhões, roda em CPU) cobre o mesmo papel de veto para o nosso caso.

Se um dia um filtro de notícias entrar, o caminho continua o do TB-RES-008: coleta própria para frente, FinBERT primeiro, A/B pelo comparador TB-015-A; FinGPT v3.3 só como segundo braço e só se houver GPU.

## 1. O que é o "FinGPT v3"

Série de adaptadores LoRA (camadas pequenas treinadas por cima de um modelo base congelado) para **classificação de sentimento** de notícias e tweets financeiros em inglês (negativo / neutro / positivo). Não prevê preço, não opera e não tem RLHF, apesar de o README citar RLHF como diferencial do projeto.

| Versão | Modelo base | Treino declarado | F1 ponderado declarado (FPB / FiQA-SA / TFNS / NWGI) |
| --- | --- | --- | --- |
| v3 | ChatGLM2-6B | LoRA FP16 | 0,734 (média "acadêmica") |
| v3.1 | ChatGLM2-6B | LoRA FP16, 1 × A100, 5,5 h | 0,855 / 0,850 / 0,875 / 0,642 |
| v3.2 | Llama 2 7B chat | LoRA, 1 × A100, 5,5 h | 0,850 / 0,860 / 0,894 / 0,636 |
| v3.3 | Llama 2 13B | LoRA 8 bits, 1 × RTX 3090, 17,25 h (~US$ 17) | 0,882 / 0,874 / 0,903 / 0,643 |

Comparações do README: GPT-4 0,833 / 0,630 / 0,808; FinBERT 0,880 / 0,596 / 0,733 / 0,538; ajuste fino da OpenAI 0,878 / 0,887 / 0,883. "Atualizado em 10/12/2023"; nenhum modelo novo de sentimento desde então.

Modelo publicado: `FinGPT/fingpt-sentiment_llama2-13b_lora` sobre `NousResearch/Llama-2-13b-hf` (cópia do Llama 2 por terceiros). Uso: prompt fixo `Instruction: What is the sentiment of this news? ... Input: ... Answer:`, decodificação gulosa.

## 2. Estado do repositório em 2026-12

- **Ativo, mas em manutenção, não em pesquisa.** Os commits de jul–dez/2026 são quase todos de um contribuidor externo: correções de bugs antigos, compatibilidade de dependências (Triton, `bitsandbytes`, `numpy<2`), Docker, documentação e detecção de spam em issues. Nenhum modelo, dado de treino ou benchmark de sentimento novo.
- **Mudanças de 2026 que importam para nós:**
  - `quantitative_sentiment.py` (set/2026): separa "sentimento linguístico" de "impacto quantitativo" (surpresa de lucro com limiar fixo de 5%, declarado "heurística, não sinal").
  - **Correção de look-ahead no Forecaster** (PR #281, out/2026): os dados fundamentalistas eram escolhidos pela data de fim do período, não pela data de publicação. É o mesmo erro que a nossa regra `published_at` da TB-ARCH-002 §5 evita; confirma que o código de dados do projeto não era causal até então.
  - `FinGPT_Forecaster/backtest.py` (nov/2026): backtest só com preço, semana a semana, relatando cobertura de resposta interpretável, acerto direcional e erro quadrático. Não há resultados publicados no repositório.
  - O README do Forecaster diz que **não há treinador RLSP validado**: o modelo liberado é só ajuste supervisionado.
- **Cripto:** o Forecaster aceita BTC, ETH, ADA, XRP, SOL, DOT, AVAX, DOGE e TRX (preço do Yahoo, notícias do Finnhub com chave), mas o adaptador foi treinado em Dow 30 (mai/2023–mai/2024). Não há modelo nem avaliação em cripto. O sentimento v3 não tem cripto no treino.
- **Pastas novas sem relação com o v3:** `finogrid/` (plataforma de pagamentos em stablecoin que usa o v3.3 como pontuador assíncrono de notícias) e `FinGPT_ForexIntelligence/` (estrutura de relatórios de câmbio).

## 3. Auditoria dos números do v3

### 3.1 O que o modelo mede

O README do v3 (2026) diz textualmente que o modelo pode classificar "EPS de US$ 2,11 contra consenso de US$ 1,90" como **neutro**, porque é uma frase factual. Ou seja: ele aprende o tom do redator, não a surpresa nem a reação do mercado. Os rótulos de FPB e FiQA foram dados por anotadores humanos lendo frases; os do NWGI, por GPT.

### 3.2 Treino e teste se sobrepõem em FPB e FiQA-SA

Lido em `fingpt/FinGPT_Sentiment_Analysis_v3/data/making_data.ipynb` (receita do conjunto de treino) e `fingpt/FinGPT_Benchmark/benchmarks/*.py` (avaliação):

| Conjunto | Treino (receita v3) | Teste (benchmark) | Leitura |
| --- | --- | --- | --- |
| FPB `sentences_50agree` | **todo** o conjunto, repetido 6× | `train_test_split(seed=42)['test']` do mesmo conjunto | as frases de teste estão no treino |
| FiQA-SA 2018 | **train + validation + test** concatenados, repetidos 21× | 22,6% da mesma concatenação (`seed=42`) | as frases de teste estão no treino |
| TFNS (tweets) | `train`, repetido 2× | `validation` | separado |
| NWGI | `train` | divisão de teste | separado; rótulos gerados por GPT |

Limite desta leitura: é a receita publicada na pasta do v3. Não foi possível abrir o conjunto `FinGPT/fingpt-sentiment-train` (76,8 mil linhas) no Hugging Face para confirmar que é exatamente o produto dela; a soma aproximada da receita (~89 mil) não bate, então pode ter havido outra versão. Indício a favor da sobreposição: uma avaliação independente ([arXiv 2507.08015](https://arxiv.org/abs/2507.08015)) mediu o v3.3 com F1 de 95,8 no FiQA-SA, muito acima do próprio README (0,874) e do GPT-4 (88), o que é típico de frases já vistas. **Conclusão segura:** os números de FPB e FiQA não servem como evidência de generalização; TFNS e NWGI são as únicas medidas aproveitáveis.

### 3.3 Avaliações independentes

- [arXiv 2507.08015](https://arxiv.org/abs/2507.08015) (2025): sentimento forte (FPB 87,6; FiQA 95,8), mas QA numérico fraco (ConvFinQA 28,5 contra 76 do GPT-4; FinQA 3,8 contra 69), resumo sem saída coerente, **previsão de movimento de ações em 45–53%** (próximo de moeda ao ar) e **viés de alta**, pior em quedas. Não discute contaminação. Tabelas com números inconsistentes entre si.
- [FinDPO, arXiv 2507.18417](https://arxiv.org/abs/2507.18417) (2025, Llama 3 8B com DPO): no NWGI, 0,833 contra 0,643 do v3.3; no FPB e TFNS o v3.3 fica um pouco acima (0,879 e 0,903 contra 0,865 e 0,872). O v3.3 não entrou no backtest deles. O backtest é de ações do S&P 500 (2015–2021), longo-curto diário; com 5 bps de custo o Sharpe cai de 3,41 para 2,03. Não é Spot cripto nem cabe em 100 USDT.
- [FinBen, arXiv 2402.12659](https://arxiv.org/abs/2402.12659): referência de benchmark amplo; inclui as mesmas bases FPB/FiQA, com o mesmo risco de sobreposição para modelos ajustados nelas.

## 4. Relevância para Spot cripto na Binance

### 4.1 Memorização

O Llama 2 foi pré-treinado com dados até set/2022 (ajustes até jul/2023, segundo a Meta). Para classificar manchetes de 2020–2022 em backtest, o modelo base pode "lembrar" o que veio depois; a TB-ARCH-002 §5.1 já proíbe esse uso. Para manchetes **coletadas por nós daqui para frente**, o risco de antecipação é baixo, porque o modelo é antigo. Esse é o único uso honesto, e é o mesmo do FinBERT.

### 4.2 Sentimento de texto e preço do BTC

[arXiv 2502.14897](https://arxiv.org/abs/2502.14897) (2025): rótulos de sentimento tradicional (FinBERT, CryptoBERT) acertam a direção do BTC em 8–15 dias com F1 de 17–28%; rótulos derivados do próprio preço, com contexto de mercado no prompt, chegam a 80–90%. Os Sharpe de até 5 que eles relatam não mencionam custos no trecho lido; tratamos como alegação, não evidência. A leitura útil é a mesma do §3.1: **tom de texto ≠ impacto em preço**, e o FinGPT v3 é um classificador de tom.

### 4.3 Encaixe na arquitetura

Na TB-ARCH-002, notícias entram só como **veto ou redução** (camada C4), nunca como gatilho, e precisam vencer uma ablação pré-registrada. O FinGPT v3 caberia ali como classificador alternativo ao FinBERT, nada além disso. Ele não cobre risco, execução, ledger nem estratégia.

## 5. Licença, dependências e custo

- **Código:** MIT (© 2024 AI4Finance Foundation). O TB-RES-008 registrou também a menção a "licença educacional".
- **Pesos:** o adaptador LoRA só funciona sobre o Llama 2 13B, que segue a *Llama 2 Community License* (uso comercial permitido com condições e política de uso aceitável), baixado de uma cópia de terceiros (`NousResearch`). As versões 3/3.1 dependem da licença própria do ChatGLM2. Conferir os cartões no Hugging Face antes de qualquer uso; não foi possível nesta sessão.
- **Dependências:** `torch`, `transformers`, `peft`, `accelerate`, `bitsandbytes`, `datasets`, `numpy<2`, `tushare`. Nada disso existe no Trader Binance; o núcleo usa só a biblioteca padrão (e `numpy` em `research/`).
- **Hardware:** inferência do 13B em 8 bits precisa de ~16 GB de VRAM; em CPU é impraticável para uso diário. O FinBERT roda em CPU.
- **Rede:** baixar pesos exige Hugging Face; o Forecaster exige chave Finnhub e Yahoo. Ambos contrariam "nenhuma conexão externa por default" sem uma exceção específica do Owner.

## 6. O que vale reaproveitar (como referência, sem copiar código)

| Item | Origem | Uso no Trader Binance |
| --- | --- | --- |
| Separar tom do texto e impacto quantitativo | `FinGPT_Sentiment_Analysis_v3/README.md`, `quantitative_sentiment.py` | Se a C4 existir, guardar os dois como campos distintos; nunca somar sem regra pré-registrada |
| Escolher dado pela data de publicação | PR #281 (`FinGPT_Forecaster/basics.py`) | Já é regra nossa (`published_at` + latência); serve de exemplo de defeito real em projeto conhecido |
| Relatar cobertura de resposta interpretável | `FinGPT_Forecaster/backtest.py` | Se algum braço do TB-015-A usar LLM, relatar a fração de respostas que não puderam ser lidas, além do resultado |
| Prompt fixo e decodificação gulosa | README do v3 | Requisito de reprodutibilidade já listado no TB-RES-008 §5 (hash do prompt, temperatura 0) |

## 7. Comparação rápida com as alternativas já estudadas

| Classificador | Tamanho | Roda em CPU | Treino com cripto | Risco de memória para frente | Situação no projeto |
| --- | --- | --- | --- | --- | --- |
| FinBERT (ProsusAI) | 110 mi | sim | não | baixo | candidato do TB-RES-008, depende da coleta |
| FinGPT v3.3 | 13 bi + LoRA | não | não | baixo | **não adotar** (este estudo) |
| FinDPO | 8 bi | não | não | baixo | sem pesos/código verificados |
| LLM comercial via API | — | — | — | depende do corte | exige rede e custo; TB-RES-008 §3 |

## 8. Limites

- Documento, sem execução. Nenhum número do FinGPT foi reproduzido aqui.
- A sobreposição do §3.2 foi lida na receita publicada; o conjunto de treino final no Hugging Face não foi aberto.
- As avaliações externas citadas não foram reproduzidas; números como relatados pelos autores.
- Nada aqui aprova estratégia, filtro, rede, chave ou operação.

## 9. Próximo passo

Nenhuma fatia nova. A frente continua a do STATUS (TB-016-A para frente e TB-019, D-056). Reabrir o tema só quando a coleta própria de manchetes ponto-no-tempo tiver amostra suficiente para um A/B pré-registrado, e então começar pelo FinBERT.
