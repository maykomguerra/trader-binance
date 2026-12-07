# TB-RES-006 — Estudo: machine-learning-for-trading (Stefan Jansen, 3ª edição)

**Natureza:** pesquisa documentada. A seção 7 registra a única fatia implementada a partir dele (D-047). Nada aqui autoriza operar; nenhuma estratégia nova foi rodada e o N não muda.
**Data:** 2026-12-07. **Baseline do Trader Binance:** `develop` @ `4ba5832`.

## 1. Fonte verificada

| Item | Valor |
| --- | --- |
| Repositório | [stefan-jansen/machine-learning-for-trading](https://github.com/stefan-jansen/machine-learning-for-trading) @ `9f1f645` (2026-12-04), 3ª edição. A 2ª edição (Zipline/Alphalens/pyfolio) está no branch `second-edition` |
| Conteúdo | 27 capítulos (dados, rótulos, features, modelos lineares, GBM, deep learning, fatores latentes, ML causal, backtest, carteira, custos, risco, RL, RAG, agentes, live, MLOps) + 9 estudos de caso que passam pelo mesmo funil |
| Licença | Código **MIT**. Texto do livro © Stefan Jansen. Arquivo de barras S&P 500 © AlgoSeek (fora da MIT) |
| Bibliotecas de apoio | `ml4t/diagnostic` @ `0e5c383` (MIT), `ml4t/backtest` @ `5823620` (MIT), `ml4t/engineer` @ `4049c29` (MIT), `ml4t/skills` @ `d15f42f` (Apache-2.0, receitas em Markdown) |
| Dependências | Pesadas: polars, pandas, pyarrow, scipy, scikit-learn, statsmodels, arch, pydantic, `pandas_market_calendars`, `ml4t-specs`; ~16 GB de ambiente; CUDA para GBM/DL no estudo cripto. Nosso núcleo é stdlib + numpy na pesquisa |

## 2. O que já temos (não repetir)

A mensagem central do livro ("o processo é a vantagem": fronteira de evidência, walk-forward, holdout de uso único, Deflated Sharpe) é o que o projeto já pratica:

- walk-forward com purga e embargo (TB-010-B); PSR, DSR e PBO por CSCV (TB-006-B); pré-registro, contagem N e juiz 2025–2026 selado (TB-010);
- ridge transversal (D1), programação genética (D2), filtro de tendência (D4), tendência multi-moeda (H1), nulo aleatório, estresse de custos;
- motor de risco independente, kill switch, ledger encadeado por SHA-256, corretora simulada (TB-007, TB-011).

O registro do livro (cada execução endereçada pelo hash da especificação) é equivalente ao nosso ledger de tentativas. Nada a adotar ali.

## 3. Evidência mais relevante: estudo de caso cripto

`case_studies/crypto_perps_funding`: 19 perpétuos USD-M da Binance, decisões a cada 8 h, 2020–2025, **direcional comprado/vendido com ML** (funding como feature e como fluxo de caixa). Resultado publicado no próprio notebook 19:

| Medida | Valor |
| --- | --- |
| Candidatas avaliadas | 2.807 (sinal, alocação, overlay de risco, 4 rótulos) |
| Escolhida | Elastic Net, rótulo de 24 h: Sharpe de validação 1,67; intervalo bootstrap 0,42 a 2,87; PSR p = 0,005 |
| Deflated Sharpe | negativo nas três contagens de K (bruto −2,49; Marchenko–Pastur −0,92; posto efetivo −0,99) |
| Rademacher Anti-Serum | −11,6 |
| Holdout 2024–2025 | **Sharpe −0,83, CAGR −44,8%, queda máxima −82%** |
| Custos × funding (validação) | funding recebido ≈ 22 mil; comissões ≈ 96 mil + slippage ≈ 24 mil (capital 100 mil) |

Leitura: todas as estatísticas não corrigidas diziam "funciona"; só a correção por multiplicidade antecipou o fracasso. É a mesma lição dos nossos D1, D1b e D2. Outros estudos de caso também caem no holdout (ações dos EUA: Sharpe do holdout 3,3 abaixo da validação; FX: 0,77 com intervalo cruzando zero).

Limites desta evidência: é derivativo e direcional (fora da D-001); **não testa** o carry neutro do nosso C1 (TB-RES-003), cujas 4 variantes `ALWAYS` têm 101% do resultado vindo do funding, não da direção. O holdout deles inclui 2025, janela do nosso juiz; foi lido só o agregado de uma estratégia diferente, sem dados por período.

## 4. O que é aproveitável (ideias, não decisões)

| # | Ideia | Origem | Valor para nós | Custo |
| --- | --- | --- | --- | --- |
| A | **Portões extras de multiplicidade:** Rademacher Anti-Serum (limite inferior válido sobre a busca inteira) e White's Reality Check/SPA, além de DSR e PBO | cap. 16; `ml4t/diagnostic/evaluation/stats/rademacher_adjustment.py`, `reality_check.py` (MIT) | Médio: segundo filtro independente do DSR na próxima família | Baixo: reimplementar em numpy, testes conferidos contra a biblioteca em dados sintéticos |
| B | **Triagem de feature antes do backtest:** IC por feature, quantis, decaimento e "tamanho do movimento × taxa" | cap. 7; notebook 05 do estudo cripto | Médio: o D1 venceu o nulo antes dos custos e morreu nos custos; uma triagem de custo de equilíbrio teria cortado antes | Baixo |
| C | **Custo de equilíbrio** (preço sozinho × preço + funding) | cap. 18; notebook 16 | Alto para o C1: relatório de quanto custo o carry suporta | Baixo, dentro do avaliador C1 |
| D | **K efetivo** (Marchenko–Pastur, posto efetivo) para contar tentativas correlacionadas | `effective_trials.py` | Baixo: nosso N bruto é mais conservador. Nunca usar para reabrir rejeições passadas | Baixo |
| E | Detecção de deriva e circuit breakers para o paper trading para frente | caps. 19 e 26 | Médio, mais tarde | Médio |
| F | Rótulos triple-barrier/trend-scanning, regimes por HMM, GBM (LightGBM) | caps. 7, 9, 12 | Baixo agora: nova família de ML aumenta N; no próprio estudo cripto o linear venceu o funil e ainda assim falhou | Médio/alto |

## 5. O que não serve

- Ações, opções, FX, futuros CME, SEC/EDGAR, ITCH: fora do escopo; parte com dados licenciados (AlgoSeek, ITCH).
- Live com IBKR/Alpaca/QuantConnect (cap. 25): sem Binance, e importar infraestrutura IBKR é vedado.
- RL de execução/market making, RAG de SEC, grafos de conhecimento, GANs sintéticos, deep learning de séries (GPU): custo alto, sem hipótese nossa.
- Perpétuos direcionais: derivativo, fora da D-001.
- **Dataset e artefatos do ML4T para cripto:** cobrem 2025 (juiz selado) e a coleta usa a API REST, não os arquivos de `data.binance.vision`. Não baixar.
- Importar as bibliotecas inteiras: dependências pesadas contra o núcleo stdlib/numpy. Preferir reimplementação estreita com atribuição MIT.

## 6. Recomendação (como ficou)

A proposta original era incluir A e C no C1 antes de rodá-lo. O C1 já tinha rodado (PR #78), então incluir portão novo depois de ver o resultado quebraria o pré-registro. Ficou assim (D-047):

1. **Reality Check (A) vira portão** a partir do próximo pré-registro, com o benchmark e o bloco declarados no próprio pré-registro. A F1 (D-043), já congelada, não muda.
2. **RAS (A) é só relatado**, nunca portão: com ~5 anos de dias, as margens fixas do limite já somam ~5,2 de Sharpe anual (escolha do Owner, 2026-12-07).
3. **No C1, A e C entram só como diagnóstico posterior** (`research/posthoc_tb_res003.py`); os vereditos da D-046 não mudam.
4. B (triagem por IC) entra quando houver feature nova; D, E e F ficam adiados.

## 7. Fatia implementada (D-047)

| Arquivo | O que faz |
| --- | --- |
| `research/multiplicity.py` | White's Reality Check com bootstrap estacionário (mesmos índices para todas as variantes) e Rademacher Anti-Serum do Sharpe por período. Reimplementado a partir das fórmulas; convenções conferidas contra `ml4t-diagnostic` @ `0e5c383` (MIT), `evaluation/stats/reality_check.py`, `bootstrap.py`, `rademacher_adjustment.py`. Sem código copiado; só numpy |
| `research/breakeven.py` | Custo de equilíbrio de primeira ordem a partir da decomposição do resultado: multiplicador dos custos que zera o resultado e que leva a 4% a.a., separando só preço × preço + funding |
| `research/posthoc_tb_res003.py` | Diagnóstico posterior do C1: custo de equilíbrio lido do relatório arquivado; com `--data-dir`, refaz as 12 rodadas base com o código congelado, exige o mesmo Sharpe arquivado e calcula Reality Check e RAS. Não escreve no ledger |
| `research/tests/test_multiplicity.py` | 16 testes sintéticos: bootstrap, ruído não significativo, borda real encontrada, benchmark subtraído, variante duplicada sem efeito, complexidade zero para colunas iguais, fórmula do RAS, identidade do custo de equilíbrio |
| `docs/research/data/TB-RES-003-posthoc.json` | Custo de equilíbrio das 12 variantes do C1 |

**Custo de equilíbrio do C1 (pós-teste, não é portão):**

| Variante | Veredito C1 | Custos (USDT) | Só preço (USDT) | Funding líquido (USDT) | k para zero | k para 4% a.a. |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `c1_btc_always_l1` | passou | 48 | −4 | 4.666 | 97 | 52 |
| `c1_btc_always_l2` | passou | 58 | −1 | 5.570 | 97 | 59 |
| `c1_btceth_always_l1` | passou | 59 | −8 | 5.039 | 85 | 48 |
| `c1_btceth_always_l2` | passou | 70 | −10 | 6.146 | 87 | 57 |
| `c1_btc_gated_l1/l2` | reprovada | 316–430 | 14–19 | 4.399–5.818 | 14 | 7–9 |
| `c1_top10_always_l2` | reprovada | 821 | −2.468 | 4.289 | 2,2 | −0,4 |

Leitura: as 4 aprovadas suportam custos ~50 vezes os do cenário base antes de cair abaixo de 4% a.a.; sem o funding, o ganho de preço é zero ou negativo. O risco do carry está no funding (regime) e na corretora (contraparte), não nos custos. Aproximação de primeira ordem: ignora o efeito de um patrimônio menor nas posições seguintes.

**Ainda pendente:** Reality Check e RAS do C1 precisam das séries diárias, que o relatório não guarda: rodar `posthoc_tb_res003.py --data-dir` na máquina do Owner (minutos, só reprodução, sem ledger).

**Limites:** `POST_HOC_NOT_A_GATE`, `FIRST_ORDER_BREAKEVEN`, `RAS_ASSUMES_INDEPENDENT_PERIODS`, `REALITY_CHECK_FAMILY_ONLY` (o Reality Check cobre as variantes da família; o N do programa continua no DSR), `NO_TRADING_AUTHORIZATION`.
