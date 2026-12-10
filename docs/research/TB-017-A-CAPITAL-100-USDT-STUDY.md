# TB-017-A — Estudo do capital de 100 USDT (offline)

**Estado:** DOCUMENTED + IMPLEMENTED (parâmetro de cenário e calculadora, testes sintéticos) + RUNTIME_VALIDATED offline (rodadas de 2024 com dados públicos já coletados). **Não é autorização** para operar, abrir conta, depositar ou conectar. Capital planejado continua sendo só planejamento (D-053).

## Tarefa

| Item | Conteúdo |
| --- | --- |
| Objetivo | Ver se backtest, corretora simulada e paper trading continuam corretos e úteis com 100 USDT em vez de 200, com os filtros Spot reais (mínimo de notional, passo de quantidade, tick de preço, taxas). |
| Estado inicial | `develop` 158afb5. Filtros declarados em `config/binance_spot_filters_declared.json`, conferidos com a Binance pública no TB-008-A (26 campos iguais, 0 mais frouxos). Verificação de 200 USDT do TB-011-D: zero recusas por mínimo. |
| Reuso | Loop TB-011-D (`run_paper`), corretora TB-011-C, motor de risco TB-007-A (`SymbolFilters.to_risk_rules`), ZIPs públicos TB-010-A de BTC/ETH 1h 2023-10 a 2024-12 (conjunto `049fd3ec…9997c10`, o mesmo da rodada do Owner). Nada baixado. |
| Mudanças | `capital_scenario.py` (cenários nomeados `LAB_10000`, `PLANNED_200`, `INITIAL_100` e calculadora de viabilidade de ordem); `--capital-scenario` no `run_offline_paper.py`; `examples/capital_feasibility.py`. Nenhuma mudança em risco, corretora, loop, filtros ou no paper trading para frente (TB-016-A). |
| Aceite | 10.000 e 200 reproduzem o TB-011-D; 100 roda sem quebrar e as recusas por mínimo, a poeira e o efeito do arredondamento ficam medidos; piso de capital identificado; testes e ruff verdes. |
| Permissões | Offline. Sem rede, API, credenciais, ordens ou capital real. |

## Resultado em 2024 (BTC/ETH 1h, mesmo período e regras do TB-011-D)

| Estratégia | Capital | Final | Retorno | Queda máx. | Ordens | Recusas por mínimo | Poeira | Taxas |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| BUY_HOLD_BTC (exercício) | 10.000 | 12.419,57 | +24,20% | 10,57% | 3 | 0 | não | 7,99 |
| BUY_HOLD_BTC | 200 | 248,18 | +24,09% | 10,53% | 3 | 0 | não | 0,16 |
| BUY_HOLD_BTC | **100** | **123,83** | **+23,83%** | 10,44% | 3 | **0** | não | 0,08 |
| D4_MA50 (rejeitada, exercício) | 10.000 | 12.509,23 | +25,09% | 16,74% | 46 | 0 | não | 103,74 |
| D4_MA50 | 200 | 250,19 | +25,10% | 16,69% | 46 | 0 | não | 2,07 |
| D4_MA50 | **100** | **124,94** | **+24,94%** | 16,61% | 46 | **0** | não | 1,03 |

As linhas de 10.000 e 200 são idênticas às do [TB-011-D](../validation/TB-011-D-PAPER-LOOP-2024-RUNTIME-RESULT.md). Nenhum número aqui é evidência de lucro: as duas estratégias são exercícios (D-034).

**Tamanho das ordens em 100 USDT:** D4 entre 12,95 e 42,17 USDT (mediana 21,33); BUY_HOLD_BTC entre 20,67 e 30,50. A menor ordem fica 2,6× acima do mínimo de 5 USDT. O motivo é o risco de 2% com stop de 2×ATR diário (distância de 6,5% a 9,1% no BTC e 7,6% a 12,3% no ETH em 2024), que dá entradas de 16 a 30 USDT, e o teto de 50% do grupo BTC+ETH.

**Piso de capital (mesmos dados, mais rodadas):**

| Capital | D4_MA50 | BUY_HOLD_BTC |
| ---: | --- | --- |
| 50 | 0 recusas, +24,94% | 0 recusas, +23,86% |
| 30 | 3 entradas recusadas por mínimo (25 → 22 saídas), +25,64% | 0 recusas |
| 20 | **quebra:** 138 recusas no risco, 163 vendas recusadas pela corretora (`NOTIONAL_MIN`), ETH preso como poeira | 14 entradas recusadas |

Com as regras atuais, o mínimo da Binance começa a mexer no resultado entre 30 e 50 USDT. 100 USDT tem folga de cerca de 3× sobre esse ponto.

