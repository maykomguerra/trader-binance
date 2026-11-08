# TB-005-E — Avaliação walk-forward por janelas móveis, offline e sintética

**Situação inicial:** implementação candidata em branch isolada; CI e PR a verificar.  
**Baseline destino:** `trader-binance/develop@44d8160648e20f442d05a2aee82add04eda071c6`.  
**Origem CODEX Trader:** `develop@a6809d9ad175c0f331bfe0658082c8230fe7881e`, somente leitura.  
**Escopo:** pesquisa com candles artificiais, sem autorização operacional, sem API/SDK Binance, sem credenciais, ordens ou capital.

## Decisão técnica: reuse o nosso núcleo em vez de portar outro backtester

- [CODEX Trader I08B `offline_strategy_holdout_export.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/services/offline_strategy_holdout_export.py) e [testes](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/tests/test_offline_strategy_holdout_export.py): cenário de configuração travada antes do teste, mutação de dados futuros não altera decisões anteriores e falha fechada. A mecânica foi **adaptada** nas TB-005-D/E, sem transplantar `SessionContext`, valores `float64`, RTH ou contratos normativos.
- [pooriag/crypto-strategy-backtest `walkforward.py`](https://github.com/pooriag/crypto-strategy-backtest/blob/fd210a38e4786b31acd06bc081dca9d79ecd3ff4/src/cryptobt/walkforward.py) (MIT, blob `4bafeb8bfbf46ac172848c45da78c5ec9c325f23`): ideia de treinamento móvel e teste imediatamente posterior, sem otimizar no OOS. O módulo usa pandas/numpy, dias e concatenação de posições em um único backtest; isso **NÃO foi portado** nem incorporado como dependência.
- Reuso **direto** no Trader Binance: `evaluate_sealed_holdout` de TB-005-D (janelas, seleção, custos), `evaluate_alignment_research` de TB-005-C (benchmark + métricas), com `query_historical`, EMA/SMA e simulador Spot das TB-003/005-A/B. Nada é duplicado.

## Contrato implementado

`RollingWalkForwardPlan` fixa o plano de holdout (tamanhos treino/teste, lista ordenada de parâmetros, saldo `Decimal`, taxa/slippage e estresses adversos) e quantidade de folds. A janela global tem **exatamente** `train_slots + folds * holdout_slots` candles; não há aceitação de cauda arbitrária nem truncamento dos últimos folds. São aceitos de 2 a 8 folds, com total máximo de 512 candles no recorte offline.

`evaluate_rolling_walk_forward` desloca o bloco de treino pelo tamanho do holdout a cada iteração (rolling/trailing), com teste de mesmo tamanho em seguida. **Testes futuros não se sobrepõem**; o treinamento de folds posteriores pode reutilizar dados de OOS anteriores porque, então, eles já fazem parte do passado disponível. Cada fold fixa `selection_locked_at` na fronteira de treino; compara configurações usando apenas dados encerrados/confirmados até essa fronteira. O OOS nunca é usado para resselecionar sua própria configuração. A saída mantém o histórico de períodos e da configuração escolhida em cada fold.

Se **qualquer** janela for insuficiente, conflitar ou receber um candle tarde demais, o resultado total é `BLOCKED`, expõe apenas o número e motivo da janela problemática e **nenhuma métrica de janelas parciais**. A integridade do histórico da TB-005-A e a seleção isolada da TB-005-D continuam vigentes.

## Métricas e limites para não enganar

Por fold, resultados de estratégia, buy-and-hold da mesma quantidade-base e permanecer em caixa, todos com o mesmo capital inicial **fictício** e custos. Variação da estratégia, contagem de resultados positivos/negativos/zero, quantas vezes a política selecionada mudou, pior janela, média e soma dos resultados **independentes**; estresses de taxas e slippage **predeclarados** agregados por cenário.

**A soma de variações independentes NÃO é lucro de um portfólio, nem uma curva de equity contínua, nem retorno composto.** Cada fold inicia caixa e posição do zero e aquece os indicadores dentro da própria janela, sem transportar posição, custo de fechamento, taxas de transição ou sinais entre folds. A última marcação de uma posição aberta é bruta (sem liquidar), conforme TB-005-B/C. Não usar essa soma como `total_pnl` real nem como evidência de rendimento sobre US$ 200 ao longo de todos os períodos.

A lista e as janelas são fixadas no código/exemplo, **mas não existe prova criptográfica externa** da data de registro anterior ao exame de resultados; não é protocolo de pesquisa pré-registrado inviolável. Seleção de parâmetros no treino pode sobreajustar; custo real depende da corretora/símbolo/liquidez. Sem dados financeiros verificados, o estudo não tem validade estatística nem inferência de rentabilidade.

## Evidência e validação

- `src/trader_binance/walk_forward.py` — tipos imutáveis, folds, bloqueio total e métricas descritivas.
- `tests/test_walk_forward.py` — janelas OOS sem sobreposição, conservação de cortes, seleção causal, mutações no futuro preservando o passado, equivalência ao `evaluate_sealed_holdout` já aprovado, benchmarks, estresse, gaps, conflitos e limites.
- `examples/offline_walk_forward.py` — 48 candles sintéticos (treino 12 + três testes consecutivos de 12) e três candidatos EMA/SMA com US$ 200 fictícios. Imprime cada fold, resultados positivos/negativos, estresses e ressalvas.
- `.github/workflows/core-offline.yml` — valida a suíte Python completa e o exemplo, sem rede ou SDK.
- Nenhuma instalação Python runtime externa.
- Regressão de precisão: somas e médias decimais são verificadas com contexto local de 34 dígitos; os testes não dependem da precisão global do processo.
- Regressão de mutação: a substituição de um holdout futuro precisa alterar observações com sinais e fills, não apenas preços de uma tendência baixista que mantém o modelo long-only em caixa.

Na raiz do projeto, para validação local:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -p "test_*.py" -v
python examples/offline_walk_forward.py
```

**TB-005 geral continua EM ANDAMENTO.** Não implementados: backtest de dados reais autênticos, carteira financeira contínua entre folds, walk-forward com transições e custos, filtro Spot Binance oficial, limites de risco independentes, ledger persistente, liquidez/livro de ordens, comunicação API, paper/demo/live. Evidência sintética não autoriza uso de capital.
