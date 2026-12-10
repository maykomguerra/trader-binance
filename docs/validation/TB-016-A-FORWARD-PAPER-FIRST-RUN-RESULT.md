# TB-016-A — primeira rodada real do paper trading para frente (2026-12-10)

**Estado:** RUNTIME_VALIDATED (engenharia, máquina do Owner). Simulação com 10.000 USDT virtuais por braço; **não é veredito** de estratégia (protocolo em [TB-016-A](../implementation/TB-016-A-FORWARD-PAPER-TRADING.md), D-052). N = 91.

## Ambiente

- Clone `C:\Projetos\trader-binance` em `develop` fd18d96 (merge do PR #90).
- Testes `tests.test_forward_paper` + `tests.test_paper_loop`: 27 OK.

## Coleta

`collect --seen-warmup` em `C:\TraderBinanceData\forward`:
- 24 arquivos baixados e verificados contra o `.CHECKSUM`, 0 `MISSING_UPSTREAM`;
- por moeda (BTCUSDT e ETHUSDT): os mensais 2026-09 e 2026-10 (só aquecimento), o mensal 2026-11 e os diários 2026-12-01 a 2026-12-09.

## Rodada (ticks de 2026-11-01 a 2026-12-10 00:00 UTC)

| Braço | Status | Patrimônio | Retorno | Queda máx. | Kill switch |
| --- | --- | --- | --- | --- | --- |
| A — BUY_HOLD_BTC | PAUSED | 9.029,80 | −9,70% | 12,25% | não |
| B — BUY_HOLD_BTC + veto D4_SMA50 | PAUSED | 10.000,00 | 0 | 0 | não |
| CASH | PAUSED | 10.000,00 | 0 | 0 | não |
| D4_MA50 (rejeitado, D-034) | PAUSED | 10.000,00 | 0 | 0 | não |

- A/B: o filtro vetou as 6 entradas do braço A. Custo das decisões: +970,20 USDT virtuais a favor do filtro, tanto em valor fixo quanto na carteira.
- O nulo de pulo aleatório é degenerado (`DEGENERATE_NO_RANDOM_ALTERNATIVE`): com 6 de 6 entradas puladas, não há alternativa aleatória, então p = None.
- O D4 não entrou: o preço ficou abaixo da média de 50 dias no período.
- `PAUSED` é o estado normal, porque a rodada espera o próximo dia publicado.
- Relatório da Conta simulada do D4 reconciliado, com 3 alertas esperados: PAUSED, STRATEGY_NOT_CANDIDATE e DECLARED_FILTERS_UNVERIFIED.

## Retomada e automação

- O mesmo `run` repetido deixou os 33 arquivos da rodada com SHA-256 idêntico (retomada idempotente).
- Tarefa agendada do Windows `TraderBinance-ForwardPaper`:
  - roda todo dia às 21:30 no horário local (01:30 UTC), só com o usuário logado e sem privilégio elevado; se perder o horário, executa assim que possível;
  - executa `C:\TraderBinanceData\forward\run-daily.ps1` (collect + run, sem `git pull`) e grava em `daily.log`;
  - a primeira execução manual terminou com código 0.

## Limites

- São 40 dias e um único regime de queda: nenhuma conclusão sobre o filtro ou o D4.
- Disponibilidade presumida, origem não autenticada, filtros e custos declarados.
- Sem chave, conta, ordem ou capital. **Autorização financeira: nenhuma.**