## Respostas

1. **Arredondamento.** O passo de quantidade sempre arredonda para baixo (nunca aumenta o risco). Em 100 USDT um passo vale 0,43 a 1,00 USDT no BTC (preço de 43 mil a 100 mil) e 0,23 a 0,40 no ETH, ou seja até 3,3% de uma ordem de 2024 e até ~6% de uma entrada de 16 USDT com BTC a 100 mil. Efeito medido em 2024: −0,37 ponto percentual no BUY_HOLD_BTC e −0,15 no D4 contra 10.000. Não é custo; é exposição um pouco menor, que custa em alta e ajuda em queda. O tick de preço (0,01) não tem efeito material em ordens a mercado.
2. **Taxas.** São proporcionais (10 pb de taxa + 5 pb de deslizamento por lado, como declarado), então pesam o mesmo em 100 e em 10.000: ~1% do capital por ano no D4 (46 ordens). Não há taxa fixa por ordem na Spot; o desconto em BNB não está modelado. Custos de depósito, saque e conversão BRL→USDT ficam fora do estudo e pesam mais em valores pequenos.
3. **Posições simultâneas.** Pelo mínimo da corretora cabem 19 posições de ~5,2 USDT, ou 16 a 17 no "mínimo seguro" (ordem que ainda pode ser vendida depois de cair até o stop e pagar a taxa: 5,5 a 6,0 USDT). Pelo motor de risco cabem bem menos: cada entrada de risco cheio tem 16 a 30 USDT, a trava mensal de 6% com 2% por operação limita a ~3 posições de risco cheio abertas, e BTC+ETH juntos ficam em até 50%. Na prática: **BTC e ETH ao mesmo tempo cabem; uma carteira de 3 a 4 moedas cabe; uma de 20 moedas não**.
4. **Estratégias.** BUY_HOLD_BTC, D4 e caixa continuam executáveis em 100 USDT sem recusa. Ponto de atenção: com queda de 30% ou mais, o motor corta o tamanho em 60%; com stop largo (12%, como o ETH em 2024) o piso de capital para uma entrada sobe para ~77–80 USDT, então uma conta de 100 que caiu para 70 deixa de conseguir entrar. Isso age como uma parada de fato, não como erro, mas deve ser conhecido antes de qualquer uso real.
5. **Pares.** Só BTCUSDT e ETHUSDT têm filtros declarados e conferidos (TB-008-A). Outros pares USDT não podem ser afirmados viáveis sem o mesmo snapshot público, que o TB-008-A já sabe tirar com opt-in na máquina do Owner. Pares com preço muito alto por unidade e passo grosso perdem mais no arredondamento; a calculadora mostra isso por par quando houver filtro.

## Como usar

```bash
# rodada extra com um cenário nomeado, ao lado da principal
PYTHONPATH=src python examples/run_offline_paper.py --data-dir <tb010> --run-dir <saida> \
  --strategy D4_MA50 --capital-scenario INITIAL_100
# viabilidade de ordem para preços digitados pelo operador
PYTHONPATH=src python examples/capital_feasibility.py --price BTCUSDT=95000 \
  --price ETHUSDT=3500 --stop-distance 0.09
```

Nos testes: `get_capital_scenario("INITIAL_100").capital_quote`, ou `PLANNED_REAL_SCENARIO` quando o teste quer dizer "a conta real planejada".

## Testes

`tests/test_capital_scenario.py` (13): cenários e recusa de nomes/valores inválidos; mínimo arredondado para cima no passo (BTC a 43 mil = 0,00012 = 5,16 USDT); posições que cabem; mínimo seguro ainda vendável após o stop e um passo a menos não; entrada por risco e piso exato (25 USDT entra, 24,99 não); corte por queda sobe o piso acima de 70; teto do grupo; JSON; entradas inválidas; rodada sintética em `INITIAL_100` sem recusas; CLI `--capital-scenario`; CLI da calculadora, inclusive par sem filtro recusado. Suíte completa: 513 testes OK; ruff limpo.

## Limites

- 2024 é um ano só e de alta; o piso de 30–50 USDT depende do ATR e do preço daquele ano.
- Mesmas hipóteses do TB-011-D: preenchimento na abertura seguinte, sem livro, sem preenchimento parcial, taxa declarada.
- Não muda o paper trading para frente (TB-016-A), que segue com seus parâmetros pré-registrados.
- Não muda nenhuma regra de risco. Se o Owner quiser operar com 100, a única decisão em aberto que este estudo levanta é se o corte por queda deve continuar sendo de 20% a cada 10%, sabendo que ele trava entradas perto de −30% nessa conta.
