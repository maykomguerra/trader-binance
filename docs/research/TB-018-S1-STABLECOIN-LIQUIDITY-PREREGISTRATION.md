# TB-018-S1 — Pré-registro: freio do BTC por liquidez de stablecoins

**Data:** 2026-12-10 · **Estado:** DOCUMENTED (pré-registro, D-054). Fixado **antes** de qualquer dado de stablecoin ser baixado ou lido. Não autoriza operar e não muda o TB-016-A. **Resultado:** reprovada no portão 0 em 2026-12-10, arquivada sem consumir N ([resultado](../validation/TB-018-S1-GATE0-DATA-QUALITY-RESULT.md), D-055).
**Origem:** [TB-RES-009](TB-RES-009-NEXT-SPOT-FAMILY-AFTER-F2.md), aceita pelo Owner em 2026-12-10 (S1 e nova fonte pública de dado).
**N:** 91 hoje. Passa a 93 **só** quando a rodada de retorno (portões 1–8) for executada. O portão 0 (dado) não olha retorno e não conta.

---

## 1. Fontes de dado (conferidas em 2026-12-10, só leitura de documentação e catálogo)

| Papel | Fonte | Acesso | Termos | Cobertura conferida |
| --- | --- | --- | --- | --- |
| **Primária (gera o sinal)** | Coin Metrics Community API v4, métrica `SplyCur` (oferta atual), frequência `1d` | `https://community-api.coinmetrics.io/v4`, sem chave; 10 requisições por 6 s por IP | **CC BY-NC 4.0** (uso não comercial, com atribuição). Dado bruto fica **fora do Git**; no Git vão só hashes e números agregados do relatório | Catálogo `catalog-v2/asset-metrics`: `usdt` desde 2014-10-06, `usdc` desde 2018-08-03, `usdt_eth` desde 2017-11-28, `usdt_trx` desde 2019-04-16; todos `community: true`, até 2026-12-09 |
| **Secundária (só confere)** | DefiLlama Stablecoins API, `GET /stablecoin/1` (USDT) e `/stablecoin/2` (USDC), saldo circulante histórico por rede | `https://stablecoins.llama.fi`, sem chave | Declarado como dado aberto; **não há licença formal publicada** que eu tenha encontrado. Mesmo tratamento: dado fora do Git | `/stablecoins` lista USDT (id 1, 131 redes) e USDC (id 2, 165 redes) |

**Por que a primária é a Coin Metrics:** a oferta vem direto das cadeias e é recalculável; a DefiLlama soma muitas redes e pode reconstruir histórico. As duas são independentes em método, o que é o que o portão 0 precisa.

**Riscos conhecidos, tratados no portão 0:** (a) não está confirmado se o ativo `usdt` da Coin Metrics agrega todas as redes ou só algumas; (b) USDC na Coin Metrics pode cobrir só algumas redes; (c) emissão autorizada e não emitida pode aparecer como oferta; (d) entrada de rede nova gera salto artificial; (e) revisão retroativa. Não se corrige nada disso escolhendo série pelos resultados: se o portão 0 falhar, a família é arquivada.

**Atenção à licença:** CC BY-NC permite este uso de pesquisa. Se um dia a S1 passar e virar operação com capital, a licença precisa ser revista antes (operação pessoal não comercial provavelmente cabe, mas isso é decisão do Owner).

---

## 2. Ferramenta de coleta (proposta; código em PR próprio)

| Item | Regra |
| --- | --- |
| Arquivo | `examples/collect_stablecoin_supply.py` (fora de `src/`, que continua sem rede, D-002) |
| Opt-in | `--allow-public-download` obrigatório, como na D-012 |
| Rede | Só GET anônimo às duas URLs base acima; nenhuma chave, cookie, conta, endpoint privado ou corretora; biblioteca padrão (`urllib`) |
| Janela | 2019-01-01 a 2024-12-31 (recusa qualquer data posterior a 2024-12-31 nesta rodada; dados após 2026-10-31 só num protocolo para frente próprio, se a S1 passar) |
| Ritmo | ≤ 1 requisição por segundo; nova tentativa com espera crescente, no máximo 4 |
| Saída | CSV por fonte e ativo numa pasta fora do Git + `manifest.json` com URL, data/hora da coleta, SHA-256 de cada resposta bruta e do CSV normalizado |
| Testes | Só sintéticos (respostas gravadas à mão), sem rede no CI: parsing, recusa de janela, recusa sem opt-in, manifesto |
| Execução real | Na máquina do Owner ou neste ambiente, uma vez; o relatório do portão 0 entra no Git, o dado não |

---

## 3. Sinal e regra (fixos)

