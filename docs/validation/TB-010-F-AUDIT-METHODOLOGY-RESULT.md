# TB-010-F (auditoria) — Auditoria metodológica independente do motor de pesquisa TB-010

**Estado: EXECUTADO EM RUNTIME OFFLINE NA MÁQUINA DO OWNER (2026-12-06). Somente diagnóstico.** Não cria estratégia, não muda parâmetro nem critério, não grava no ledger, não abre 2025–2026, não conecta corretora. Não é validação de estratégia nem autorização operacional.

> **Nome:** o Owner pediu esta tarefa como "TB-010-F". Enquanto ela rodava, o pré-registro do D4 entrou em `develop` também com o ID TB-010-F ([D-033](../research/TB-010-F-D4-PREREGISTRATION.md)). Para não confundir, este documento usa **TB-010-F (auditoria)**.

## Base

- `develop` conferido ao vivo: `f5cc2f4` no início e `aac09ed` (resultado D4) no fim. O código auditado de D1/D1b (`research/tb010/{panel,features,evaluate}.py`, `run_tb010_d1*.py`, `src/trader_binance/{tb010_public_data,overfitting}.py`) é **idêntico** ao do HEAD de referência `e979cb9`. Os commits seguintes só acrescentam D2 e D4.
- Script: [`research/audit_tb010_f.py`](../../research/audit_tb010_f.py), commit `dad8ce8`. Ele usa uma cópia de `build_dataset` com dois interruptores de correção. Com os dois desligados, a cópia é **idêntica** à original (`audit_copy_identical_h24 = true`, também verificado em teste sintético).
- Dados: os mesmos do D1/D1b, sem novo download: `C:\TraderBinanceData\tb010`, conjunto `af34de6f…`, 322 moedas × 52.608 horas. Rodada com numpy 2.5.3 e Python 3.14.7, em 1.622 s. O relatório `C:\TraderBinanceData\reports\tb010-f-audit.json` (29.940 bytes, SHA-256 `184F2DCA…CD377A`) ficou fora do Git. Os números abaixo foram copiados dele.
- **Reprodução:** as 8 variantes D1b e as 12 D1 deram os mesmos Sharpe bruto e líquido, retorno total, giro, exposição e DSR publicados, até a última casa. O p do nulo D1b também bateu (0,001). Os resultados existentes são reproduzíveis.

## Conclusão

**Os resultados negativos de D1/D1b refletem principalmente falta de vantagem estatística suficiente depois de custos e múltiplas tentativas, somada a uma arquitetura de carteira sempre investida. Eles não são produto de distorção metodológica.** Encontramos seis defeitos reais, mas os de dados e causalidade mexem no Sharpe líquido do D1b em no máximo −0,05 e não mudam nenhum veredito. O único defeito de peso (DSR do D1) tornava o portão **mais duro**, não mais fácil. Com ele corrigido, o D1 continua reprovado (DSR máx. 0,77 < 0,95).

## 1. Problemas confirmados

