# TB-005-B — Simulador Spot offline com custos e preenchimento hipotético

**Situação:** IMPLEMENTADO / PUBLICADO EM `develop` pelo [PR #6](https://github.com/maykomguerra/trader-binance/pull/6), squash `745be09c0fa355b5bdfe5c7fb739e98ac7771a0f`, [CI do PR](https://github.com/maykomguerra/trader-binance/actions/runs/42531347099) e [CI pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42531434237) `SUCCESS`. Não equivale a backtest completo ou autorização operacional.  
**Origem no destino:** `trader-binance/develop@efc72e0498a2a4d5b52ce18f3fa257e11cb13626`.  
**Fonte CODEX Trader (leitura):** `codex-trader/develop@a6809d9ad175c0f331bfe0658082c8230fe7881e`.  
**Referência externa contextual (MIT):** [honest-backtester, commit 05c7a8b](https://github.com/0xRuAI/honest-backtester/tree/05c7a8bc6dcd1b3bb8efcf95a0c3c5340c2c0577), `backtester/engine.py`, `tests/test_execution_realism.py`; [crypto-strategy-backtest, commit fd210a3](https://github.com/pooriag/crypto-strategy-backtest/tree/fd210a38e4786b31acd06bc081dca9d79ecd3ff4), `src/cryptobt/backtest.py`.

## 1. Reuso por adaptação, não verdade importada

- `src/trader_binance/market.py` e `replay.py` (TB-003/TB-005-A) são a origem **efetivamente reutilizada** do próprio Trader Binance; `query_historical` continua responsável por gaps, conflitos, sequência e gates as-of.
- A origem CODEX Trader forneceu semântica de histórico causal, identidade e disponibilidade de candles, mas seus contratos dependem de `SessionContext/RTH` e não são copiados.
- `honest-backtester` e `crypto-strategy-backtest` inspiram **cenários de teste e timing posterior ao sinal**; não copiamos seu motor financeiro, Python `float`, funding, alavancagem ou padrões de taxas. Não importamos bibliotecas nem criamos dependência de terceiros.
- Nenhuma estratégia ganhou alegação de desempenho. Nenhum código de produção de corretora foi reutilizado.

## 2. Contrato mínimo da TB-005-B

`src/trader_binance/offline_backtest.py` declara:

- `OfflineIntent`: hipótese de pesquisa `BUY/SELL` com `source_event_id`, momento de decisão e quantidade-base `Decimal`; **não** contém endpoint nem credencial.
- `CostAssumptions`: taxa taker, slippage (em bps) e notional mínimo de cenário, **sempre configuráveis** e **não considerados regras oficiais da Binance**.
- `simulate_spot_next_open`: aceita receipts, janela histórica, hipóteses, saldo virtual inicial e custos; retorna fills **hipotéticos** e rejeições justificadas.
- `SimulatedFill`: preço de referência na abertura da **próxima** barra, ajustado adversamente por slippage; comissão na moeda de cotação; nenhuma previsão de execução real.
- `EquityPoint`: caixa e base simulados, marcação bruta pelo fechamento histórico (não desconta hipotética liquidação); trajetória imutável sem persistência.
- `OfflineSimulationResult`: status `COMPLETE/BLOCKED`, fills/rejeições, saldo, base, taxas totais e variação de patrimônio bruto no corte.

**Fronteiras:** somente Spot comprado/à vista (long-only). Sem alavancagem, margem, empréstimo, funding, short, maker/limit orders, stop/target, parcial, spread/book, liquidez, stepSize, tickSize, ativos BNB como moeda de taxa ou API da Binance. Compra rejeitada sem caixa incluindo taxa, venda rejeitada sem posição-base, preço ajustado apenas por slippage configurada, notional mínimo como cenário opcional. Não representar os resultados como fills prováveis do mundo real.

## 3. Causalidade e falha fechada

A cobertura histórica e a verificação `as_of` são sempre aplicadas primeiro. Um único intervalo ausente, em formação ou conflitante retorna `BLOCKED` **sem fills**, evitando cálculo em histórico parcial.

Mesmo com histórico globalmente válido, cada sinal só é elegível caso sua barra de origem esteja fechada, recebida e confirmada no instante `decision_at`. A decisão deve ocorrer antes ou exatamente na abertura do candle seguinte, pois o simulador admite preenchimento instantâneo nessa abertura **apenas como hipótese idealizada de zero latência**. Se a evidência chega depois desse instante, o preenchimento é rejeitado — não há compra retroativa com conhecimento futuro.

Os candles de entrada/saída devem vir de uma única janela Spot contínua, e uma identidade de sinal não pode repetir. O código não gera sinais com uma estratégia; eles são fornecidos em fixtures para testar a mecânica. A produção causal de hipóteses/sinais será uma etapa própria antes de calcular eficácia de estratégias.

O PnL exibido é a diferença entre patrimônio **bruto marcado** no último fechamento e o saldo inicial; taxas reais, imposto, disponibilidade de ativos/ordens e preço de liquidação final permanecem desconhecidos. Em particular, a marcação de uma posição aberta não é PnL realizado.

## 4. Validação

- `tests/test_offline_backtest.py`: 23 testes novos, cobrindo preço na barra posterior, precisão `Decimal`, taxa e slippage, caixa insuficiente, ausência de short, não preenchimento parcial, notional mínimo parametrizado, recebimento atrasado, confirmação atrasada, decisão anterior ao fechamento, sinal tardio, histórico faltante/conflitante, ordem temporal, deduplicação e ausência de fills em falha.
- `examples/offline_spot_backtest.py`: cenário sintético com saldo inicial **fictício** de USD 200, taxa 10 bps e slippage 5 bps **hipotéticos**, sem conexão de corretora.
- `.github/workflows/core-offline.yml`: testes stdlib Python 3.13 e exemplo, sem instalação de SDK. **Evidências verificadas:** [run PR 42531347099](https://github.com/maykomguerra/trader-binance/actions/runs/42531347099) `SUCCESS` no SHA `dc0cc1ae6e1b65a87ba9682d3e34190a1691412a`; [run develop 42531434237](https://github.com/maykomguerra/trader-binance/actions/runs/42531434237) `SUCCESS` no commit squash `745be09c0fa355b5bdfe5c7fb739e98ac7771a0f`. O CI cobre o contrato **offline**, não a execução de mercado.

Para rodar na raiz do repositório, com Python 3.13:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -p "test_*.py" -v
python examples/offline_spot_backtest.py
```

## 5. Pendências explícitas (TB-005 total continua aberta)

Antes de classificar como **backtesting de estratégia validado**, faltam pelo menos integração causal das decisões de estratégia, benchmark buy-and-hold e ficar em caixa, testes de regime e fora da amostra, stress de custos, execução com spread/liquidez e fills parciais, stop/target simultâneos de forma conservadora, filtros Spot reais e relatórios robustos. Ledger persistente e motor de risco independente são frentes posteriores. Paper/Demo Testnet conectado exige autorização expressa.

**Próxima frente:** TB-005-C — integrar sinais causais produzidos exclusivamente de informações admitidas pelo replay, benchmark ficar em caixa/buy-and-hold e métricas offline, sem duplicar o motor de custos nem ampliar escopo operacional.
