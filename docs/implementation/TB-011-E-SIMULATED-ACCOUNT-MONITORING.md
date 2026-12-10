# TB-011-E — Monitoramento: relatório da conta simulada e página "Conta simulada"

**Estado: RUNTIME_VALIDATED (offline).** Dados sintéticos no CI; relatórios das execuções reais de 2024 gerados e abertos na página na máquina do Owner em 2026-12-06 ([resultado](../validation/TB-011-E-SIMULATED-ACCOUNT-2024-RUNTIME-RESULT.md)). Fatia TB-011-E do [plano TB-011](../architecture/TB-011-PLATFORM-BUILD-PLAN.md). Só lê os arquivos que o loop da [TB-011-D](TB-011-D-OFFLINE-PAPER-LOOP.md) já grava. Não muda limite da D-018 nem o capital virtual da D-037. Sem Binance, SDK, credenciais, rede, ordens reais ou dados de 2025–2026.

## Definição da fatia

| Item | Conteúdo |
| --- | --- |
| Objetivo | Ver a conta simulada como um operador veria: patrimônio, caixa, posições, decisões de risco por motivo, recusas da corretora, kill switch, poeira e alertas. |
| Estado inicial | `develop` em `2a84c09` (PR #65); TB-011-B/C/D mergeadas, 2024 rodado na máquina do Owner. |
| Reaproveitado | `FinancialLedger.open` (replay e cadeia, TB-011-B), `verify_order_log` (TB-011-C), `verify_audit` (TB-007-A), `verify_journal` (TB-009-A), `verify_tick_log` e constantes de `paper_loop` (TB-011-D); padrão de fixture gerada pelo Python e conferida no CI da TB-004; `AppShell`, `StatePanel` e estilos da UI TB-002. Nenhum código externo. |
| Aceite (plano) | Os números da tela batem com a releitura do ledger; teste de UI com fixture; nenhuma chamada de rede. |
| Restrições | `src/` só stdlib e sem rede (D-002, D-004); a UI não calcula valor financeiro; a pasta da execução não é alterada. |

## O que foi feito

- **`src/trader_binance/paper_report.py`** — `build_paper_report(run_dir)` (somente leitura):
  - verifica de novo as cinco cadeias SHA-256 e compara as cabeças com as de `summary.json`;
  - refaz pelo ledger patrimônio, caixa, retorno, queda máxima marcada, PnL realizado/não realizado, taxas e posições (com última marcação), e confere cada valor com `summary.json` (`reconciliation`). A tela mostra o valor do ledger; divergência vira alerta `RECONCILIATION_MISMATCH`;
  - se o ledger não verifica, **nenhum valor financeiro** é exportado (`account: null`);
  - ordens no estado final, ordens recusadas (com marcação de filtro de mínimo), decisões de risco por ação/veredito/motivo, recusas por mínimo de ordem, diário (últimos 14 dias), curva diária de patrimônio, kill switch (inclusive arquivo `KILL_SWITCH` presente mas ainda não lido), poeira;
  - taxa **estimada** (taxa declarada sobre execução simulada) separada da **observada**, que é sempre `null` (`NONE_OFFLINE_SIMULATION`);
  - alertas `CRITICAL`/`WARNING`/`INFO`; o relatório nunca contém caminho local nem horário de relógio.
- **`examples/export_paper_report.py`** — `--run-dir X --out Y` junta a execução principal e `X-200usdt` (se existir) num arquivo `TB-PAPER-ACCOUNT-BUNDLE/v1`; `--fixture --write|--check` gera/confere `frontend/src/generated/tb011-paper-account.json` com três execuções **sintéticas** (D4_MA50 em 10.000 e 200 USDT; BUY_HOLD_BTC com kill switch manual). O CI confere a fixture.
- **UI, rota `#/paper` "Conta simulada"** (`frontend/src/pages/PaperAccountPage.tsx`, `frontend/src/data/paper-account.ts`): faixa "SIMULAÇÃO OFFLINE · CONTA VIRTUAL · SEM CONEXÃO BINANCE · SEM ORDENS REAIS", selo SIMULADO em todos os valores, abas por conta, alertas, métricas, curva, posições (poeira destacada), kill switch, risco, recusas, últimas ordens, diário, integridade e reconciliação. Botão "Abrir relatório local" lê um JSON no próprio navegador (nada é enviado). Validação fechada: arquivo sem `simulated: true`, com taxa observada, número fora do formato decimal ou esquema desconhecido é recusado. Números arredondados só para exibição, por string/BigInt, sem ponto flutuante. Nenhum botão de ordem.

## Como usar (máquina do Owner, depois da TB-011-D)

```powershell
$env:PYTHONPATH = "src"
python examples/export_paper_report.py --run-dir C:\TraderBinanceData\paper\d4-2024 `
  --out C:\TraderBinanceData\paper\d4-2024-report.json
cd frontend; npm run dev   # abrir #/paper e "Abrir relatório local"
```

## Testes

- `tests/test_paper_report.py` (7): números iguais à releitura do ledger e ao `summary.json`, pasta intocada e sem caminho local; posição marcada e conta só em caixa; ledger adulterado sem valores financeiros; `summary.json` editado sinalizado; kill switch pendente e ativo; recusas por mínimo e poeira; CLI com a execução de 200 USDT e fixture atualizada.
- `frontend/src/data/paper-account.test.ts` (3) e `frontend/src/pages/PaperAccountPage.test.tsx` (3): validação fechada, formatação decimal, valores da tela iguais aos da fixture, selo SIMULADO, abas de 200 USDT e kill switch, arquivo local aceito (poeira e recusas) e recusado (JSON inválido, taxa observada, ledger não verificado), `fetch` nunca chamado.

Núcleo: 456 testes OK; `ruff check src tests examples research` OK; UI: typecheck, 23 testes e build OK.

## Limites

`OFFLINE_SIMULATION_ONLY`, `VIRTUAL_CAPITAL_NO_DEPOSIT`, `FEES_ESTIMATED_NOT_OBSERVED`, `DECLARED_FILTERS_UNVERIFIED`, `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`, `NO_PARTIAL_FILLS_NO_BOOK`, `EXERCISE_STRATEGIES_NOT_CANDIDATES`, `NO_TRADING_AUTHORIZATION`. A curva é desenhada com números de ponto flutuante só para a escala do gráfico.
