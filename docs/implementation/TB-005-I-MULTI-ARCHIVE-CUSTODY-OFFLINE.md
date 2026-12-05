# TB-005-I — Ingestão offline multi-arquivo Spot com custódia individual

**Estado verificado:** IMPLEMENTADA / PUBLICADA EM `develop` pelo [PR #12](https://github.com/maykomguerra/trader-binance/pull/12), squash `28de7748c9c16c6579ba0e68ea71d9ba7d37162f`. [CI PR 42541165310](https://github.com/maykomguerra/trader-binance/actions/runs/42541165310) `SUCCESS` no HEAD `3d1cea138f40568b8b6e2ebd274becb908098aaa`, e [CI develop 42541268489](https://github.com/maykomguerra/trader-binance/actions/runs/42541268489) `SUCCESS` no squash. **227 testes Python** (+28), offline, com 72 candles **sintéticos**, 3 ZIPs e 2 folds OOS.  
**Baseline:** `trader-binance/develop@e6152df53d44455176e2c4bb88000c9ea14a0d69`.  
**Escopo:** arquivos públicos históricos Spot obtidos **manualmente** e existentes em disco, sem API, download automático, credenciais, paper conectado, negociações ou capital.

## Evidência preexistente (não repetir)

- **TB-005-F**: `load_local_spot_csv` valida CSV+manifesto `TB-SPOT-CSV/v1`, `Decimal`, UTC, hash dos bytes, cobertura de `query_historical`.
- **TB-005-G**: `convert_binance_spot_zip` já confere ZIP+ `.CHECKSUM` por arquivo, conteúdo 12 colunas, intervalo fechado diário/mensal, unidades de timestamps e ZIP hostil.
- **TB-005-H**: ZIP **externo** `BTCUSDT-1h-2025-01-02.zip` e sidecar do usuário passaram na auditoria offline e nas CLIs originais em Windows, com SHA ZIP `7615431267eec61ab67add2206f2efdfd53c38cb0db21322aec013c12203a084`, 24 candles, SHA CSV normalizado `3bb4a2681d42583dce31d7c7580326dafe85e8553a8bf49f377bd856f09d1cdd`. A origem do sidecar **não** foi autenticada, mas a compatibilidade com o arquivo externo foi validada.
- **CODEX Trader** `develop@a6809d9ad175c0f331bfe0658082c8230fe7881e`: `market_bar_coverage.py`, `tests/test_market_bar_coverage.py`, e `market_bar_fingerprint.py` serviram de referência para planos de intervalos, cadeia de evidências e casos de `MISSING/CONFLICT`; contratos NYSE/RTH/IBKR/float **não** foram transplantados.
- **Fonte pública**: [Binance Public Data README](https://github.com/binance/binance-public-data/blob/master/README.md) descreve Spot daily/monthly ZIP+CHECKSUM e klines, incluindo microssegundos desde 2025-01-01; também lista revisões de arquivos históricos. Essa capacidade foi implementada sem copiar código da Binance.

## Implementação incremental

`src/trader_binance/multi_archive_spot.py` possui `LocalArchivePair` (ZIP local, sidecar local e data de obtenção **declarada por arquivo**), `combine_checked_spot_archives`, `CombinedSpotHistory` e `ArchiveCustody`, mais escrita explícita dos arquivos de saída.

**Entrada:** tupla cronológica de 2 até 12 pares ZIP + CHECKSUM, sem glob/autodescoberta. Cada ZIP passa integralmente pelo conversor TB-005-G, que por sua vez usa o importador TB-005-F. Rejeitar o lote inteiro em caso de:
- checksum inválido ou nome incorreto, ZIP adulterado, arquivo incompleto, malformado ou com dados inválidos;
- ZIP repetido, ordem invertida, intervalo sobreposto, dia/mês faltante (gaps) ou excesso de candles;
- símbolos e timeframes diferentes; combinações daily+monthly só podem existir se produzirem cobertura temporal exatamente contígua **sem repetição**, nunca misturar granularidades.
- orçamento acima de **512 candles no total**, alinhado à avaliação TB-005-E. A TB-005-A/TB-005-F admitem até 10.000 slots, mas esta fase mantém o limite menor de pesquisa causal. **Não truncar** resultados silenciosamente; uma janela mensal de 1h com 744 candles, por exemplo, será recusada nesse plano.

**Saída:** um CSV contínuo normalizado `TB-SPOT-CSV/v1`, o manifesto regular validado pelo próprio `load_local_spot_csv`, e um **terceiro arquivo JSON de custódia** `TB-SPOT-ARCHIVE-BUNDLE/v1`. O JSON registra filename ZIP e sidecar, SHA-256 dos bytes de cada um, SHA do CSV intermediário por ZIP, índices/intervalos UTC de candles atribuídos àquela fonte, status `MATCHED_SUPPLIED_LOCAL_SIDECAR`, `UNVERIFIED_SIDECAR_ORIGIN`, tempo de aquisição apenas declarado, hashes do CSV/manifesto consolidados e hipótese `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`.

O hash do sidecar local **não comprova assinatura da Binance** ou proveniência independente. Com múltiplos arquivos também podemos ter substituição coordenada de ZIP e sidecar; o estado correto continua **UNVERIFIED**. Mesmo com registros contínuos, `received_at/confirmed_at` só são assumidos no fechamento. O arquivo de custódia não é assinado e pode ser modificado: não se trata de evidência criptográfica externamente verificável.

O identificador de evento de um `CandleReceipt` construído a partir do CSV **agregado** é um novo identificador derivado do SHA do conjunto. A associação a ZIP original é o intervalo `[first_bar_index,next_bar_index)` no registro de custódia, **não** a identidade do evento isolado do importador TB-005-G. Esse detalhe evita atribuir erroneamente proveniência por `source_event_id`.

`write_combined_spot_files` gera saídas **somente em 3 caminhos explícitos**, sem sobrescrever e removendo arquivos recém-criados se uma gravação posterior falhar. Nenhum ZIP/sidecar de entrada é modificado.

## Evidência e limitações

- `tests/test_multi_archive_spot.py`: integração de 3 dias/72 candles e walk-forward TB-005-E com 2 folds, fronteira de meses UTC, série faltante/sobreposta/reordenada, timeframes/pares incompatíveis, corrupção do último ZIP e SHA por arquivo, proveniência declarada, limites, saída/releitura e escrita parcial.
- `examples/offline_multi_archive_demo.py`: 3 ZIPs **sintéticos** em diretório temporário, 72 candles, replay `SATISFIED` e 2 folds offline. Não é estudo de retorno real.
- `examples/combine_spot_archives.py`: CLI sem rede com argumento `--archive ZIP CHECKSUM OBTAINED_UTC` repetido em ordem cronológica, saída CSV, manifesto e custódia.

**Exemplo PowerShell**, com 2 ZIPs públicos reais de dias consecutivos **obtidos pelo usuário** e seus respectivos sidecars (diretórios meramente ilustrativos; ajustar caminhos):

```powershell
$env:PYTHONPATH = "src"
python examples/combine_spot_archives.py `
  --archive "C:\Historico\BTCUSDT-1h-2025-01-02.zip" "C:\Historico\BTCUSDT-1h-2025-01-02.zip.CHECKSUM" "2026-11-09T00:16:00Z" `
  --archive "C:\Historico\BTCUSDT-1h-2025-01-03.zip" "C:\Historico\BTCUSDT-1h-2025-01-03.zip.CHECKSUM" "2026-11-09T00:16:00Z" `
  --base BTC --quote USDT `
  --csv-out "combined.csv" --manifest-out "combined.manifest.json" `
  --custody-out "combined.custody.json"
python examples/check_local_spot_csv.py --csv "combined.csv" --manifest "combined.manifest.json"
```

Datas de aquisição acima são **declaradas** e ilustrativas. Não escrever diretamente sobre arquivos anteriores. Recomenda-se saída em pasta fora da árvore Git para evitar commits involuntários de dados brutos/derivados.

**Evidência de CI da TB-005-I:** 3 arquivos ZIP sintéticos completos e seus sidecars, **72 candles** consolidados, `ReplayStatus.SATISFIED`, walk-forward TB-005-E com **2 folds**, custódia com 3 arquivos classificados `UNVERIFIED_SIDECAR_ORIGIN`. Estes não são resultados financeiros reais e não demonstram rentabilidade.

**Limite:** TB-005-I cobre somente ingestão multi-arquivo; não há download, autenticidade independente, execução de estratégia com série externa multi-dia, carteira contínua entre folds, custo real, liquidez, Risk independente ou ledger persistente. `TB-005` geral continua `EM ANDAMENTO`. **Próximo gate único TB-005-J:** executar a CLI sobre múltiplos ZIPs públicos reais consecutivos fornecidos localmente, preservando hashes e procedência. Não revalidar TB-005-H sem divergência material.