| # | Problema | Evidência | Impacto medido |
| --- | --- | --- | --- |
| C1 | **Buracos de velas tratados como retorno zero + salto.** `_ffill` repete o último fechamento. O `r1` fica 0 dentro do buraco e, na volta, o retorno de várias horas é contado como uma observação de 1 h. `_rolling_std` conta esses zeros como observações válidas. | `research/tb010/features.py:40-44`, `:121-122`, `:59-66`, `:131`. Teste `test_return_after_hole_is_not_counted_as_one_hour` e `test_hole_does_not_create_zero_returns_in_volatility` (falham de propósito). | Em 24 h, nos pares elegíveis fora da amostra: `vol_168h` com buraco na janela em **5,9%** (3.176 de 53.837 pares, 113 decisões), `vol_24h` em 0,9%. `ret_1h` sobre mais de 1 h: **0** em 24 h e 168 h; 152 pares (0,05%) em 4 h. Sensibilidade D1b corrigida: Sharpe líquido −0,00 a −0,05; o maior efeito foi em `K5 faixa 15 vt60` (1,22 → 1,17). |
| C2 | **Elegibilidade usa t+1.** A moeda só é elegível se existir `open[t+1]`, que é desconhecido na hora da decisão. Como o ranking transversal das features é feito sobre o conjunto elegível, um buraco em t+1 de uma moeda muda as features de **todas**. O teste de vazamento atual multiplica o futuro por 3,7, mas nunca apaga uma vela, por isso não pegava esse caminho. | `features.py:158-162`, `:165-166`. Testes `test_decision_set_ignores_whether_hour_t_plus_1_exists` e `test_features_at_t_ignore_a_missing_candle_at_t_plus_1`. | Pares conhecidos na decisão e descartados por falta de t+1: **1** fora da amostra em 24 h (LUNAUSDT, 2022-05-13, volta só depois de mais de 168 h), **0** em 168 h e **26** em 4 h (3 decisões). Separando decisão de execução (a escolha sem preço fica em caixa), o Sharpe líquido do D1b muda de −0,01 a 0,00. |
| C3 | **DSR do D1 mistura escalas.** `sharpe_stats` dá Sharpe **por período**. O D1 juntou na variância dos testes os Sharpes de 4 h, 24 h e 168 h, que diferem por até √42. Isso inflou o SR0 esperado e derrubou o DSR de 24 h e 168 h. | `research/run_tb010_d1.py:115`, `:125`, `:134`; `src/trader_binance/overfitting.py:74-90`. Teste `test_pooling_horizons_inflates_the_dsr_benchmark`. | DSR publicado → DSR com testes da mesma frequência (mesmo N = 52): `h24_k5` 0,00 → **0,66**; `h24_k3` 0,00 → 0,53; `h168_k3` 0,15 → **0,77**; `h168_k5` 0,12 → 0,71. Continua abaixo de 0,95, então o D1 segue reprovado no portão 3. O D1b não é afetado: só tem 24 h e reproduz 0,55–0,86. |
| C4 | **Portão 7 remove a moeda errada.** A "moeda que mais contribuiu" sai do top-K simples da previsão, não dos pesos realmente mantidos (faixa, filtro BTC, meta de volatilidade). | `run_tb010_d1.py:103-114`. | Moeda diferente da maior contribuidora real em **6 de 12** variantes D1 (as 6 com filtro BTC) e **2 de 8** D1b (`K3 faixa 9`: removeu BTC, a real era ETH). Nenhum veredito muda: essas variantes já falhavam nos portões 3 e 4. |
| C5 | **Sem alternativa de caixa.** O alvo é o retorno **relativo** (desmediado entre as elegíveis), e a carteira compra sempre as K melhores, mesmo que todas as previsões absolutas sejam negativas. Só fica em caixa com menos de K elegíveis (nunca acontece com top-30) ou com o filtro BTC do D1. | `research/tb010/evaluate.py:74-77`, `:122-131`. Teste `test_top_k_is_fully_invested_even_when_every_prediction_is_negative`. | Exposição de 100% em todas as variantes D1b sem meta de volatilidade (79–83% com ela). Isso explica as quedas de 67% a 86%: o sinal escolhe entre moedas, mas não decide **se** deve estar no mercado. |
| C6 | **Sem motor de risco nem filtros da Binance no avaliador.** O `RiskEngine` (TB-007-A) não é importado em `research/`. Não há tamanho mínimo de ordem, passo de lote ou preço. | `grep RiskEngine research/` vazio; `evaluate.py:105-119` usa só pesos contínuos. | Não medido (exige integração). Com 200 USDT e K = 5 a posição é ~40 USDT, acima do mínimo típico de 5–10 USDT. O arredondamento de lote e o rebalanceamento fracionário (deriva de pesos) ficam sem modelagem. |

## 2. Hipóteses descartadas

- **Vazamento no walk-forward:** a purga de `(h + 1 + embargo)` horas cobre a janela inteira do alvo (`evaluate.py:90-94`), e o teste existente confirma.
- **Meta de volatilidade olhando o futuro:** `_vol_scale` usa apenas períodos cujo retorno já foi realizado na data da decisão (`evaluate.py:159-171`), coberto por teste.
- **Alvo NaN para elegível:** se `open[t+1]` existe, `close[t+1]` também existe, então o caminho de deslistagem sempre tem preço. Não há retorno "zero" escondido.
- **Viés de sobrevivência:** o universo de coleta vem dos 470 pares com deslistados (TB-006-F), e o caso LUNA aparece no painel.
- **Retornos de outros prazos (`ret_4h` a `ret_168h`) com início faltando:** 0 pares em 24 h e 168 h, e menos de 0,1% em 4 h.
- **Nulo aleatório inconsistente:** ele compara a seleção antes dos custos com o Sharpe bruto da mesma seleção sem escala, com o mesmo filtro e a mesma faixa (`evaluate.py:212-221`). É coerente com o que testa. Custos são cobrados nos portões 1 e 2.
- **Benchmarks:** BTC e pesos iguais usam os mesmos períodos e custos.

