# TB-RES-009 — Próxima família Spot depois da F2

**Data:** 2026-12-10 · **Estado:** DOCUMENTED (planejamento). S1 e a nova fonte de dado **aceitas pelo Owner em 2026-12-10 (D-054)**; o pré-registro válido é o [TB-018-S1](TB-018-S1-STABLECOIN-LIQUIDITY-PREREGISTRATION.md), que substitui o rascunho da seção 6 (mesmas regras, com fontes, folga de publicação e portão 0 detalhados). Não muda a frente única (TB-016-A) e não autoriza operar.
**Base:** `trader-binance/develop@6e85a3b`; D-001 a D-053; ledger N = 91; [TB-RES-005](TB-RES-005-NEXT-SPOT-FAMILY-PLAN.md), [TB-RES-007](TB-RES-007-NEXT-SPOT-FAMILY-AFTER-F1.md), [TB-RES-004](TB-RES-004-MULTI-STRATEGY-EVIDENCE-STUDY.md), [TB-017-A](TB-017-A-CAPITAL-100-USDT-STUDY.md); fichas e estudos dos livros (pasta do projeto, fora do Git).
**O que não foi feito:** nenhum dado de mercado lido ou calculado, nenhuma tentativa no ledger, nenhum código, nenhum acesso à Binance, nenhuma credencial. Só busca bibliográfica para conferir as fontes da seção 4.

---

## 1. Resposta curta

1. **Placar:** tendência (P1, D4, H1), momentum transversal (P4, D1, D1b, D2), reversão temporal e regras de livros (P2, P3), confluência (P5), rebalanceamento (F1), carry de funding (C1, juiz negativo) e freio por funding (F2) estão rejeitados. Todos usam **o preço ou o funding de cripto**; o único efeito estável é "menos queda com caixa", que o D4 já entrega e o TB-016-A mede para frente.
2. **Recomendação: S1, freio por liquidez de stablecoins.** Ficar em BTC quando a oferta agregada de USDT + USDC cresceu nos últimos 28 dias (dinheiro novo entrando em cripto) e em USDT quando encolheu. É a única hipótese restante que (a) usa um dado **nunca tocado pelo projeto**, logo 2020–2024 não está contaminado para esse sinal, (b) gira pouco, (c) só compra ou vende BTC inteiro e cabe em 100 USDT.
3. **Expectativa honesta: baixa.** A literatura é dividida: Kristoufek (2021) acha que a emissão **reage** ao preço. Se for só isso, o S1 é um D4 atrasado; por isso há um portão que reprova a família se o estado dela coincidir com o do D4 em mais de 80% dos dias.
4. **Custo:** N de 91 para 93 (principal + controle). O primeiro portão é só de **qualidade do dado** e roda sem olhar retorno; se falhar, a família morre sem gastar N.
5. **Juiz:** paper trading para frente após aprovação, nunca 2025–2026 (preços de BTC desse período já foram vistos no juiz do C1).

---

## 2. Restrições que toda candidata precisa cumprir hoje

| Restrição | Fonte | Consequência |
| --- | --- | --- |
| Só Spot, sem margem, futuros, alavancagem ou venda a descoberto | D-001 | dado de derivativo ou externo só como informação |
| Capital planejado ~100 USDT; `NOTIONAL` mínimo 5 USDT; `LOT_SIZE` de BTC | D-053, TB-017-A, TB-008-A | poucas posições; o TB-017-A mostrou que comprar/vender BTC inteiro em 100 USDT não sofre recusa e o arredondamento custa −0,15 a −0,37 p.p. |
| Custos base 10 + 5 bps por lado; estresses 20 + 15 e 40 + 35 | D-014, TB-010 | ida e volta custa 30 bps na base; giro alto mata qualquer sinal fraco |
| Medida 2020–2024 já muito usada para preço de BTC/ETH | D-036, D-050 | N cresce; juiz tem de ser para frente |
| White's Reality Check obrigatório; RAS só relatado | D-047 | portão em todo pré-registro novo |
| Funding: nova tentativa só com hipótese nova | D-051 | funding fica fora desta rodada |

---

## 3. Candidatas consideradas (uma linha cada para as descartadas)

| Candidata | Veredito e motivo |
| --- | --- |
| **S1 — liquidez de stablecoins como freio do BTC** | **Recomendada** (seções 4–6). |
| Funding negativo como sinal de compra (capitulação) | Descartada: funding já usado em D1, D2, C1 e F2 e visto no juiz; F2 mostrou funding alto nas maiores altas; evidência só C. |
| Compra após queda extrema (sobrerreação) | Descartada: evidência contraditória (Caporale e Plastun acham momentum, não reversão, depois de queda extrema no BTC) e P2 de reversão já rejeitada. |
| Reversão transversal de 4–6 semanas (H3) | Descartada: fontes long-short em moedas pequenas; long-only em muitas moedas não cabe em 100 USDT (a H1 teve 40.379 recusas em 200). |
| Sazonalidade de hora/dia da semana | Descartada: o efeito de retorno não persiste (Baur et al., 2019, TB-RES-005) e duas trocas por semana custam ~15% a.a. na base. |
| Paridade de stablecoins (F3) | Descartada: poucos eventos, ganho por evento abaixo de 1 USDT em 100 USDT e risco de cauda do emissor. |
| Vol-alvo sem tendência ou CPPI | Descartada: vol-alvo já rejeitada no P1; CPPI tem pagamento convexo igual ao do D4. |
| Nova família de ML | Descartada: aumenta o N sem mecanismo; no caso cripto do próprio livro de ML o holdout perdeu 45% a.a. (TB-RES-006). |
| Ciclo do halving | Descartada: um evento só na janela 2020–2024. |
| Não abrir família agora | Alternativa legítima e barata: o TB-016-A segue sozinho, mas não testa nada novo. |

