# TB-RES-007 — Próxima família Spot depois do carry e da F1

**Data:** 2026-12-07 · **Estado:** DOCUMENTED (planejamento). Não é decisão nem pré-registro válido; a seção 5 é um **rascunho** que só vale com o aceite do Owner e o commit antes de qualquer dado. Não muda a frente única e não autoriza operar.
**Base:** `trader-binance/develop@7662a82`; D-045 a D-049; ledger N = 89; [TB-RES-005](TB-RES-005-NEXT-SPOT-FAMILY-PLAN.md) (candidatas F1–F3), [TB-RES-006](TB-RES-006-ML4T-STUDY.md) (Reality Check obrigatório, D-047).
**O que não foi feito:** nenhum dado lido ou calculado, nenhuma tentativa no ledger, nenhum acesso à Binance. Juiz 2025–2026 selado para qualquer família nova.

---

## 1. Resposta curta

1. **Placar no Spot BTC/ETH:** tendência (convexa) rejeitada várias vezes; rebalanceamento (côncavo, F1) rejeitado; carry de funding arquivado no juiz (D-048). Momentum transversal, reversão, confluência e ML também rejeitados. O único efeito que aparece em todos os estudos é **menos queda com caixa**, nunca retorno a mais.
2. **Recomendação: F2, freio por alavancagem lotada** — ficar em USDT quando o funding do perpétuo de BTC está extremamente alto em relação ao próprio passado. Usa futuros **só como informação** (D-001 intacta), tem a melhor evidência externa entre as que sobraram (BIS: carry alto prevê quedas), é ex ante (o D4 só reage depois da queda), usa dado já coletado e cabe no Spot com qualquer capital.
3. **Expectativa honesta:** é um freio de risco sobre o mesmo BTC, não uma fonte nova de retorno. A chance de passar nos portões é baixa: em 2020–2021 o funding ficou alto durante as maiores altas, e sair nessas horas custa muito retorno.
4. **Juiz:** o funding de 2025–2026 já foi visto em agregado no juiz do C1 (D-048). Proponho que o juiz da F2, se ela passar, seja o **paper trading para frente** com dados posteriores a 2026-10, e não 2025–2026.

---

## 2. Candidatas consideradas

| Candidata | Hipótese | Evidência externa verificada | Spot, sem nova permissão? | Já testado? | Veredito |
| --- | --- | --- | --- | --- | --- |
| **F2 — freio por funding alto** | Funding alto = comprados alavancados lotados; quedas pequenas viram liquidações em cascata. Sair antes reduz a cauda esquerda | **B**: Schmeling, Schrimpf e Todorov, "Crypto carry", BIS WP 1087 (carry alto prevê quedas de preço) [1] | Sim (funding só como sinal) | Não isolado: funding entrou no D1/D2 como indicador **transversal**; o C1 o usou como **retorno** | **Recomendada** |
| Compra após sobrerreação (queda extrema de 1 dia) | Provisão de liquidez a vendedores forçados | **C**: Borgards e Czudaj, *JIFMIM* 65, 2020 [2] (sobrerreações frequentes, estratégia lucrativa no resumo); Caporale e Plastun, WP Brunel 1917, 2019 [3] (no BTC, depois de queda extrema há **momentum**, não reversão; sem custos) | Sim | Parcial: P2 (reversão temporal diária) rejeitada | Evidência contraditória, efeito de curto prazo come custo; não agora |
| Memecoins Spot (D-045) | Preferência por loteria: moedas com retorno máximo alto | **B**: Ozdamar, Akdeniz e Sensoy, *Financial Innovation* 7, 2021 [4]: MAX alto prevê retorno **maior**, mas em carteira long-short semanal de decis | Sim | Em parte: D1 em 322 moedas (com memecoins líquidas) e P4 transversal rejeitados | Mesma família do momentum transversal já rejeitado; sem ângulo novo |
| F3 — paridade de stablecoins | Liquidez a quem foge em pânico | **B** (TB-RES-005) | Sim | Não | Poucos eventos, risco de cauda do emissor: continua só ideia |
| Nova família de ML (rótulos triple-barrier, GBM) | — | TB-RES-006: no caso cripto do próprio livro, o holdout perdeu 45% a.a. | Sim | D1/D1b/D2 | Não: aumenta o N sem hipótese econômica nova |

---

## 3. Por que a F2, e o que ela não é

- **Mecanismo diferente do D4:** o D4 sai depois que o preço cai abaixo da média; a F2 sai **antes**, quando a alavancagem fica lotada. Se a F2 só repetir o D4, o controle (seção 5) mostra isso.
- **Dado pronto:** funding USD-M de BTCUSDT 2019-09 a 2024-12 já está na máquina do Owner (TB-010-A, conjunto `af34de6f…`), e o código de leitura e o sinal de 7 dias já existem (`research/tb_res003/carry.py`, `funding_signal`). As velas 1d de BTC são as do P4/H1/F1.
- **Cabe em 200 USDT:** só entra ou sai de BTC inteiro; nunca uma ordem menor que 5 USDT.
- **Não é** fonte de retorno descorrelacionada (continua sendo BTC ou caixa), **não é** autorização para usar futuros e **não reabre** o C1.

---

## 4. Riscos de sobreajuste e multiplicidade