## 3. Problemas potenciais ainda não comprovados

| # | Hipótese | Evidência | Por que não foi medido |
| --- | --- | --- | --- |
| P1 | **Coleta depende do volume do próprio mês M.** Moeda top-50 em M, mas não em M−1, é coletada em M. | `src/trader_binance/tb010_public_data.py:510-536`; `examples/collect_tb010_public_data.py:67`. | 643 de 4.386 meses-moeda dependem só de M, mas cobrem apenas **506 de 53.837 (0,94%)** pares elegíveis fora da amostra. Esses pares entram tarde no mês (exigência de 90% de cobertura em 720 h) e podem favorecer moedas que "esquentaram". O efeito no retorno não foi isolado. |
| P2 | **`available_ms` não é preservado no painel.** Só `open_ms` vai para o painel, e a decisão em `grid + 1 h` executa no mesmo instante, ao preço de abertura de t+1 (latência zero). Velas com fechamento até 5 s atrasado são aceitas. | `panel.py:70-75`; `tb010_public_data.py:283-287`, `:313`; `features.py:3-6`, `:92`. | Já declarado (`ASSUMED_AT_TIMESTAMP_NOT_OBSERVED`, `IDEALIZED_NEXT_OPEN_FILLS`). Medir exige dados de livro ou de trades. Em 24 h o efeito esperado é pequeno; em 4 h, não. |
| P3 | **Sharpe bruto de 4 h inflado pelo vaivém entre compra e venda.** | Sharpe bruto de 1,75 em 4 h contra 1,41 em 24 h; preço de negociação, não melhor oferta. | Sem bid/ask histórico. |
| P4 | **Queda máxima subestimada.** É medida só nos fechamentos de período, não dentro deles. | `evaluate.py:226-231`. | Pequeno em 24 h; pode ser relevante em 168 h. |
| P5 | **Fronteira da coleta vira "deslistagem".** Uma posição que atravessa o mês em que a moeda deixou de ser coletada leva a penalidade de 2%. | 288 buracos de mais de 720 h no painel (fronteiras de coleta). | Exige top-30 no período sem ser top-50 no mês, o que deve ser raro. Não contado. |
| P6 | **Funding no mesmo milissegundo da decisão** (`side="right"`). | `features.py:99`. | É a taxa liquidada naquele instante. Latência zero, como em P2. |

## 4. Impacto nos resultados D1/D1b

| Variante D1b | Sharpe líquido publicado | Sem buracos | Elegibilidade causal | As duas | DSR publicado |
| --- | --- | --- | --- | --- | --- |
| K3 faixa 6 | 0,90 | 0,89 | 0,89 | 0,87 | 0,55 |
| K3 faixa 6 vt60 | 0,85 | 0,84 | 0,84 | 0,83 | 0,63 |
| K3 faixa 9 | 1,03 | 1,01 | 1,03 | 1,01 | 0,66 |
| K3 faixa 9 vt60 | 1,11 | 1,08 | 1,11 | 1,08 | 0,82 |
| K5 faixa 10 | 1,11 | 1,10 | 1,10 | 1,10 | 0,72 |
| K5 faixa 10 vt60 | 1,19 | 1,18 | 1,18 | 1,18 | 0,86 |
| K5 faixa 15 | 1,20 | 1,16 | 1,20 | 1,16 | 0,78 |
| K5 faixa 15 vt60 | 1,22 | 1,17 | 1,22 | 1,17 | 0,86 |

Sharpe do BTC no mesmo período: 1,05. Nulo das rodadas de sensibilidade: 200 sorteios, p = 0,005 em todas (o mínimo possível com 200). Quedas máximas corrigidas: 68–88%, praticamente iguais às publicadas.

**Leitura:** as correções de dados **reduzem** um pouco o resultado do D1b. Nenhuma variante passaria a ser aprovada; o DSR só cairia. No D1, a correção do DSR (C3) aumenta o DSR, mas nenhuma variante chega perto de 0,95.

## 5. Testes que precisam ser adicionados

Já entregues em [`research/tests/test_tb010_f_audit.py`](../../research/tests/test_tb010_f_audit.py), com dados sintéticos:

