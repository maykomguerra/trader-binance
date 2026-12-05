# TB-005-C — Sinais causais EMA/SMA e comparação de cenários offline

**Situação atual:** IMPLEMENTADO / PUBLICADO EM `develop` pelo [PR #7](https://github.com/maykomguerra/trader-binance/pull/7), squash `957385cdd760f4d0af85114adf20e3a926d4cea7`; [CI PR](https://github.com/maykomguerra/trader-binance/actions/runs/42532603411) `SUCCESS` no HEAD `484110204cef1b6e7282960d1f4182c7f9dce97e` e [CI pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42532673658) `SUCCESS` no squash, **95 testes**. Não ratificado como estratégia de trading nem validado em condições financeiras reais.  
**Baseline:** `trader-binance/develop@3ce870a5a2932eaf4a4a056050f193a2762700b1`.  
**Origem consultada:** `codex-trader/develop@a6809d9ad175c0f331bfe0658082c8230fe7881e`, em modo somente leitura.  
**Objetivo:** avaliar regras quantitativas simples e *explicitamente hipotéticas*, não comprovar capacidade preditiva ou resultado financeiro.

## Código reaproveitado, rejeitado e adaptado

| Origem | Identificação | Uso neste incremento |
| --- | --- | --- |
| Trader Binance TB-003 `indicators.py` | cálculo EMA/SMA `Decimal`, já aprovado | **Reuso direto** de `ema_close` e `sma_close`. Nenhuma duplicação de kernels no sinalizador. |
| Trader Binance TB-005-A `replay.py` | `query_historical` causal, conflitos, horários de recebimento | **Reuso direto** com `as_of` específico em cada barra de decisão; não basta saber que o histórico completo esteve disponível ao final. |
| Trader Binance TB-005-B `offline_backtest.py` | saldo e preenchimento hipotético com custo/latência idealizada | **Reuso direto** para estratégia, ficar em caixa e buy-and-hold. |
| [CODEX Trader `ema_sma_close_alignment_strategy.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/core/ema_sma_close_alignment_strategy.py) | blob `f8be3fb25e3a7675497f6bb4abc7cd16990bd13d`; estados acima/abaixo/igual, validação de tipos/tempo | **Adaptação da lógica conceitual e de casos de teste** para Spot 24/7 `Decimal`. Não copiamos `FeatureObservation`, registros normativos, contextos NYSE, hash do contrato congelado nem `float64`. |
| [CODEX Trader `test_ema_sma_close_alignment_strategy.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/tests/test_ema_sma_close_alignment_strategy.py) | blob `3493ff5a861f1ddaccc8ae28fb7ae8302921f9fb`; igualdade, desalinhamento e falhas | **Adaptados** como testes de geração de sinais e ausência de dados admitidos. |
| [CODEX Trader `offline_strategy_holdout_export.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/services/offline_strategy_holdout_export.py) | blob `42de0372e314e50aaf6dc27060e9331b97212995` | **Referência futura** para holdout/walk-forward; não portar sem adaptar regimes e contratos de sessão. |
| `pooriag/crypto-strategy-backtest` e `honest-backtester` | referências registradas no [TB-REUSE-001](../research/TB-REUSE-001-EXTERNAL-CODE-AND-RESULTS.md) | Referência de benchmarks/custos e proteção de causalidade. Não importados nem executados. |

Não copiamos linha a linha o código de terceiros. O CODEX Trader tem contratos de observação congelados e funções de kernels que assumem `float`; estes permanecem independentes do modelo de domínio cripto definido na TB-003. Fontes externas não transferem permissões ou licenças por inferência.

## Recorte implementado

`src/trader_binance/strategy_research.py` define `AlignmentResearchPolicy` com períodos EMA/SMA distintos (mínimo 2) e quantidade-base fixa `Decimal`, `CausalObservation` com status WARMUP, NOT_ADMITTED, EMA_ABOVE_SMA, EMA_BELOW_SMA e EQUAL; `ResearchComparison` reúne os resultados e métricas de três cenários.

Cada observação depois do warmup consulta novamente a **janela histórica prefixada até o fechamento daquele candle** com `as_of` exatamente nesse instante. Somente se todos os candles daquele prefixo estivessem recebidos e confirmados até então as duas médias são calculadas e comparadas. Se a fonte só ficou disponível mais tarde, há `NOT_ADMITTED` sem EMA/SMA e sem sinal retroativo.

Política de sinal, meramente didática: quando EMA ultrapassa SMA e o último estado admissível não era acima, gerar hipótese BUY; quando EMA cai abaixo da SMA e o estado anterior admitido era acima, gerar hipótese SELL. Igualdade não gera sinal e não altera o estado anterior; histórico não admitido restaura estado desconhecido. A avaliação exclui o último candle, pois não existe uma abertura posterior na janela onde hipoteticamente executar.

**Não é estratégia aprovada, recomendada, otimizada ou automatizada em ambiente externo.** Nenhum preenchimento é possível no mesmo candle da decisão; os sinais são apenas hipóteses de teste. **Limitação temporal importante:** a fronteira entre fechamento de um candle e abertura do próximo coincide no mesmo timestamp UTC. O preenchimento hipotético instantâneo da TB-005-B permite igualdade de instantes, mas exige identidade do candle de fill distinta e posterior na sequência. Não modela latência, microestrutura nem possibilidade real de negociar nesse exato instante. A geração de sinal não observa saldos; o simulador rejeita falta de caixa ou posição. Isso pode resultar em rejeições mesmo com uma regra de sinal consistente.

## Benchmarks e métricas

A comparação utiliza o **mesmo saldo inicial fictício**, a mesma configuração de taxa taker/slippage e a mesma quantidade-base fixa para a estratégia e o benchmark buy-and-hold (uma compra na abertura posterior ao primeiro candle, com posição até o último fechamento). O terceiro cenário mantém 100% do caixa, sem custos.

Isso **não significa exposição ao risco equivalente**: a quantidade fixa pode consumir percentuais diferentes do caixa em tempos de entrada distintos. O benchmark também não é necessariamente 100% investido; se o caixa não comporta compra, sua hipótese pode ser rejeitada. Comparar resultados com essa ressalva explícita.

Métricas offline: patrimônio **bruto marcado** no último fechamento, diferença ante caixa inicial, retorno simples %, drawdown máximo da trajetória de marcação bruta, taxa total hipotética, número de fills hipotéticos, rejeições e posição final. **Uma posição aberta não é liquidada no fim; taxas para encerrar a posição não foram aplicadas.** Não há `win rate`, `profit factor` nem `Sharpe` confiável, pois não existe ledger de trades realizados completo, dados de mercado real ou série validada para essas medidas. Não interpretar perdas sintéticas como previsão real, nem ganho como promessa.

O desempenho do cenário é intencionalmente negativo para evitar reforçar conclusões triunfalistas a partir de fixtures artificiais.

## Testes e limites

- `tests/test_strategy_research.py` cobre períodos inválidos, warmup, igualdade, compra/venda coerentes, custos, perda simulada, caixa insuficiente, reversão histórica, atraso de recebimento, falta de dados, ordem dos receipts, decisões após corte e orçamentos de memória.
- `examples/offline_strategy_comparison.py` imprime comparações legíveis sem usar Binance, internet, conta financeira nem ordens conectadas.
- `.github/workflows/core-offline.yml` executa o exemplo mais a suite existente. Códigos/CI só são `VALIDADOS` se houver execução efetiva associada ao SHA.

**Não implementado:** recomposição de equity para liquidação total líquida, taxa real Binance, filtros de símbolos, volume e liquidez, latência real, partial fills, stop/target, carteira/ledger persistente, gerência de risco independente, períodos fora da amostra, walk-forward e comparação por regimes. Isso permanece em próximas fatias de TB-005 ou fases posteriores.

## Comando local

Na raiz `C:\Projetos\trader-binance`, com Python 3.13:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -p "test_*.py" -v
python examples/offline_strategy_comparison.py
```

**Evidência de demonstração:** cenário sintético com US$ 200 fictícios e taxas/slippage hipotéticas: estratégia −US$ 30,315015, buy-and-hold de mesma quantidade −US$ 30,15005, caixa US$ 0. Não avaliar significância estatística com essa amostra; não generalizar qualquer resultado.

**Próxima frente:** TB-005-D — período fora da amostra/holdout e sensibilidade de parâmetros/custos, antes de estratégias reais. Sem conexão Binance ou autorização financeira.