| Item | Regra |
| --- | --- |
| Oferta | O(d) = `SplyCur` de `usdt` + `SplyCur` de `usdc` (Coin Metrics), dia rotulado d |
| Disponibilidade | Na decisão do dia t (00:00 UTC) usa-se só O(t−2): um dia de folga para a publicação |
| Sinal | S(t) = O(t−2) / O(t−30) − 1 (28 dias) |
| Regra | 100% BTC se S(t) ≥ 0; 0% (USDT) se S(t) < 0. Dado faltante: mantém o estado anterior |
| Ativo | BTCUSDT Spot, velas 1d 2019–2024 já usadas em P4/H1/F1/F2 |
| Execução | Abertura seguinte pela corretora simulada TB-011-C; `LAB_10000` para as métricas; `INITIAL_100` para o portão 7 |
| Principal | Comprar-e-manter BTC × freio S1 |
| Controle | D4 `sma50` BTC × freio S1 (relatado, não decide) |
| Janela de medida | 2020-01-01 a 2024-12-31; 2019 só aquecimento; 2025–2026 não usados |
| Custos | Base 10 + 5 bps; estresses 20 + 15 e 40 + 35 bps |
| Não rodar | Janelas 14/56 dias, só USDT, só USDC, limiar ≠ 0, outra fonte, outra folga |

---

## 4. Portão 0 — qualidade do dado (antes de qualquer retorno)

Calculado só com as séries de oferta, sem ler preço ou retorno de BTC. Todos têm de passar:

1. Cobertura: O(d) presente em ≥ 99% dos dias de 2019-01-01 a 2024-12-31 na primária.
2. Concordância: o sinal de S(t) calculado com a primária e com a secundária (USDT + USDC somando todas as redes da DefiLlama) é igual em ≥ 95% dos dias de 2020–2024.
3. Saltos: nenhuma variação diária de O(d) acima de 10% em módulo sem evento documentado (nova rede, migração, colapso de emissor) explicado no relatório antes de seguir.
4. Agregação: `usdt` da primária ≥ 0,95 × (`usdt_eth` + `usdt_trx`) em ≥ 99% dos dias com as três séries (confere que `usdt` é agregado).

Falhou em qualquer item: família **arquivada** sem rodar os portões 1–8, N fica em 91, sem trocar fonte ou série.

---

## 5. Portões 1–8 (rodada única, sobre a principal)

1. Retorno e Sharpe > 0 no custo severo.
2. Sharpe líquido (base) maior que o do BTC **e** queda máxima ≤ 80% da do BTC.
3. DSR ≥ 0,95 com N = 93.
4. White's Reality Check contra o BTC: bootstrap estacionário, bloco médio de 20 dias, 2.000 sorteios, semente fixada no commit do código, p < 0,05 (D-047).
5. Nulo de episódios deslocados: série de estados deslocada circularmente, 1.000 sorteios, p ≤ 0,05.
6. ≥ 8 episódios em caixa e Sharpe acima do BTC em 2020–2022 e em 2023–2024.
7. Zero recusas por mínimo em `INITIAL_100` e ≤ 12 trocas de estado por ano em média.
8. Estado diário (exposto/caixa) igual ao do D4 `sma50` BTC em ≤ 80% dos dias.

**Relatar (não decide):** controle × D4; RAS; correlação com BTC e D4; defasagem média entre viradas do S1 e do D4; retorno perdido em caixa; episódios e duração; custo de equilíbrio.

**Reprovação:** qualquer portão falho arquiva a família como está, sem juiz. **Aprovação:** só dá direito a um braço extra em paper trading para frente, com protocolo e critérios fixados antes de começar; nunca 2025–2026. Nada aqui autoriza operar.

---

## 6. Reuso

`research/tb012/h1.py` (painel 1d, simulador alvo 0/1, D4), `research/tb014/` (moldura dos portões e nulo deslocado da F2), `research/multiplicity.py` (Reality Check, RAS), `trader_binance.overfitting` (DSR), `capital_scenario.py` e calculadora de viabilidade (TB-017-A), ledger `docs/research/ledger/`.

## Fontes

1. Coin Metrics Community Data (acesso, licença, limites): https://kb.talostrading.com/coinmetrics/packages/coin-metrics-community-data
2. Catálogo Coin Metrics consultado: `https://community-api.coinmetrics.io/v4/catalog-v2/asset-metrics?assets=usdt,usdc,usdt_eth,usdt_trx&metrics=SplyCur`
3. DefiLlama Stablecoins API (especificação): https://apis.io/apis/defillama/defillama-stablecoins-api/ e lista `https://stablecoins.llama.fi/stablecoins`
4. Evidência econômica: ver [TB-RES-009](TB-RES-009-NEXT-SPOT-FAMILY-AFTER-F2.md) §4.
