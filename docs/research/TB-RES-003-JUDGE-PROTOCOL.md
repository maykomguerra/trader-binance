# TB-RES-003 — Protocolo do juiz 2025–2026 (carry C1)

**Estado: DOCUMENTED. Escrito em 2026-12-07, ANTES de baixar ou ler qualquer arquivo de 2025–2026.** O Owner abriu o juiz uma vez, para estas 4 variantes, no cartão de decisão do projeto ("Abrir o juiz uma vez", 2026-12-07; D-046). Isso não é autorização para operar, não muda a D-001 e não abre o juiz para nenhuma outra família.

## O que é julgado

As 4 variantes `PASSED_GATES` da [rodada 2020–2024](../validation/TB-RES-003-FUNDING-CARRY-2020-2024-RESULT.md), **exatamente como estão**: `c1_btc_always_l1`, `c1_btc_always_l2`, `c1_btceth_always_l1` e `c1_btceth_always_l2`. Mesmo código (`research/tb_res003/carry.py`), mesmas regras e custos. A configuração está congelada por SHA-256 em `research/run_tb_res003_judge.py` (`53c4dde5…2072`), e o script para se ela mudar.

O programa TB-010 limitava o juiz a 3 finalistas; aqui são 4 por decisão expressa do Owner no cartão.

## Período e dados

- **Medida:** 2025-01-01 00:00 a **2026-10-31 24:00 UTC (669 dias)**. A janela original era a da seção 6 do [TB-010](TB-010-AI-DISCOVERY-PROGRAM.md), até 2026-11-30. Em 2026-12-07 o arquivo mensal Spot de 2026-11 ainda não estava publicado, e o Owner escolheu fechar o juiz em 2026-10 no cartão de decisão ("Fechar o juiz em 2026-10"), antes de qualquer cálculo. Nada de 2026-11 é lido. Quando o Owner escolheu, o Spot de 2024-07 a 2026-10 já estava baixado e verificado (checksum e formato), mas nenhum preço tinha sido usado em cálculo.
- **Dados:** só BTCUSDT e ETHUSDT, arquivos públicos anônimos do `data.binance.vision`, em pasta separada (`C:\TraderBinanceData\judge_tb_res003`). Spot 1h de 2024-07 a 2026-10, para o aquecimento da SMA 50 do D4. Funding, velas 1h do perpétuo e mark price 1h de 2024-10 a 2026-10, para os 30 dias de elegibilidade. O leitor aceita 2025–2026 só com `judge=True` e recusa qualquer mês depois de 2026-10. A pasta de pesquisa continua recusando 2025+.
- Capital virtual de 10.000 USDT; a execução com 200 USDT é relatada à parte.

**Correção de formato (2026-12-07, antes de qualquer cálculo):** a primeira tentativa de coleta parou no arquivo Spot BTCUSDT de 2025-01, porque desde 2025 os arquivos Spot públicos usam microssegundos e o leitor do TB-010 aceitava só milissegundos. Nenhum arquivo de 2025–2026 foi gravado nem lido pelo avaliador. O leitor passou a exigir microssegundos a partir de 2025-01 e a convertê-los, como já fazia o `binance_spot_archive`, com testes. Variantes, regras, custos e critérios não mudaram, e o hash `53c4dde5…2072` continua o mesmo.

## Critérios (todos obrigatórios por variante, fixados antes dos dados)

| | Critério | Origem |
| --- | --- | --- |
| J1 | Retorno anualizado líquido **> 0 com custo adverso** | TB-010 §6 |
| J2 | Sharpe diário anualizado **≥ 0,5 e ≥ metade do Sharpe da validação** 2020–2024 | TB-010 §6 |
| J3 | Queda máxima **≤ 15%**, pior janela de 30 dias **≥ −8%** e **nenhuma liquidação** | portão 2 do C1 (limite de risco da família) |
| J4 | Correlação diária **≤ 0,30** com o BTC comprar-e-manter e com o D4 `sma50` BTC | portão 5 do C1; substitui o "nulo aleatório" do TB-010, que não se aplica a uma regra sem escolha de momento (`ALWAYS` está sempre posicionada) |
| J5 | Retorno anualizado líquido com custo base **≥ 4% a.a.** | portão 1 do C1 (referência de caixa) |

**Passa no juiz** a variante que cumprir J1–J5. Os números das 4 são publicados, passem ou não. Uma rodada só, sem ajuste, sem segunda tentativa e sem outra janela. As 4 linhas entram no ledger com `study = TB-RES-003-JUDGE`. Elas não aumentam o N, porque são as mesmas variantes.

## O que o resultado permite

- **Se alguma passar:** propor ao Owner o carry como segunda fonte no paper trading offline do TB-011 e, em decisão separada, avaliar a D-001, a disponibilidade de futuros USD-M para conta no Brasil e um motor de risco de margem e de contraparte. Nada disso fica autorizado pelo juiz.
- **Se nenhuma passar:** a família C1 é arquivada, e o juiz fica gasto para ela.

## Limites

Os mesmos do resultado 2020–2024. Destaques: risco de contraparte não modelado, amostra curta (22 meses), mínimos de ordem declarados, e um período de 2025–2026 que já aconteceu (o juiz mede a regra congelada, não prevê o futuro).
