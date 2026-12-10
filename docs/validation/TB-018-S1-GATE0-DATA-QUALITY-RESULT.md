# TB-018-S1 — Resultado do portão 0 (qualidade do dado)

**Data:** 2026-12-10 · **Estado:** RUNTIME_VALIDATED (coleta e portão 0, máquina do Owner) · **Veredito:** **REPROVADO**: família S1 arquivada sem rodar os portões 1–8 e **sem consumir N** (N = 91), pela regra do [pré-registro](../research/TB-018-S1-STABLECOIN-LIQUIDITY-PREREGISTRATION.md) §4 (D-054).

## Execução

- Código: `examples/collect_stablecoin_supply.py` e `research/run_tb018_gate0.py`, commit `439db10`, Python 3.14.7, máquina do Owner, coleta em 2026-12-10 20:29 UTC.
- Só GET anônimo a `community-api.coinmetrics.io` (primária) e `stablecoins.llama.fi` (secundária), janela 2019-01-01 a 2024-12-31. Nenhum preço ou retorno de BTC foi lido; nenhuma tentativa no ledger.
- Dado bruto fora do Git (`C:\TraderBinanceData\tb018`); hashes e números em [TB-018-S1-gate0-report.json](../research/data/TB-018-S1-gate0-report.json).

| Arquivo | Linhas | SHA-256 |
| --- | --- | --- |
| `primary-coinmetrics.csv` | usdt 2.192, usdc 2.192, usdt_eth 2.192, usdt_trx 2.087 | `a4d5442f…6083` |
| `secondary-defillama.csv` | usdt 2.192, usdc 2.192 | `a7d13054…2a20` |

## Portão 0

| Item | Limite | Resultado | Passa? |
| --- | --- | --- | --- |
| 1. Cobertura da primária 2019–2024 | ≥ 99% | 100% | Sim |
| 2. Mesmo estado de S(t) nas duas fontes, 2020–2024 (1.827 dias) | ≥ 95% | **92,1%** | **Não** |
| 3. Saltos diários > 10% sem evento documentado | nenhum | 1: 2019-04-24, +13,7% | **Não** (ver abaixo) |
| 4. `usdt` ≥ 0,95 × (`usdt_eth` + `usdt_trx`) | ≥ 99% dos dias | 100% (2.087 dias) | Sim |

**Salto de 2019-04-24:** o USDT da primária passa de 2,80 bi para 3,22 bi (+420 mi) num dia, com +70 mi em Ethereum e +50 mi em Tron; o resto viria de outras redes. Parece emissão real, mas o pré-registro exige o evento documentado **antes** de seguir, e isso não muda o veredito: o item 2 falha sozinho.

**Leitura do item 2:** em ~8% dos dias as duas fontes discordam se a oferta cresceu ou encolheu em 28 dias. Como a regra liga ou desliga 100% do BTC por esse sinal, a estratégia mudaria de posição conforme a fonte escolhida. É exatamente o risco que o portão 0 foi desenhado para pegar.

Relatado só sobre o sinal (não decide): exposição em BTC em 74,9% dos dias de 2020–2024, 38 trocas de estado em 5 anos.

## Consequência (regra fixada antes dos dados)

- S1 arquivada como está: sem trocar fonte, somar redes à mão, mudar janela, folga ou limiar.
- N continua 91; juiz não se aplica.
- Uma nova tentativa com oferta de stablecoins só com hipótese nova e pré-registro próprio.

## Limites

- Não se sabe qual das duas fontes está "certa"; o portão só mede se elas concordam.
- A causa da divergência (redes cobertas, método de oferta circulante, emissão não lançada) não foi investigada, de propósito, para não escolher série pelo resultado.
