# TB-005-F — Importação offline de CSV Spot local com manifesto de proveniência

**Estado verificado:** IMPLEMENTADO / PUBLICADO NA `develop` via [PR #10](https://github.com/maykomguerra/trader-binance/pull/10), squash `c33dbf5da4c31f9f2bfba70aadd75f8e0c639a2d`. [CI candidato 42537135925](https://github.com/maykomguerra/trader-binance/actions/runs/42537135925) `SUCCESS` no SHA `c406da688004ed08f600e6836f7fc512d2ada24f`, [CI pós-merge 42537207355](https://github.com/maykomguerra/trader-binance/actions/runs/42537207355) `SUCCESS` no squash. **165 testes Python** (+25 TB-005-F).  
**Baseline:** `trader-binance/develop@d4210c185b01388b9d42534621d0815574d83ded`.  
**CODEX Trader somente leitura:** `develop@a6809d9ad175c0f331bfe0658082c8230fe7881e`.

## Decisão e reutilização

A prioridade desta fatia é substituir a dependência exclusiva de fixtures geradas pelo projeto por uma **fronteira de entrada local segura** para arquivos históricos obtidos fora do aplicativo, mas sem fazer downloads nem declarar que algum arquivo pertence à Binance. O formato implementado é **CSV normalizado de pesquisa `TB-SPOT-CSV/v1`**, não export nativo de klines Binance. Para importar um arquivo de outro provedor, ele precisará ser convertido offline para o contrato explícito e revisado.

Comparação antes da implementação:

- [CODEX Trader `data_quality.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/core/data_quality.py), blob `344208b6fa7da4f9f4b6ff75a0c3678ca0c9d0ec`: inspiração para vetos por tipo/número não finito e erros temporais; **não** portado literalmente, pois usa `MarketData`, tipos numéricos `float` e relógio/política específicos da origem.
- [CODEX Trader `market_bar_fingerprint.py`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/src/codex/core/market_bar_fingerprint.py), blob `3a6d3d7aedb559102b0b1a428dc3c32b82f2606b`: ideia de fingerprint factual; **adaptamos** hash SHA-256 dos **bytes** do arquivo importado, sem copiar formato/hash de `MarketBar` (inclui sessão e outros atributos).
- [CODEX Trader `I22C-OFFLINE-RESEARCH-CSV-AUDIT-IC1.md`](https://github.com/maykomguerra/codex-trader/blob/a6809d9ad175c0f331bfe0658082c8230fe7881e/docs/contracts/I22C-OFFLINE-RESEARCH-CSV-AUDIT-IC1.md), blob `70cd3e1a921ae6dcf960510548306640e1978c60`: princípio **formato válido ≠ autenticidade** e fronteira de arquivo hostil. Esse documento era **contrato candidato**, não transplantado como norma ou autorização.
- Reuso **direto no Trader Binance**: `SpotSymbol/Candle` `Decimal`/UTC da TB-003, `HistoricalWindow/CandleReceipt/query_historical` da TB-005-A, além da integração confirmada em teste com `evaluate_rolling_walk_forward` da TB-005-E. Nenhum segundo motor de validação de candles/histórico nem dependência extra.

## Esquema fechado de CSV

O arquivo deve ser UTF-8 sem BOM, com cabeçalho exatamente:

```csv
open_time_utc,open,high,low,close,base_volume,quote_volume
2026-11-08T23:58:00Z,100,100,100,100,0.5,50
2026-11-08T23:59:00Z,110,110,110,110,0.5,55
```

- Tempo **UTC ISO segundo inteiro** `YYYY-MM-DDTHH:MM:SSZ`, campos sem variação e sem offset local. `close_time = open_time + timeframe_seconds` (a convenção é fim **exclusivo** de janela).
- Preços e volumes como strings decimais fixas, não notação científica, `NaN`, sinal +/−, `float` Python, arredondamento implícito ou separador de milhar. `quote_volume` vazio equivale a desconhecido; base volume obrigatório pode ser zero.
- Apenas 7 colunas em ordem e sem campos desconhecidos. O número de linhas, o primeiro horário e a continuidade devem corresponder **exatamente** ao manifesto: não se aceitam buracos, duplicatas, reordenações nem versões conflitantes.
- Um arquivo vai de 1 a 10.000 candles e no máximo 2 MB nesta fase. O manifesto tem no máximo 8 KiB. Todo arquivo é lido explicitamente por caminho local, sem links simbólicos, sem URLs e sem escrita no arquivo de origem.

## Contrato fechado do manifesto JSON

Todos os campos são obrigatórios, e campos desconhecidos ou duplicados são rejeitados:

```json
{
  "format_version": "TB-SPOT-CSV/v1",
  "venue": "BINANCE",
  "symbol": "BTCUSDT",
  "base_asset": "BTC",
  "quote_asset": "USDT",
  "timeframe_seconds": 60,
  "start_utc": "2026-11-08T23:58:00Z",
  "end_utc": "2026-11-09T00:00:00Z",
  "row_count": 2,
  "csv_sha256": "PREENCHER_COM_HASH_SHA256_REAL_DE_64_CARACTERES_HEXADECIMAIS_MINUSCULOS",
  "declared_provider": "DECLARACAO_DO_USUARIO_NAO_VERIFICADA",
  "acquisition_reference": "Referencia local de como foi obtido, sem credencial ou segredo",
  "declared_obtained_at_utc": "2026-11-09T01:00:00Z",
  "availability_model": "ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED"
}
```

O hash **não** pode ser literalmente o placeholder. Em PowerShell, consulte o hash real do CSV com:

```powershell
(Get-FileHash -Algorithm SHA256 -LiteralPath .\\candles.csv).Hash.ToLowerInvariant()
```

Isso verifica somente que os bytes do CSV coincidem com o hash fornecido no **próprio manifesto local, também não confiável**. Não existe assinatura, cadeia de custódia, chave, carimbo de tempo confiável, validação por exchange nem prova de que os dados correspondem ao mercado real. **Se alguém modificar CSV e manifesto juntos, essa checagem isolada não detectará fraude.** `declared_provider`, referência e data de obtenção são afirmações de quem prepara o arquivo, não fatos corroborados por rede ou auditoria independente. O resultado expõe sempre `origin_authenticity = UNVERIFIED_USER_DECLARATION`.

### Disponibilidade histórica: hipótese explícita

Não temos logs factuais de quando cada candle foi recebido/confirmado originalmente pelo sistema. Por isso, só é admitido um manifesto com `availability_model = ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`: a construção de `CandleReceipt` usa `received_at = confirmed_at = close_time` como **hipótese de simulação retrospectiva**, não prova de recepção em tempo real. A `declared_obtained_at_utc` deve ser pelo menos a data do último fechamento, mas não prova quando ocorreu a obtenção.

O replay TB-005-A e o backtesting continuam bloqueando candles futuros em relação ao **tempo simulado**, porém essa garantia é **condicional** à hipótese de disponibilidade; não comprova causalidade observacional histórica. Para tal será necessário integrar logs reais assinados/auditáveis de ingestão e fontes verificadas, em um estágio posterior.

## Uso local e saída

```powershell
$env:PYTHONPATH = "src"
python examples/check_local_spot_csv.py --csv .\\candles.csv --manifest .\\manifest.json
```

Retorna `BLOCKED` com código de saída 2 se algum requisito falhar; caso contrário, imprime `STRUCTURE/COVERAGE`, número de candles, identidade, SHA-256, origem e **aviso explícito de não autenticação**. Não modifica os arquivos ou cria carteiras, ordens e conexões.

A demonstração `examples/offline_local_csv_demo.py` cria CSV e manifesto sintéticos **apenas dentro de diretório temporário**, invoca o importador e confirma `ReplayStatus.SATISFIED`. O teste de integração `test_48_local_rows_feed_existing_walk_forward_without_adapter` passa 48 candles importados ao avaliador TB-005-E, sem escrever adaptador extra.

**Evidência demonstrativa CI:** 4 candles sintéticos num CSV temporário, `Import status: STRUCTURE_AND_HASH_OK`, `Replay: SATISFIED`, preços de fechamento `Decimal('100')` e `Decimal('130')`, procedência `UNVERIFIED_USER_DECLARATION` e disponibilidade simulada `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`. Um teste integrado passa 48 candles importados a TB-005-E; **não** foi testado histórico Binance real.

**Limites remanescentes:** formatos originais ZIP/CSV públicos da Binance, taxas reais, filtros de ativos, prova independente de origem, logs de recepção histórica, maiores lotes e persistência, execução com microestrutura, risk engine, ledger, paper/demo/live. Esse incremento não usa internet e não transforma dados declarados em dados autenticados. **TB-005 geral continua EM ANDAMENTO. Próxima frente proposta TB-005-G:** converter formatos históricos Spot públicos nativos a partir de arquivos já obtidos localmente, com evidência de checksum externa à declaração local sempre que fornecida pelo provedor; manter autorização operacional separada.
