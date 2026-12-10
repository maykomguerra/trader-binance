# TB-012-H1 — Tendência temporal multi-moeda, 2020–2024

**Estado: EXECUTADO EM RUNTIME OFFLINE NA MÁQUINA DO OWNER (2026-12-06), rodada única. Resultado NEGATIVO: a configuração principal foi REJEITADA (falhou nos portões 2, 3, 4 e 7).** Não é validação de estratégia nem autorização operacional. O juiz 2025–2026 continua selado (D-036).

**Regras:** [pré-registro TB-012-H1](../research/TB-012-H1-MULTI-COIN-TREND-PREREGISTRATION.md) (D-041), sem mudança de parâmetro, janela, custo ou portão. **Código:** `claude/project-thread-25v4tf@a68d22c` (PR #68), `research/run_tb012_h1.py` e `research/tb012/h1.py`; 16 testes sintéticos OK na máquina do Owner antes da rodada. **Relatório:** [`data/TB-012-H1-report.json`](../research/data/TB-012-H1-report.json) (SHA-256 no Git `561a95b8…6f71`; o arquivo original no Windows, com CRLF, `1F5EDB60…9CF9`), relido por esta sessão. **Ledger:** +2 linhas (principal `REJECTED`, controle `ARCHIVED`), N = 87.

## Entrada

- Os mesmos arquivos públicos 1d do P4, já coletados em `C:\TraderBinanceData\xs_universe_1d`: 470 pares `*USDT` com deslistados, 2017-08-17 a 2024-12-31, conjunto `eb804687…8c34` (idêntico ao P4). Nada foi baixado; nenhum arquivo de 2025–2026 foi lido.
- 106 arquivos com velas descartadas pelas regras de qualidade do P4 (cada uma conta como dia ausente).
- Python 3.14.7, numpy 2.5.3; 996 s de execução (1.000 sorteios do nulo por configuração).

## Escolhas fixadas antes de ver os dados

1. **Motor de risco D-018 (decisão do Owner, 2026-12-06, antes da rodada):** os portões medem a regra pré-registrada com os filtros da corretora (passo de quantidade arredondado para baixo, mínimo de 5 USDT, sem alavancagem). A mesma carteira passada pelo D-018 completo aparece à parte, só informativa. Motivo: o D-018 não redimensiona posição aberta e limita BTC+ETH a 50%, o que tornaria impossível o rebalanceamento diário e a reprodução do D4 exigidos pelo próprio pré-registro.
2. **Deslistagem:** moeda mantida cuja época termina é vendida ao último fechamento com o custo adverso (35 bps) ou o do cenário, se maior.
3. **DSR:** SR0 estimado com os Sharpes diários das 12 configurações arquivadas do D4 (mesma janela e frequência) mais principal e controle; N = 87 (73 no ledger + 12 do C1 reservados + 2).
4. **Sensibilidades** (15/30 moedas, σ\* 25/75%, sem limiar) **não rodadas**, para o N ficar em 87.

## Reprodução do D4 (regra de parada do portão 7)

D4 "BTC+ETH, média 50, vol 50%" no mesmo avaliador: Sharpe **1,491** (arquivado 1,493) e queda **48,8%** (arquivado 48,7%). Diferenças de 0,002 e 0,02 ponto, dentro da tolerância (0,05 e 2 pontos). A execução seguiu.

## Resultado (2020-01-01 a 2024-12-31, custo base 10 + 5 bps)

| Configuração | Retorno | Sharpe | Queda máx. | Adverso | Severo (Sharpe) | Exposição média | Operações | DSR | Nulo p |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **H1 principal (20 moedas)** | **+160%** | **1,22** | **25,5%** | +142% | +110% (0,96) | 18% | 7.687 | **0,945** | **0,247** |
| Controle só BTC | +467% | 1,32 | 36,9% | +415% | +322% (1,12) | 40% | 338 | 0,962 | 0,079 |
| D4 de referência | +966% | 1,49 | 48,8% | | | 46% | 287 | | |
| BTC comprar-e-manter | +1.199% | 1,12 | 76,6% | | | 100% | | | |
| Pesos iguais nas 20, mensal | +604% | 0,90 | 86,6% | | | 99% | 1.374 | | |

Por ano, principal × BTC: 2020 +39% × +301%; 2021 +42% × +60%; **2022 −12% × −64%**; 2023 +25% × +156%; 2024 +20% × +121%. Semestres positivos: 7 de 10.

### Portões (configuração principal)

| # | Portão | Resultado |
| --- | --- | --- |
| 1 | Retorno > 0 nos 3 custos; Sharpe severo > 0 | ✅ (+160%, +142%, +110%; 0,96) |
| 2 | Queda ≤ 60% da do BTC (≤ 46,0%) **e** retorno ≥ 50% do do BTC (≥ +599%) | ❌ queda 25,5% passa; retorno +160% falha |
| 3 | DSR ≥ 0,95 com N = 87 | ❌ 0,945 |
| 4 | Vence o nulo de deslocamento comum, p < 0,05 | ❌ p = 0,247 (Sharpe bruto 1,29; p95 do nulo 1,73) |
| 5 | Retorno positivo em ≥ 6 de 10 semestres | ✅ 7 |
| 6 | Nenhuma moeda > 30% do lucro; anos de queda do BTC não piores | ✅ maior fatia 10,6%; 2022 −12% × −64% |
| 7 | Melhor que o D4: queda menor **e** Sharpe maior | ❌ queda 25,5% < 48,8%, mas Sharpe 1,22 < 1,49 |
| 8 | ≥ 100 operações | ✅ 7.687 |

**Veredito: REJEITADA.** O controle só BTC não é candidato por desenho; registrado como `ARCHIVED`.

## Seções informativas (não decidem)

- **Com o motor de risco D-018 completo** (entrada só a partir de zero, 2% por operação com stop 2×ATR(20), trava mensal 6%, corte por queda, BTC+ETH ≤ 50%): principal +81%, Sharpe 0,71, queda 36,8%, 2.926 operações; 1.466 entradas aprovadas, 247 recusadas pela trava mensal, 83 saídas por stop. Controle: +98%, Sharpe 0,90, queda 34,5%. O D-018 piorou as duas.
- **Verificação em 200 USDT** (principal, custo base): +127%, Sharpe 0,93, queda 33,8%, só 453 operações e **40.379 ordens recusadas por mínimo de 5 USDT**. Com ~US$ 200, 20 moedas em frações de 1/9 viram ordens de centavos; a regra não é executável nesse tamanho de conta como foi desenhada.
- **Correlação dos retornos diários da principal:** com BTC 0,58 (0,20 nos 10% piores dias do BTC); com o D4 0,75 (0,72 nos piores dias). Diversificar nomes não separou a H1 do D4.

## Leitura

1. **A proteção funcionou, o retorno não.** A queda de 25,5% é a menor de todo o programa, e 2022 terminou em −12% contra −64% do BTC. Mas a carteira ficou em média 18% investida (cada moeda limitada a 1/20, raramente com os 9 horizontes ligados ao mesmo tempo), e o retorno ficou em 13% do BTC.
2. **Não há evidência de que o tempo das entradas importe.** O mesmo caminho de pesos deslocado no tempo dá Sharpe igual ou maior em 25% dos sorteios. O ganho vem de estar exposto a moedas que subiram em 2020–2024, não da regra de tendência.
3. **Não supera o D4.** Mais complexa, com 27 vezes mais operações, e Sharpe menor. O portão 7 cumpriu seu papel.
4. **O controle só BTC foi melhor que a principal** (Sharpe 1,32, p = 0,079), mas também não venceu o nulo e não é candidato. Não pode substituir a principal (seção 4 do pré-registro).

## Decisão

**D-042 (aprovada pelo Owner em 2026-12-06):** arquivar a H1 como REJEITADA, sem ajustar horizontes, σ\*, universo, limiar, janela ou custo sobre 2020–2024 e sem rodar sensibilidades. Não levar a H1 nem o controle ao juiz 2025–2026. Registrar como aprendizado: (a) com sinal diário e Spot sem alavancagem, dividir por 20 deixa a carteira quase toda em caixa; (b) a regra não é executável com ~US$ 200; (c) o D4 segue sendo a melhor evidência. Nova versão só com hipótese nova e novo pré-registro.

## Limites

`ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`, `IDEALIZED_NEXT_OPEN_FILLS`, `TRADE_PRICE_NOT_BID_ASK`, `DECLARED_COSTS_NOT_MEASURED`, `DECLARED_FILTERS_UNVERIFIED` (passo 0,00001 e mínimo de 5 USDT fora de BTC/ETH), `DELISTING_SOLD_AT_LAST_CLOSE`, `D018_INFORMATIVE_ONLY`, `IN_SAMPLE_YEARS_ALREADY_USED` (2020–2024 já usados por famílias anteriores; por isso o N acumulado), `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`. Sem Binance, credenciais, ordens ou paper trading.
