# TB-005-D — Holdout cronológico e estresse de custos, 100% offline

**Estado verificado:** IMPLEMENTADO / PUBLICADO EM `develop`, [PR #8](https://github.com/maykomguerra/trader-binance/pull/8) integrado, squash `9ece842e67cdf408a8630557a15e657b9c9a2557`. [CI HEAD do PR 42533819028](https://github.com/maykomguerra/trader-binance/actions/runs/42533819028) `SUCCESS` no SHA `42e117701d789b98ec16fd6c0f3e6cc9ed0e6098`; [CI pós-merge 42533914883](https://github.com/maykomguerra/trader-binance/actions/runs/42533914883) `SUCCESS` no squash, total **116 testes Python**. Somente domínio de pesquisa offline.  
**Baseline do Trader Binance:** `develop@dae8ed0d5e7f27d7c47984baa290c4e081140aac`.  
**CODEX Trader consultado (somente leitura):** `develop@a6809d9ad175c0f331bfe0658082c8230fe7881e`.  
**Autorização:** apenas pesquisa sintética offline; nenhuma API/SDK, credencial, ordem conectada ou transferência.

## Origem e decisão de reuso

O [CODEX Trader `offline_strategy_holdout_export.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/services/offline_strategy_holdout_export.py) (blob `42de0372e314e50aaf6dc27060e9331b97212995`) e seus [testes de holdout](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/tests/test_offline_strategy_holdout_export.py) (blob `fbe1c96bb1708ebe5fa8b010af35c73a5400b7a9`) demonstram invariantes importantes: fronteira temporal fixa, configuração declarada antes do corte, ausência de contaminação de resultados anteriores quando o holdout é alterado e rastreabilidade. **Não copiamos o runtime nem os contratos congelados**, pois o CODEX usa `MarketSeries`/sessões de bolsa, dados `float` e observações normativas incompatíveis com o núcleo cripto.

O incremento adapta **esses testes e ideias** ao Trader Binance. O código diretamente reutilizado é interno:
- `query_historical` (TB-005-A): grade UTC 24/7, dados efetivamente confirmados no `as_of`, gaps e conflito;
- `ema_close`/`sma_close` (TB-003) e `evaluate_alignment_research` (TB-005-C): médias `Decimal`, política hipotética e rejeição de entradas futuras;
- `simulate_spot_next_open` (TB-005-B): preenchimentos hipotéticos à próxima abertura, saldos e custos Spot sem alavancagem.

Os estudos externos da TB-REUSE-001 seguem referências, **não provas de rentabilidade**, parâmetros obrigatórios nem módulos copiados.

## Fluxo e alcance

`HoldoutPlan` fixa, **no próprio código antes da avaliação**, a quantidade de candles de treinamento e holdout, as configurações candidatas, o saldo inicial fictício, taxa/slippage basal e cenários adversos. `evaluate_sealed_holdout` executa:

1. Divide `HistoricalWindow` em dois intervalos contíguos e **sem sobreposição de candles**, `[start,boundary)` (treino) e `[boundary,end)` (teste); ambos usam UTC, inclusive entre dias. O treino é consultado com `as_of = boundary`, sem utilizar recibos obtidos depois do corte. O teste usa `as_of = end`.
2. **Falha fechado:** intervalos incompletos/conflitantes, ou fechamentos/recebimentos tardios depois do corte, bloqueiam o relatório inteiro: nenhuma seleção ou métrica é exposta.
3. Avalia todas as candidatas **somente no treinamento**, com os mesmos custos e capital, e seleciona a maior **variação bruta marcada após custos simulados**, com desempate determinístico pela ordem em que foram declaradas. A seleção não consulta um único preço do holdout. Escolher a melhor *em treino* não implica probabilidade de lucro futuro e pode levar a sobreajuste.
4. Usa a **configuração selecionada sem alterá-la** no holdout. Avalia também as outras candidatas predeclaradas no holdout somente como **sensibilidade descritiva**, não como mecanismo de escolha de outra vencedora.
5. Submete apenas a selecionada a custos adversos predeclarados (taxa taker/slippage maiores, mesmo notional mínimo), sempre no holdout. Reporta métricas da estratégia, comprar/manter a mesma quantidade e caixa. O sistema pode rejeitar fills sob custo alto; por isso a monotonicidade entre cenários não é garantida quando muda o conjunto de operações aceitas.
6. Não persiste, otimiza repetidamente, faz varreduras dinâmicas, opera nem consulta fontes externas.

**Limitação essencial:** o holdout começa **com saldo e posição zerada próprios**, EMA/SMA com aquecimento **inteiramente dentro do holdout** e sem carry de histórico de aquecimento do treino. A métrica não inclui custos de liquidação de posições abertas. Esse desenho torna os períodos independentes, mas perde os primeiros candles do teste e **não é uma avaliação contínua com carteira carregada entre períodos**. Os benchmarks também usam saldo reinicializado; buy-and-hold representa compra de quantidade fixa no início de sua janela, não alocação integral do capital.

O plano fica declarado no script/estrutura Python, mas **não possui compromisso externo/registro temporal criptográfico de quando foi escolhido**; portanto não é prova independente de ausência de manipulação após ver resultados. É mecanismo de proteção lógica, não auditoria inviolável.

## Arquivos e testes

- `src/trader_binance/holdout_research.py`: tipos imutáveis e avaliação; máximo de 512 candles totais, até 12 candidatas e 5 cenários de estresse; sem dependências de runtime.
- `tests/test_holdout_research.py`: partição, lock de seleção, mutação de holdout sem mudar vencedor do treino, uso do motor de métricas existente, dados ausentes/conflitantes, recebimento atrasado, custos adversos, eventos duplicados, validação de limites e imutabilidade.
- `examples/offline_sealed_holdout.py`: exemplo com 24 candles inventados (12 treino/12 teste), US$ 200 **fictícios** e parâmetros de taxas/slippage **ilustrativos**.
- `.github/workflows/core-offline.yml`: acrescenta a execução do exemplo aos testes stdlib já existentes. Confirmar `SUCCESS` no SHA exato do PR/merge antes de dar status VALIDADO.

Na raiz do repositório:

```powershell
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -p "test_*.py" -v
python examples/offline_sealed_holdout.py
```

**Resultado do exemplo sintético no CI:** configuração EMA3/SMA4 escolhida apenas com treino de 12 candles, variação hipotética −US$ 11,4665605 no treino e −US$ 17,3105085 no holdout de 12 candles; cenário adverso −US$ 17,724551 e cenário severo −US$ 18,552738. Todos os valores em moeda de cotação **fictícia**, partindo de US$ 200 simulados, sem dados de mercado. Nenhum resultado autoriza inferência de lucratividade.

**Não há walk-forward de múltiplas janelas, holdout real de mercado, otimização validada, teste de regimes, bootstrap, modelo de fill/latência real, filtros Binance, execução Demo/Spot Testnet, ledger persistente ou Risk independente.** A TB-005 geral permanece EM ANDAMENTO. **Próximo recorte proposto TB-005-E:** agregar múltiplas janelas offline predeclaradas e investigar robustez, sem reimplementar indicadores, replay ou simulador.