1. **Buracos de velas:** retorno sobre um buraco não pode ser contado como de 1 h, e a volatilidade não pode contar zeros dentro do buraco (`expectedFailure` até a correção).
2. **Retorno depois de interrupção:** a cópia corrigida descarta os retornos que atravessam o buraco.
3. **Elegibilidade sem futuro:** o conjunto de decisão e as features em t não podem mudar quando falta a vela t+1 (`expectedFailure`).
4. **Disponibilidade e execução separadas:** a escolha sem preço de entrada fica em caixa e não entra no treino.
5. **Ativo × caixa:** documenta que o top-K fica 100% investido mesmo com todas as previsões negativas. A família seguinte precisa de um teste em que o caixa vence.
6. **Escala do DSR:** juntar horizontes infla o SR0.

Ainda faltam, para a fatia de correção: (a) `available_ms` levado até o painel, com recusa de decisão antes dele; (b) integração do `RiskEngine` no avaliador vetorizado (tamanho por risco, travas, mínimo de ordem e passo de lote), com um teste em que a trava mensal zera novas entradas; (c) portão 7 calculado sobre os pesos mantidos; (d) DSR agrupado por frequência; (e) queda máxima dentro do período (P4).

## 6. Correções mínimas recomendadas

Uma fatia pequena, sem mudar parâmetros nem reabrir D1/D1b:

1. `features.py`: `r1` só entre fechamentos observados consecutivos; `ret_k` exige fechamento em t−k (C1).
2. `features.py`: separar `known` (decisão) de `executable` (preço em t+1); ranking sobre `known`; escolha sem execução fica em caixa (C2).
3. `run_tb010_d1.py`: `trial_sharpes` agrupados por frequência (ou Sharpe anualizado, com o mesmo cuidado no SR0) (C3), e portão 7 com os pesos de fato mantidos (C4).
4. Painel com `available_ms` (P2).
5. Tirar o `expectedFailure` dos quatro testes no mesmo PR.

O D2 usa o mesmo `build_dataset` e herda C1 e C2 com o mesmo efeito pequeno. O D4 usa preenchimento para frente apenas em BTC e ETH, onde os buracos são raros.

## 7. Recomendação para a próxima família

O sinal transversal tem habilidade real de **seleção** (p ≤ 0,005 contra o nulo, robusto às correções). O que falta é decidir **quanto** ficar no mercado. A próxima família deve tratar disso, não procurar outro seletor:

1. **Primeiro:** a fatia de correção acima, para que as famílias seguintes nasçam sem esses defeitos.
2. O **D4** (gestor de exposição BTC/ETH/caixa) rodou em paralelo a esta auditoria ([resultado](TB-010-F-D4-EXPOSURE-MANAGER-2020-2024-RESULT.md), D-034): 12/12 rejeitadas, mas com queda menor que a do BTC e DSR 0,97 na média de 50 dias. Ele usa só fechamentos diários de BTC/ETH e não depende de `build_dataset`, então C1, C2 e C4 não o afetam. O preenchimento para frente dele cobre buracos raros desses dois pares.
3. **Próxima família recomendada:** pré-registrar uma combinação de **seleção D1b × exposição tipo D4 (tendência decide quanto ficar no mercado) × RiskEngine**, com o caixa como alternativa explícita e filtros de ordem da Binance, contada no N. Ela junta as duas únicas evidências positivas do programa (habilidade de seleção e redução de queda). Não reotimizar faixa, K ou horizonte do D1b (D-030) nem a média do D4 (D-034). A decisão sobre abrir o juiz 2025–2026 continua sendo do Owner e não depende desta auditoria.

## Testes desta entrega

- Núcleo: 398 testes OK no Linux (CI). Na máquina do Owner, também 398 OK fora de `%TEMP%`. Dentro de `%TEMP%`, 15 testes do coletor recusam os caminhos de fixture, por causa da proteção `_forbid_temporary`. É artefato do ambiente, não defeito.
- Pesquisa: suíte anterior OK + 9 novos (5 OK, 4 `expectedFailure` documentando C1 e C2). `ruff check src tests examples research`: OK.

## Limites

`DIAGNOSIS_ONLY`, `NO_LEDGER_WRITE`, `SENSITIVITY_RUNS_ARE_NOT_CANDIDATES`, `SENSITIVITY_NULL_200_DRAWS`, `D1_RERUN_NULL_1_DRAW` (p do nulo do D1 não reavaliado aqui), `ASSUMED_AT_TIMESTAMP_NOT_OBSERVED`, `IDEALIZED_NEXT_OPEN_FILLS`, `TRADE_PRICE_NOT_BID_ASK`, `NO_RISK_ENGINE_IN_EVALUATOR`, `NO_EXCHANGE_FILTERS`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`. 2025–2026 continuam selados.
