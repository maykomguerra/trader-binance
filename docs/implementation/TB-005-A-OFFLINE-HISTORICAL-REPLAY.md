# TB-005-A — Consulta histórica e replay causal Spot, 24/7 (primeira fatia)

**Status:** IMPLEMENTADO/PUBLICADO EM `develop` — [PR #5](https://github.com/maykomguerra/trader-binance/pull/5) integrado, commit squash `37cbe298afa944b76b2852db04b4fffabe1411ed`. [CI da candidata](https://github.com/maykomguerra/trader-binance/actions/runs/42529539960) e [CI pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42529617853) SUCCESS. **Não** equivale a backtester ou motor de execução.  
**Base do Trader Binance:** `develop@6a7d0a9b1f4e8590cb78ca4b3bb4b4dc19479acd`.  
**Referência CODEX Trader:** `develop@a6809d9ad175c0f331bfe0658082c8230fe7881e` (somente leitura).  
**Condição de produto:** Binance Spot, offline, `Decimal`/UTC, sem ordens, sem conta e sem depósitos.

## Reutilização efetiva e compatibilidade

A origem **tem contratos funcionais de consulta histórica e projeção**, mas não foi encontrado motor completo de backtesting para transplante direto. Referências verificadas no SHA fixado:

| Origem CODEX Trader | Identidade blob | Evidência e reutilização |
| --- | --- | --- |
| [`historical_query.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/core/historical_query.py) | `3b4f5c73` | `HistoricalQuery`, `HistoricalSatisfaction`, elegibilidade até `as_of`. **Adaptamos** a ideia de janela e warmup, sem `SessionContext`. |
| [`market_bar_coverage.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/core/market_bar_coverage.py) | `f177752d` | Grade de intervalos esperados, status/coverage, verificação. **Adaptamos** a grade para UTC 24/7 e um tipo `Candle` já existente. |
| [`market_bar_temporal.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/core/market_bar_temporal.py) | `421855d9` | Status `AVAILABLE`, `NOT_YET_AVAILABLE`, `CONFLICTING`, `INCOMPLETE` como referência de desenho, sem sua interface de sessão. |
| [`market_bar_temporal_service.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/services/market_bar_temporal_service.py) | `27579ce3` | Projeção de versões históricas, conflitos, distinção de timestamps. **REFERÊNCIA**: dependências extensas, não copiar runtime completo. |
| [`test_historical_query.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/tests/test_historical_query.py) | `3446af96` | Casos de look-ahead, gaps, ordem, warmup, as-of. **Casos adaptados** em unittest do Trader Binance. |
| [`test_market_bar_historical_query_adapter.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/tests/test_market_bar_historical_query_adapter.py) | `e1526e6d` | Falha fechada e preservação de argumentos. Referência para testes; não importar o adaptador NYSE. |

**Por que não copiar literalmente?** Os módulos do CODEX incluem `session_context`, `RTH`, `America/New_York`, calendário `US`, fechamento por sessão, objetos temporais e normativos próprios. Importar a árvore inteira para cripto Spot (24/7) aumentaria o acoplamento e exigiria renomear contratos congelados. Em vez disso, `src/trader_binance/replay.py` reaproveita os algoritmos conceituais e a matriz de casos críticos no domínio Python já construído na TB-003. **Não foram copiados arquivos externos byte a byte** nem contratos congelados.

A pesquisa [TB-REUSE-001](../research/TB-REUSE-001-EXTERNAL-CODE-AND-RESULTS.md), honest-backtester e crypto-strategy-backtest permanecem **referências futuras de cenários de execução/walk-forward**, não dados de lucro garantido nem dependência desta fatia.

## O que foi implementado

- `CandleReceipt` (candle imutável TB-003 + horário recebido e horário de confirmação explícito). Um evento fechado não se torna elegível no replay antes do maior timestamp relevante.
- `HistoricalWindow` (pair, intervalo UTC e período `timedelta`, `as_of`, warmup `required_bars`, limite de alocação).
- `query_historical(evidence, query)` sem I/O, com grade temporal 24/7, independente da ordem de recebimento, deduplicação idempotente e estados por intervalo.
- Estados `AVAILABLE`, `MISSING`, `FORMING`, `NOT_YET_AVAILABLE`, `CONFLICT`; agregado `SATISFIED`/`INSUFFICIENT`/`CONFLICTING`.
- **Falha fechada:** quando algum intervalo falta, está em formação, não tinha chegado em `as_of` ou conflita, o retorno `bars` é **vazio**; slots mantêm diagnóstico, sem exposição de preço incerto. Série completa pode alimentar os indicadores já existentes da TB-003, sem novo cálculo SMA/EMA.
- Testes `tests/test_historical_replay.py` incluindo madrugada sem fechamento, look-ahead, atraso no recebimento/fechamento, ausência, conflito, evento duplicado, warmup, fonte/pair e ligação a `ema_close`.
- Exemplo `examples/offline_historical_replay.py` usa somente candles sintéticos com datas fixas.

## Limites e riscos pendentes

1. `closed=True`, `received_at` e `confirmed_at` são **declarações de fixture/ingestão futura**, não atestação externa assinada. Autenticidade da fonte não está demonstrada.
2. A cobertura é de uma janela cronológica fixa, pequena e totalmente em memória; não existe SQLite, leitura Binance, feed real, reparação de gaps, reconciliação, reprocessamento de eventos persistidos ou replay distribuído.
3. O modelo não fornece ordens/fills, avaliação de portfólio, comissões/slippage, regras de lotes Spot, estratégias operacionais ou lucro estimado. **TB-005 total permanece em andamento** e não deve ser marcada concluída nesta primeira fatia.
4. Não confundir aprovação de unidade temporal com qualidade `assess_candle` no presente; avaliação de frescor utiliza outro gate e relógio explícito.
5. A semântica `SATISFIED` significa cobertura histórica suficiente e causal, **não** permissão para operar nem validade de estratégia.
6. Sem licenças de terceiros importadas. Reuso de ideias de código do mesmo titular não transporta licenças/dependências de projetos externos.

## Verificações e aceite técnico da primeira fatia

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -p "test_*.py" -v
python examples/offline_historical_replay.py
```

**Evidência executada:** Python 3.13 `compileall`, testes unitários, exemplo offline, verificação do artefato TB-004 e limite de importações via [run 42529539960](https://github.com/maykomguerra/trader-binance/actions/runs/42529539960) no HEAD `9f4d00e647de788bf399fcd71e1e14cb6bf3b04f`. [Run 42529617853](https://github.com/maykomguerra/trader-binance/actions/runs/42529617853) SUCCESS no squash `37cbe298afa944b76b2852db04b4fffabe1411ed`. Sem dependências Python runtime externas, SDK ou rede.

**Próximo recorte TB-005-B (ainda não iniciado):** estudar e adaptar custos, fills virtuais, execução na barra seguinte, confirmação de fills e walk-forward; comparar primeiro o próprio CORE (inclusive SQLite), honest-backtester e crypto-strategy-backtest. Exigir parâmetros específicos Spot e contabilidade auditável, sem transpor regras de alavancagem ou sessão de NYSE. Somente simulação offline; qualquer papel financeiro exige mandato separado.
