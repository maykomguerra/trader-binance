# TB-003 — Núcleo offline de mercado cripto e indicadores

**Status:** IMPLEMENTADO / PUBLICADO NA `develop` pelo [PR #3](https://github.com/maykomguerra/trader-binance/pull/3), squash `52ed44d2c2d7c51fc6dc6fd82fc813f1089e07ed`; [CI de integração](https://github.com/maykomguerra/trader-binance/actions/runs/42525155760) `SUCCESS`. Não ratificado como autoridade financeira nem validado em mercado.  
**Baseline destino:** `trader-binance/develop@e14f9173950eea93dfcd03c0773e3687eab8a343`.  
**Referência origem:** `codex-trader/develop@a6809d9ad175c0f331bfe0658082c8230fe7881e`.  
**Escopo autorizado:** incremento **offline**, sem rede, SDK, credenciais, ordens ou capital real.

## Escolha técnica e reuso

Foram analisados na origem os arquivos [`market_bar.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/core/market_bar.py) (blob `4705e108`), [`market_series.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/core/market_series.py) (blob `463d572e`), [`data_quality.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/core/data_quality.py) (`344208b6`), [`feature_engine.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/core/feature_engine.py) (`25fa753a`), [`ema_kernel.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/core/ema_kernel.py) (`f6dc601b`) e [`sma_kernel.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/core/sma_kernel.py) (`61242120`), além dos testes e das fronteiras normativas pertinentes.

**Decisão:** não transplantar o subsistema completo da origem, pois carrega dependências históricas, contratos congelados e semântica de sessões americanas, que exigiriam grande refatoração. Reutilizamos os **conceitos e casos de borda**, implementando contratos locais mínimos, expressamente distintos dos contratos congelados do CODEX. Não há equivalência semântica automática com a EMA/SMA binary64 congelada da origem.

## Componentes criados no Trader Binance

- `src/trader_binance/market.py`: `SpotSymbol` (venue + base/quote explícitos) e `Candle` imutável com timestamps UTC, timeframe, OHLC `Decimal`, volumes base/quote fracionários, fonte, identidade de evento e declaração de fechamento.
- `src/trader_binance/quality.py`: resultado GOOD/BAD e motivos `USABLE`, `OPEN_CANDLE`, `FUTURE_CANDLE`, `STALE_CANDLE`, com `as_of` e tolerância de idade explicitamente fornecidos. **Não consulta o relógio local**.
- `src/trader_binance/indicators.py`: SMA com últimas N barras; EMA com seed SMA inicial e sequência causal completa. Precisão decimal fixa 34; provenance de IDs de entrada; sem `float`.
- `tests/test_offline_core.py`: unittest da stdlib com cenários de precisão, volumes fracionários, UTC, dados inválidos, consistência OHLC, disponibilidade temporal, look-ahead, warm-up, gaps, IDs duplicados e determinismo.
- `examples/offline_indicators.py`: demonstração sintética sem fonte externa, conta ou ordem.
- `.github/workflows/core-offline.yml`: Python 3.13, compileall, unittest, inspeção superficial de imports de conectividade.
- `pyproject.toml`: estrutura de pacote Python sem dependências runtime.

## Contratos e limites

1. `Decimal` somente no domínio de preços e volumes; dados de API futuramente serão convertidos explicitamente a partir de strings, nunca de float binário.
2. `closed=True` **declara** um fechamento; não é evidência externa verificada. A autenticação/correspondência de eventos fica para módulos de ingestão futuros.
3. O núcleo valida estrutura de candles. Qualidade temporal e admissão de sequência são estágios diferentes; nenhum sinal de estratégia é emitido.
4. Indicadores exigem barras **fechadas, contíguas, homogêneas e estritamente anteriores/iguais ao `as_of`**, sem gaps nem look-ahead.
5. O período e o anchor histórico alteram a EMA; não interpretá-la como `EMA estabilizada`, indicador lucrativo ou previsão de mercado.
6. `venue = BINANCE` é apenas uma string de domínio da fixture; **não significa conexão com a Binance**.
7. Os valores derivados ainda não chegam ao Dashboard React; não alegar integração Python-frontend.
8. Nenhuma regra `exchangeInfo` ou `tickSize`/`stepSize` está implementada. Essas exigirão análise oficial e autorização própria antes de qualquer execução simulada ou financeira.
9. Este projeto é independente do CODEX Trader. Sem alterações na origem, cópia de licenças ou importação de ADRs/contratos congelados.

## Verificações

Na raiz do repositório, com Python 3.13:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -p "test_*.py" -v
python examples/offline_indicators.py
```

**Evidências verificadas:** [CI do HEAD do PR](https://github.com/maykomguerra/trader-binance/actions/runs/42525025243) `SUCCESS` no commit `1ffa38a17075b976be81c6609509cd3120dc785c`; [CI pós-merge na develop](https://github.com/maykomguerra/trader-binance/actions/runs/42525155760) `SUCCESS` no commit `52ed44d2c2d7c51fc6dc6fd82fc813f1089e07ed`. Pipeline executou `compileall`, unittest stdlib e cheque superficial de importações de SDK/rede. Os 29 testes são de domínio offline, não operações reais. Códigos e docs podem mudar sem ampliar permissões.

**Próxima frente:** TB-004 — integração offline dos resultados de indicadores à UI e posterior estudo de persistência/replay histórico, em escopo próprio. Nenhuma autorização de API, demo, paper ou live decorre desta entrega.
