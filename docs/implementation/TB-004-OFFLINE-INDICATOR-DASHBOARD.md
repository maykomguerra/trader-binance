# TB-004 — Indicadores Python offline no Dashboard React

**Estado atualizado:** IMPLEMENTADO / INTEGRADO EM `develop` no [PR #4](https://github.com/maykomguerra/trader-binance/pull/4), squash `87eeb3e9b21bfc90545484058d17eec99300081e`; [CI Python pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42528772605) e [CI frontend pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42528772602) SUCCESS. Captura visual da seção Normal revisada pelo Owner. Cenários negativos cobertos por CI; não inferir revisão visual dos negativos.  
**Baseline:** `maykomguerra/trader-binance/develop@4a23ebd0b804ce4e49c10afd0dd7b53c8e0099ec` (TB-002/TB-003 concluídas e TB-REUSE-001 publicado).  
**Front prioritária:** única TB-004, sem introduzir negociação, conector, ORM, servidor ou dependências adicionais.

## Decisão de arquitetura: referências não são normas

A pesquisa [TB-REUSE-001](../research/TB-REUSE-001-EXTERNAL-CODE-AND-RESULTS.md) e a base do [CODEX Trader](https://github.com/maykomguerra/codex-trader) são **fontes de ideias e cenários de teste**. Não transplantamos regras de comissão, sessões NYSE, estratégia, backtest, execução, formatos de terceiros ou decisões de licença como se fossem contratos do Trader Binance.

**Nesta etapa não foi necessário copiar código externo.** Reaproveitamos apenas código **já existente no próprio Trader Binance**:
- `src/trader_binance/{market,quality,indicators}.py` (TB-003);
- `frontend/src/pages/DashboardPage.tsx`, `StatePanel.tsx`, classes CSS e seletor de cenário (TB-002).
- SDK Binance, Hummingbot, Freqtrade, risco de terceiros e motores de execução ficam fora do recorte.

## Fluxo de dados sem rede

```text
SpotSymbol + Candle (TB-003, Decimal, UTC)
  -> assess_candle(... as_of fixo, max_age explícito)
  -> SMA3/EMA3 calculadas exclusivamente pelo Python (somente se GOOD)
  -> src/trader_binance/offline_export.py
  -> examples/export_offline_dashboard.py --write
  -> frontend/src/generated/tb004-indicators.json
  -> parser de contrato estrito TypeScript (falha fechado)
  -> componente OfflineIndicatorsPanel no Dashboard React (só exibição)
```

O JSON é versionado, determinístico, auditável, sem `fetch`/`WebSocket`; `python examples/export_offline_dashboard.py --check` compara os bytes com o cálculo Python atual e falha se a exportação estiver desatualizada. Os indicadores financeiros são exportados como **strings decimais**, nunca numbers JavaScript, e não são recalculados no frontend.

A fixture usa apenas preços sintéticos de um instrumento identificado como `BTCUSDT`, sem obter preço da Binance. O par é uma identidade de domínio, **não fonte de cotação real**. A amostra usa intervalo de 1 minuto e timestamps UTC 2026-11-08 10:01–10:05. O resultado `GOOD` refere-se à validade **no corte histórico da fixture**, não à atualidade do dado em 2026/11 nem ao mercado agora.

## Estados seguros

- `normal`: `assess_candle` confirma GOOD no corte histórico; exporta exatamente SMA3/EMA3 com evento de origem e timestamp.
- `stale`: `as_of` acrescido de 10 minutos, janela de 2 minutos; qualidade BAD / STALE_CANDLE e indicadores **vazios**. Não exibir valor antigo como válido.
- `empty`: não há candles nem valores; não preencher automaticamente.
- `error`: falha **simulada** da fixture; nenhum número, nenhuma recuperação silenciosa.
- `unavailable`: fonte local indisponível (simulada); nenhum valor.
- Artefato inválido: parser em TypeScript retorna ERROR e zero valores, sem buscar dados alternativos.

Não foi integrado novo histórico/replay, live trading, Risk ou emissão de sinais.

## Testes e verificação

- `tests/test_offline_export.py`: não regressão do núcleo existente, valores Python, determinismo do serializador, rejeição de stale e estados negativos.
- `frontend/src/data/offline-indicators.test.ts`: estrutura do arquivo, strings decimais, proveniência, estados e falha segura em adulteração de JSON.
- `frontend/src/App.test.tsx`: checagem de apresentação e caso stale.
- `.github/workflows/core-offline.yml`: compara o JSON gerado ao commit atual (`--check`) e executa testes Python. `.github/workflows/ui-offline.yml`: TypeScript/Vitest/build.
- Para regenerar localmente: `python examples/export_offline_dashboard.py --write` na raiz; para validar: `python examples/export_offline_dashboard.py --check`.
- Do frontend: `cd frontend; npm ci; npm run dev`.

**Evidência no SHA exato do PR:** [Python 42527812191](https://github.com/maykomguerra/trader-binance/actions/runs/42527812191) e [UI 42527812068](https://github.com/maykomguerra/trader-binance/actions/runs/42527812068) SUCCESS em `909e0ccd18336b75ee5aeea11891f16cda9c759d`. **Evidência pós-merge:** [Python 42528772605](https://github.com/maykomguerra/trader-binance/actions/runs/42528772605) e [UI 42528772602](https://github.com/maykomguerra/trader-binance/actions/runs/42528772602) SUCCESS em `87eeb3e9b21bfc90545484058d17eec99300081e`. Testes não comprovam lucratividade ou conexão Binance.

## Próximo incremento (não autoriza execução)

Após validação da TB-004 e aceite do Owner, avançar para TB-005 (replay e backtesting causal), avaliando seletivamente casos de teste do CODEX Trader, honest-backtester e crypto-strategy-backtest. Não portar motores inteiros ou suas premissas financeiras. Risk/ledger virtual, integração Demo/Testnet e operação real permanecem etapas distintas, com permissões próprias.