---

## 4. S1: hipótese, evidência e por que não repete o reprovado

**Hipótese econômica.** USDT e USDC são o caixa de entrada do mercado cripto: dinheiro novo vira stablecoin antes de comprar BTC, e resgate de stablecoin é dinheiro saindo. Oferta agregada crescendo em 4 semanas = liquidez entrando; encolhendo = liquidez saindo (exemplo qualitativo conhecido: a contração depois do colapso da Terra em 2022). Ficar em caixa quando a liquidez sai deveria cortar parte da cauda esquerda.

**Evidência externa (conferida pelos resumos):**

| Fonte | O que diz | Força para nós |
| --- | --- | --- |
| Griffin e Shams, "Is Bitcoin Really Untethered?", *J. Finance* 75(4), 2020 [1] | Fluxos de Tether vieram depois de quedas e coincidiram com grandes altas do BTC em 2017–2018; leitura de manipulação (oferta), não de demanda | **B**: periódico de topo, mas período e mecanismo (um único agente) específicos |
| Ante, Fiedler e Strehle, *Finance Research Letters* 41, 2021 [2] | 565 emissões de 7 stablecoins (abr. 2019 a mar. 2020): mercado em queda na semana anterior e retorno anormal positivo nas 24 h em torno da emissão; vários subgrupos não significativos | **B/C**: um ano de amostra, horizonte de horas |
| Kristoufek, *Finance Research Letters* 43, 2021 [3] | Emissão **reage** ao preço dos outros criptoativos, não o move | **B, contra**: sugere que o sinal é atrasado |

Leitura: não há evidência de que **crescimento de 28 dias** da oferta prevê o BTC; há evidência de que emissões coincidem com o preço e possivelmente o seguem. A família só vale se mostrar algo **além** do D4, e isso é um portão, não um relatório.

**Por que não repete o reprovado:**

- O sinal não vem de preço, volume ou funding de cripto (todas as famílias anteriores vieram daí); vem do balanço dos emissores, nunca usado no projeto.
- Não é rebalanceamento (F1) nem tendência sobre preço (D4/H1/P1): o estado é decidido pela variação de oferta. Se, mesmo assim, ele coincidir com o D4 `sma50` em mais de 80% dos dias, é tendência disfarçada e a família é reprovada (portão 8).
- Não usa futuros (F2/C1) e não amplia a D-001.

**Dados disponíveis.** Nenhum hoje. Precisa de uma série diária pública da oferta circulante de USDT e USDC em todas as redes, 2019–2024 (aquecimento em 2019). Fontes candidatas, **ainda não conferidas** (endpoint, licença, cobertura de redes, revisões): DefiLlama (stablecoins) e Coin Metrics Community. Coleta seria nova CLI de download anônimo com opt-in, no padrão da D-012 e fora de `src/`; dados públicos entram na delegação D-024, mas a CLI é código novo e não faz parte deste documento. O que já existe e é reaproveitado: velas 1d de BTCUSDT 2019–2024 (P4/H1/F1/F2), simulador alvo 0/1 e D4 (`research/tb012/h1.py`, usado na F2), Reality Check e RAS (`research/multiplicity.py`), DSR (`trader_binance.overfitting`), corretora simulada TB-011-C, cenário `INITIAL_100` (TB-017-A), ledger.

**Riscos de dado (por isso o portão 0):** emissão autorizada mas não emitida confundida com oferta circulante; redes novas entrando na série (salto artificial); revisões retroativas do fornecedor; data do dado diferente da data em que ele estaria disponível. Regra: usar o valor do dia d só a partir de d+1 00:00 UTC.

---

## 5. Viabilidade com 100 USDT em BTC

- A carteira só alterna entre 100% BTC e 100% USDT: a ordem é sempre ~100 USDT, 20× o mínimo de 5 USDT. O TB-017-A já mediu esse formato (BUY_HOLD_BTC e D4) em 100 USDT sem nenhuma recusa.
- Giro esperado baixo (crescimento de 28 dias muda de sinal poucas vezes por ano); o portão 7 limita a média a 12 trocas de estado por ano (~3,6% a.a. de custo base no pior caso), e o relatório mostra o custo em 100 USDT e em 10.000.
- Arredondamento de `LOT_SIZE` pela calculadora do TB-017-A; filtros do snapshot TB-008-A.