- **Graus de liberdade:** janela do funding, limiar e regra de volta. Fixo um de cada, por regra causal sem olhar dados: média de 7 dias (a mesma do C1), percentil 90 da própria série passada, volta abaixo do mesmo percentil. Nada é varrido.
- **Poucos episódios:** cinco anos podem ter só uma dúzia de períodos de funding extremo. Por isso há portão de número mínimo de episódios e o nulo desloca os próprios episódios no tempo.
- **Contaminação:** o funding de 2020–2024 já foi usado (D1, D2, C1), e o de 2025–2026 foi visto em agregado no juiz do C1. A janela de medida não é virgem: o N cresce e o juiz passa a ser o futuro.
- **D-047:** White's Reality Check como portão, com benchmark e bloco declarados abaixo; RAS só relatado.

---

## 5. Rascunho de pré-registro (TB-014-F2), para aceite do Owner

| Item | Regra proposta |
| --- | --- |
| Ativo | BTCUSDT Spot; o resto em USDT |
| Sinal | f7(t) = soma das taxas de funding do perpétuo BTCUSDT com `fundingTime` em [t − 7 dias, t), × 365/7 (mesma função do C1). Decisão às 00:00 UTC |
| Limiar | p90(t) = percentil 90 de f7 nos dias anteriores a t, até 365 dias, mínimo de 90 dias de histórico (expansivo até completar 365) |
| Regra | Exposição 0% (USDT) se f7(t) ≥ p90(t); 100% em BTC caso contrário. Sem funding disponível: mantém o estado anterior. Execução na abertura seguinte pela corretora simulada TB-011-C, 10.000 USDT virtuais e verificação em 200 USDT |
| Principal | Comprar-e-manter BTC com o freio |
| Controle | D4 `sma50` BTC com o mesmo freio (exposição = alvo do D4 × freio), para medir o que o freio acrescenta ao D4 |
| N | 89 → 91 |
| Janela | Medida 2020-01-01 a 2024-12-31 (mesma de D4/H1/F1); 2025–2026 não usados |
| Custos | Base 10 + 5 bps; estresses 20 + 15 e 40 + 35 bps |
| Benchmarks | BTC comprar-e-manter (benchmark do Reality Check); D4 `sma50` BTC |
| Portões (todos, sobre a principal) | 1) retorno e Sharpe > 0 no custo severo; 2) Sharpe líquido (base) maior que o do BTC **e** queda máxima ≤ 80% da do BTC; 3) DSR ≥ 0,95 com N = 91; 4) **White's Reality Check** contra o BTC, bootstrap estacionário com bloco médio de 20 dias, 2.000 sorteios, p < 0,05; 5) nulo de episódios deslocados (a série de estados do freio deslocada circularmente, 1.000 sorteios, mesmo número e duração de episódios), p ≤ 0,05; 6) pelo menos 8 episódios de freio e Sharpe da principal acima do BTC nas duas metades (2020–2022, 2023–2024); 7) zero recusas por mínimo em 200 USDT |
| Relatar (não decide) | Controle × D4 (o freio melhora o D4?); RAS; correlação com BTC e D4; retorno perdido nos dias de freio; episódios e duração |
| PBO | Não se aplica (uma configuração principal) |
| Juiz | Se passar: **paper trading para frente** com velas e funding posteriores a 2026-10-31, em período e critérios a fixar antes de começar; 2025–2026 não serve de juiz porque o funding desse período já foi visto |
| Reuso | `research/tb_res003/carry.py` (leitura e sinal de funding), `research/tb012/h1.py` (painel 1d, simulador com alvo 0/1, D4), `research/multiplicity.py` (Reality Check, RAS), `trader_binance.overfitting` (DSR), ledger |

---

## 6. Decisões do Owner

1. Aceitar a F2 como próxima família (ou não abrir família nova agora e seguir com a plataforma: TB-008-A e paper trading para frente).
2. Aceitar o juiz para frente em vez de 2025–2026.

**Próximo passo único:** com o aceite, commitar o pré-registro da seção 5 como documento próprio, antes de qualquer código ou dado.

## Limites

- Fontes [2] a [4] lidas pelo resumo ou working paper; nenhum resultado externo reproduzido.
- A cobertura do open interest (`um_metrics`) em 2020–2024 não foi confirmada; por isso a F2 usa só funding.
- Nada aqui é promessa de lucro, autorização operacional ou ampliação da D-001.

## Fontes

1. Schmeling, Schrimpf e Todorov, "Crypto carry", BIS Working Paper 1087: https://bis.org/publ/work1087.htm
2. Borgards e Czudaj, "The prevalence of price overreactions in the cryptocurrency market", *J. International Financial Markets, Institutions and Money* 65, 2020: https://ideas.repec.org/a/eee/intfin/v65y2020ics1042443120300780.html
3. Caporale e Plastun, "Momentum effect in the cryptocurrency market after one-day abnormal returns", Brunel WP 1917, 2019: https://www.brunel.ac.uk/economics-finance-and-accounting/research/pdf/1917-Oct-GMC-Momentum-effect-in-the-Cryptocurrency-Market-after-One-day-Abnormal-Returns.pdf
4. Ozdamar, Akdeniz e Sensoy, "Lottery-like preferences and the MAX effect in the cryptocurrency market", *Financial Innovation* 7, 2021: https://ideas.repec.org/a/spr/fininn/v7y2021i1d10.1186_s40854-021-00291-9.html
5. Internos: `docs/STATUS.md`, `docs/DECISIONS.md` (D-001 a D-049), TB-RES-003/005/006, resultados TB-012-H1 e TB-013-F1.
