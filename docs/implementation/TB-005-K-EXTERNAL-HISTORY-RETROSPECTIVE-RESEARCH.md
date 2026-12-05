# TB-005-K — Pesquisa EMA/SMA retrospectiva com 72 candles Spot externos

**Estado verificado:** IMPLEMENTADA / PUBLICADA EM `develop` pelo [PR #13](https://github.com/maykomguerra/trader-binance/pull/13), squash `3ba7bf0060e8bac8ccfccf3996b0ee704614a7e1`. [CI candidato 42544239827](https://github.com/maykomguerra/trader-binance/actions/runs/42544239827) `SUCCESS` no HEAD `393070b0e948a4c8b21350455d7c9f448e601287` e [CI pós-merge 42544357430](https://github.com/maykomguerra/trader-binance/actions/runs/42544357430) `SUCCESS` no squash. **245 testes Python** (18 novos), com demo **SINTÉTICA**; pesquisa original em runtime com dados históricos externos ainda pendente.  
**Baseline origem:** `trader-binance/develop@c144f6e20515cd0ed68dcccbe9780559f695d162`.  
**CODEX Trader de referência:** `develop@a6809d9ad175c0f331bfe0658082c8230fe7881e`, somente leitura.

## Por que esta frente faz o produto avançar

A TB-005-J já admitiu **72 candles BTCUSDT 1h de três ZIPs Spot externos reais** no runtime Windows por `examples/combine_spot_archives.py` e `examples/check_local_spot_csv.py` (02–04/01/2025 UTC). A auditoria independente já registrou o SHA-256 da série normalizada **`0d926f40855c1307641269241d58303ee13531b238db8454c723fe908f03fd0e`**, completo e sem gaps. Portanto, **não repetir** conversão, desenvolvimento de CSV, replay ou validação das mesmas datas.

Esta fatia acrescenta apenas uma **orquestração** de pesquisa, sem motor novo: `src/trader_binance/external_spot_research.py` chama `load_local_spot_csv` (TB-005-F), compara custódia `TB-SPOT-ARCHIVE-BUNDLE/v1` (TB-005-I) com SHA do CSV e manifesto, e usa `evaluate_rolling_walk_forward` (TB-005-E), que reaproveita TB-005-D/C/B/A/003. A inspiração do CODEX Trader I08B para seleção causal já está incorporada, não há contrato de NYSE/IBKR transplantado. Nenhuma dependência externa nem SDK de corretora.

**O SHA do CSV esperado é requisito explícito** no argumento `--expected-csv-sha256`: execução com arquivo trocado é bloqueada. A custódia declara três ZIPs em faixas `[0,24)`, `[24,48)`, `[48,72)`, períodos UTC consecutivos, SHA sintaticamente válidos, status `UNVERIFIED_SIDECAR_ORIGIN` e aquisição somente declarada. **A CLI não reabre os ZIPs**; validá-los e compará-los aos sidecars foi trabalho concluído na TB-005-J. Não alegar autenticidade criptográfica independente da fonte a partir do JSON local.

## Plano fixado neste código (sem otimizar sobre os resultados OOS)

| Parâmetro | Valor / interpretação |
|---|---|
| Par/intervalo | BTCUSDT Spot, 1h, exatamente 72 barras |
| Saldo inicial hipotético | **200 USDT virtuais por janela** |
| Quantidade-base | **0,001 BTC** por hipótese de ordem |
| Candidatos pré-escolhidos | EMA3/SMA4; EMA2/SMA5; EMA3/SMA6 |
| Seleção | Maior variação da carteira **no treino da própria janela**, desempate na ordem fixa declarada |
| Janela 1 | Treino dia 02; teste fora da amostra dia 03 |
| Janela 2 | Treino dia 03; teste fora da amostra dia 04 |
| Custos base assumidos | Taxa taker **10 bps** e slippage **5 bps** |
| Estresse adverso | 20 bps taker + 15 bps slippage |
| Estresse severo | 40 bps taker + 35 bps slippage |
| Benchmarks | Comprar/manter **a mesma quantidade fixa 0,001 BTC** e permanecer em caixa (não é buy-and-hold integralmente investido) |
| Modelo temporal | Sinais na barra confirmada, fills **hipotéticos** na próxima abertura; UTC 24/7 |

**Por que 0,001 BTC:** nos arquivos externos o BTC é negociado perto de 95.000 USDT. Uma ordem de **1 BTC** seria inviável com os 200 USDT virtuais, induzindo rejeições e resultados triviais. A quantidade fixa 0,001 BTC custa aproximadamente 95 USDT (antes dos custos simulados), sem margem nem alavancagem. Não é recomendação de tamanho de ordem ou capital real.

## Interpretação correta

O plano foi **declarado agora**, após o período de mercado e após a inspeção dos arquivos. Mesmo que a rotina não selecione parâmetros usando a sua própria janela OOS, isso **não é teste prospectivo pré-registrado nem avaliação estatística independente**. São **apenas duas janelas OOS de 24h**: amostra muito pequena, regime específico, não representativa. As duas avaliações reiniciam caixa, posição e aquecimento dos indicadores no início do teste; a soma de suas diferenças é **descritiva**, não retorno composto de uma conta contínua. Posições abertas na última barra não sofrem custo de liquidação final. Não há simulação verificada de spread/livro, regras reais de lote/notional da Binance, latência, fills parciais, alteração de taxas, liquidez ou risco independente.

**Não transformar resultado positivo em expectativa de retorno futuro, nem usar resultados negativos para afirmar que a estratégia jamais será lucrativa.** Manter comparação honesta com benchmark e caixa e registrar toda configuração/custo escolhido. `UNVERIFIED_SIDECAR_ORIGIN`, `UNVERIFIED_USER_DECLARATION` e `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED` mantidos.

## Execução de avaliação **real dos arquivos externos** (ainda não documentada como executada)

Os arquivos `combined.csv`, `manifest.json`, `custody.json` foram gerados anteriormente pelo usuário no Windows em um diretório do `%TEMP%` conforme o log TB-005-J. Use esses **mesmos** arquivos; não é necessário fazer novo download ou pedir novamente os ZIPs.

Na raiz do repositório, após atualizar `develop`:

```powershell
$env:PYTHONPATH = "src"
$base = "C:\Users\mayko\AppData\Local\Temp\tb005j-20261108-205615"
python examples/research_external_spot_72h.py `
  --csv (Join-Path $base "combined.csv") `
  --manifest (Join-Path $base "manifest.json") `
  --custody (Join-Path $base "custody.json") `
  --expected-csv-sha256 "0d926f40855c1307641269241d58303ee13531b238db8454c723fe908f03fd0e" `
  --report-out (Join-Path $base "tb005k-report.json")
if ($LASTEXITCODE -ne 0) { throw "TB-005-K BLOCKED; nao considerar validado" }
```

Se a pasta temporária tiver sido removida, restaure/recombine pelo fluxo TB-005-J **somente quando necessário**. O relatório JSON novo é escrito com `open("x")` e **não sobrescreve** anteriores; use outro nome se o destino já existir. Saída do programa contém resultados de cada fold, benchmarks, custos estressados, contagem positiva/negativa/zero e avisos. Não inclua ZIP/CSV brutos no Git sem autorização.

**Para a CI**, `examples/offline_external_research_demo.py` cria **3 ZIPs sintéticos em diretório temporário** e executa o pipeline inteiro, com dados artificiais perto de 95.000 USDT e quantidade 0,001 BTC. `tests/test_external_spot_research.py` verifica reprodutibilidade, causalidade entre folds, resultados equivalentes à TB-005-E original, bloqueio por SHA/proveniência/slots e ausência de I/O de corretora. **Esses testes de CI NÃO substituem o último gate de runtime com os 72 candles externos.**

**Estado TB-005:** ainda em andamento; TB-005-K é orquestração de pesquisa offline, não autorização operacional de Binance ou capital. Após a CI verde, deve-se executar a CLI com histórico externo e registrar o relatório; caso falhe, investigar **somente a divergência material**. Nenhum paper/live, SDK, credenciais ou ordens autorizados.