---

## 6. Rascunho de pré-registro (TB-018-S1), para aceite do Owner

| Item | Regra proposta |
| --- | --- |
| Ativo | BTCUSDT Spot; o resto em USDT |
| Sinal | S(t) = oferta circulante agregada USDT + USDC no fim do dia t−1 dividida pela do fim do dia t−29, menos 1 (28 dias, 4 semanas inteiras). Decisão às 00:00 UTC do dia t |
| Regra | Exposição 100% BTC se S(t) ≥ 0; 0% (USDT) se S(t) < 0. Limiar zero por definição econômica (entrada × saída líquida), sem varrer. Dado faltante: mantém o estado anterior |
| Execução | Abertura seguinte pela corretora simulada TB-011-C; `LAB_10000` para as métricas, `INITIAL_100` para o portão 7 |
| Principal | Comprar-e-manter BTC com o freio S1 |
| Controle | D4 `sma50` BTC × freio S1 (o S1 melhora o D4?) |
| N | 91 → 93. Sensibilidades (14 ou 56 dias, só USDT, limiar ≠ 0) **não** são rodadas |
| Janela | Medida 2020-01-01 a 2024-12-31; 2019 só aquecimento; 2025–2026 não usados |
| Custos | Base 10 + 5 bps; estresses 20 + 15 e 40 + 35 bps |
| Benchmarks | BTC comprar-e-manter (benchmark do Reality Check); D4 `sma50` BTC |
| **Portão 0 (dado, antes de qualquer retorno)** | Duas fontes independentes; cobertura ≥ 99% dos dias 2019–2024; sinal de S(t) igual nas duas fontes em ≥ 95% dos dias; nenhum salto diário > 10% sem evento documentado. Falhou: família arquivada **sem** consumir N |
| Portões sobre a principal (todos) | 1) retorno e Sharpe > 0 no custo severo; 2) Sharpe líquido (base) maior que o do BTC **e** queda máxima ≤ 80% da do BTC; 3) DSR ≥ 0,95 com N = 93; 4) White's Reality Check contra o BTC, bootstrap estacionário, bloco médio de 20 dias, 2.000 sorteios, p < 0,05; 5) nulo de episódios deslocados (série de estados deslocada circularmente, 1.000 sorteios), p ≤ 0,05; 6) ≥ 8 episódios em caixa e Sharpe acima do BTC nas duas metades (2020–2022, 2023–2024); 7) zero recusas por mínimo em `INITIAL_100` e ≤ 12 trocas de estado por ano em média; 8) estado diário igual ao do D4 `sma50` BTC em ≤ 80% dos dias |
| Relatar (não decide) | Controle × D4; RAS; correlação com BTC e D4; defasagem média entre a virada do S1 e a do D4; retorno perdido em caixa; episódios e duração |
| PBO | Não se aplica (uma configuração) |
| Reprovação | Qualquer portão falho: arquivar como está, sem outra janela, limiar, stablecoin ou fonte; sem juiz |
| Juiz | Se passar: braço adicional em paper trading para frente, com período e critérios fixados antes de começar; nunca 2025–2026 |

---

## 7. Decisões do Owner

1. Aceitar a S1 como próxima família (ou não abrir família agora e deixar só o TB-016-A rodar).
2. Aceitar a nova fonte pública de dado (stablecoins) e a CLI de coleta anônima com opt-in, fora de `src/`.

**Próximo passo único:** com o aceite, conferir as duas fontes (endpoint, licença, cobertura) e commitar o pré-registro da seção 6 como documento próprio, antes de qualquer código ou dado.

## Limites

- Fontes [1] a [3] lidas pelo resumo; nenhum resultado externo reproduzido. Nenhuma delas testa a regra de 28 dias.
- Fontes de dado de stablecoins não conferidas; o desenho pode mudar no pré-registro se a cobertura não existir.
- Nada aqui é promessa de lucro, autorização operacional, ampliação da D-001 ou mudança do TB-016-A.

## Fontes

1. Griffin e Shams, "Is Bitcoin Really Untethered?", *Journal of Finance* 75(4):1913–1964, 2020: https://econpapers.repec.org/RePEc:bla:jfinan:v:75:y:2020:i:4:p:1913-1964
2. Ante, Fiedler e Strehle, "The influence of stablecoin issuances on cryptocurrency markets", *Finance Research Letters* 41, 2021: https://ideas.repec.org/a/eee/finlet/v41y2021ics1544612320316810.html
3. Kristoufek, "Tethered, or Untethered? On the interplay between stablecoins and major cryptoassets", *Finance Research Letters* 43, 2021: https://ideas.repec.org/a/eee/finlet/v43y2021ics1544612321000726.html
4. Internos: `docs/STATUS.md`, `docs/DECISIONS.md` (D-001 a D-053), TB-RES-004/005/006/007, TB-017-A, resultados TB-014-F2 e TB-013-F1.
