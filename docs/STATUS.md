# Trader Binance — estado atual

Página curta de estado. **Atualizar no mesmo PR que muda o estado** (substituir, não acrescentar). Histórico detalhado: [docs/history/CHECKPOINTS.md](history/CHECKPOINTS.md). Progresso por item: [Painel Mestre #1](https://github.com/maykomguerra/trader-binance/issues/1). Confirme sempre o HEAD remoto de `develop` ao vivo.

**Atualizado em:** 2026-12-05 (base `develop@9aa8e4d`).

## Frente única atual

**TB-005-K — executar a CLI `examples/research_external_spot_72h.py` sobre os 72 candles reais BTCUSDT 1h já admitidos na TB-005-J** (SHA do CSV `0d926f40855c1307641269241d58303ee13531b238db8454c723fe908f03fd0e`) e registrar o resultado, positivo ou negativo, em `docs/validation/`. Requer o computador do Owner (arquivos locais). Sem downloads novos nem repetição de auditorias.

## Entregas

| Fatia | O que é | Estado | Evidência |
| --- | --- | --- | --- |
| TB-002 | UI offline: Dashboard, Mercados, Screener (dados sintéticos) | IMPLEMENTED; cenários aceitos pelo Owner | [PR #2](https://github.com/maykomguerra/trader-binance/pull/2) |
| TB-003 | Núcleo Spot `Decimal`/UTC, qualidade, EMA/SMA | IMPLEMENTED | [PR #3](https://github.com/maykomguerra/trader-binance/pull/3) |
| TB-004 | Indicadores Python exibidos no React com proveniência | IMPLEMENTED | [PR #4](https://github.com/maykomguerra/trader-binance/pull/4) |
| TB-005-A | Replay histórico causal 24/7 | IMPLEMENTED | [PR #5](https://github.com/maykomguerra/trader-binance/pull/5) |
| TB-005-B | Simulação Spot com taxa/slippage hipotéticas | IMPLEMENTED | [PR #6](https://github.com/maykomguerra/trader-binance/pull/6) |
| TB-005-C | Sinais causais EMA/SMA, benchmarks, métricas | IMPLEMENTED | [PR #7](https://github.com/maykomguerra/trader-binance/pull/7) |
| TB-005-D | Holdout cronológico e estresse de custos | IMPLEMENTED | [PR #8](https://github.com/maykomguerra/trader-binance/pull/8) |
| TB-005-E | Walk-forward rolling, múltiplos OOS | IMPLEMENTED | [PR #9](https://github.com/maykomguerra/trader-binance/pull/9) |
| TB-005-F | Importação de CSV Spot local com proveniência | IMPLEMENTED | [PR #10](https://github.com/maykomguerra/trader-binance/pull/10) |
| TB-005-G | Conversor de ZIP público Binance Spot + CHECKSUM | IMPLEMENTED | [PR #11](https://github.com/maykomguerra/trader-binance/pull/11) |
| TB-005-H | 1 dia real BTCUSDT 1h convertido no Windows | RUNTIME_VALIDATED (offline) | [relatório](validation/TB-005-H-BTCUSDT-2025-01-02-REAL-SPOT-ARCHIVE.md) |
| TB-005-I | Combinação multi-arquivo com custódia por fonte | IMPLEMENTED | [PR #12](https://github.com/maykomguerra/trader-binance/pull/12) |
| TB-005-J | 3 dias reais (72 candles) combinados no Windows | RUNTIME_VALIDATED (offline) | [relatório](validation/TB-005-J-BTCUSDT-MULTI-DAY-2025-01-02-04.md) |
| TB-005-K | Pesquisa EMA/SMA retrospectiva sobre os 72 candles | IMPLEMENTED; **resultado real pendente** | [PR #13](https://github.com/maykomguerra/trader-binance/pull/13) |

**Testes:** 245 testes Python (stdlib `unittest`) + testes/typecheck/build da UI, no CI de todo PR para `develop`.

## Limites que continuam valendo

- `UNVERIFIED_SIDECAR_ORIGIN` e `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`: origem dos arquivos e momento de recebimento não são autenticados.
- Nenhum resultado de estratégia sobre dados reais foi registrado; nenhuma estratégia é candidata a operação.
- Não implementado: adaptador Binance (Testnet/Demo), Risk independente, ledger/estado financeiro, paper trading.
- **Autorização financeira: nenhuma.** Sem SDK, credenciais, ordens, paper/demo conectado ou capital.

## Backlog (ordem proposta, não autorizada)

1. Fechar TB-005-K com resultado real; decidir se TB-005 continua (mais dados/pares) ou encerra.
2. Critérios objetivos de promoção de estratégia (o que precisa ser verdade para ir a paper trading).
3. Estado financeiro auditável e Risk independente (offline).
4. Estudo Binance Spot Testnet × Demo Trading (sem conectar contas).
