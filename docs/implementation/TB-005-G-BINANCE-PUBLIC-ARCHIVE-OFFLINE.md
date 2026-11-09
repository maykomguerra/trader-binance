# TB-005-G — Conversor offline ZIP público Binance Spot para TB-SPOT-CSV/v1

**Estado verificado:** IMPLEMENTADO / PUBLICADO NA `develop` pelo [PR #11](https://github.com/maykomguerra/trader-binance/pull/11), squash `c87760714d94c1baf6ac55c614d4c46d8beee0b9`. [CI candidato 42538328973](https://github.com/maykomguerra/trader-binance/actions/runs/42538328973) `SUCCESS` no SHA `8efb342b2a7e90a745d0bd67feeb6806ec00e086`; [CI pós-merge 42538545518](https://github.com/maykomguerra/trader-binance/actions/runs/42538545518) `SUCCESS` no squash. **199 testes Python** (34 novos), sintéticos e sem cliente de exchange.  
**Baseline destino:** trader-binance/develop@c8847172fd685892691bdb47c59f267cb9cd8626.  
**Referência CODEX Trader:** develop@a6809d9ad175c0f331bfe0658082c8230fe7881e, somente leitura; código original não alterado.  
**Fronteira:** apenas arquivos locais públicos; nenhum SDK, API autenticada, conta, ordem, paper/demo ou capital.

## Fontes externas verificadas para desenho

- [Binance Public Data README (formato Spot, klines e CHECKSUM)](https://github.com/binance/binance-public-data/blob/master/README.md): klines Spot têm 12 campos SEM cabeçalho: timestamp de abertura, OHLC, volume base, timestamp de fechamento inclusivo, volume quote, número de trades, taker buy base, taker buy quote e ignore. Cada ZIP público possui sidecar .CHECKSUM. A origem afirma timestamps Spot em **microssegundos a partir de 2025-01-01**; os anteriores utilizam **milissegundos**.
- [Binance Public Data issue #386](https://github.com/binance/binance-public-data/issues/386): confirmação do salto de precisão em 2025.
- Arquivos ZIP são servidos em [data.binance.vision](https://data.binance.vision/) em rotas Spot daily/monthly/klines, mas **esta implementação não faz download**. Uma pessoa obtém ZIP + arquivo .CHECKSUM fora do Trader Binance e indica caminhos locais para o conversor.
- Reuso conceitual do CODEX Trader: validação `src/codex/core/data_quality.py`, fingerprint factual `src/codex/core/market_bar_fingerprint.py` e fronteira de arquivo hostil I22C (contrato **candidato**, não importado como norma). Não copiar `MarketBar`, NYSE/IBKR, `float64` ou padrões de autenticação inexistentes.

## Reuso direto e implementação mínima

- Novo `src/trader_binance/binance_spot_archive.py`: verifica nome e intervalo nativos, recebe ZIP + sidecar ambos explicitamente locais, verifica SHA-256 do **ZIP inteiro** antes da descompactação, exige **um único arquivo CSV interno** com nome exato, limita ZIP a 2,2 MB, CSV expandido a 2 MB e linhas a 10.000. Rejeita diretórios, ZIPs criptografados, nomes com caminho, links simbólicos, arquivos múltiplos, conteúdo excessivo e ZIP corrompido. ZIP não é executado.
- Converte **cada uma das 12 colunas esperadas** sem aceitar float/notação científica nos campos financeiros; valida trades, volumes taker, abertura alinhada, continuidade e fim inclusivo igual a (próxima abertura menos 1 unidade do epoch). Colunas de saída normalizada: `open_time_utc,open,high,low,close,base_volume,quote_volume`.
- Usa o importador **existente** `load_local_spot_csv` da TB-005-F para admitir dados: escreve somente **temporários isolados**, revalida exatamente esquema, manifesto, `Decimal`, UTC, contagem e `query_historical` da TB-005-A; retorna `LocalSpotImport` pronto para indicador/backtest. Não implementa outro mercado, outro replay nem outra validação paralela.
- `write_converted_local`: grava resultados **somente em caminhos explicitamente fornecidos**, não sobrescreve existentes, remove novos arquivos se falhar a segunda gravação.
- CLI `examples/convert_binance_spot_archive.py`: confirma origem não autenticada e hipótese de disponibilidade. Demo `examples/offline_binance_spot_archive_demo.py` usa ZIP e checksum **sintéticos em diretório temporário**, sem download.
- Testes `tests/test_binance_spot_archive.py`: milissegundos pré-2025, microssegundos pós-2025, mês bissexto, ZIP malicioso, checksum errado, gaps, integridade, imutabilidade, conexão com TB-005-F e avaliação quantitativa existente.

## Delimitação de suporte

- Arquivos nativos aceitos: nomes exatos `SYMBOL-interval-YYYY-MM-DD.zip` para Spot **daily** ou `SYMBOL-interval-YYYY-MM.zip` para Spot **monthly**, contendo um CSV de mesmo nome base, sem cabeçalho. Símbolo precisa bater com base + quote declaradas.
- Intervalos constantes com divisão exata do dia: `1m, 3m, 5m, 15m, 30m, 1h, 2h, 4h, 6h, 8h, 12h, 1d`. Intervalos `1s, 1w, 3d, 1mo` não são suportados neste recorte por limites de volume ou alinhamento de calendário. Um ZIP mensal 1m excede o limite de 10.000 linhas: **rejeitar**, nunca truncar. Se o arquivo possuir menos que o dia/mês inteiro (listagem tardia, par indisponível, histórico incompleto), bloquear explicitamente.
- Para datas de arquivo anteriores a 2025-01-01, timestamps nativos precisam estar em **ms**; a partir dessa data, em **µs**. Não adivinhar a unidade pelo comprimento da string, não converter tempo da máquina local ou permitir deslocamento silencioso.
- A disponibilidade original de cada candle **não** pode ser inferida retrospectivamente. O importador TB-005-F exige o campo `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`: só demonstra causalidade sob hipótese de candle disponível no fechamento. O lado real do mercado pode apresentar atrasos e revisões.

## Como usar (sem acessar conta ou gerar ordens)

Baixe manualmente o ZIP público e seu arquivo de mesmo nome com extensão `.CHECKSUM` da [coleção pública Binance](https://data.binance.vision/), por exemplo arquivo histórico **já encerrado** `BTCUSDT-1h-2025-01-02.zip`. Não use arquivos de futuros.

No PowerShell na raiz do repositório, configure `PYTHONPATH=src`. A data de obtenção deve representar **a declaração do usuário** do momento em que adquiriu os arquivos, no formato UTC `YYYY-MM-DDTHH:MM:SSZ` (não significa timestamp confiável).

```powershell
$env:PYTHONPATH = "src"
python examples/convert_binance_spot_archive.py --zip "BTCUSDT-1h-2025-01-02.zip" --checksum "BTCUSDT-1h-2025-01-02.zip.CHECKSUM" --base BTC --quote USDT --obtained-at-utc "2025-01-04T00:00:00Z" --csv-out "normalized.csv" --manifest-out "normalized.manifest.json"
python examples/check_local_spot_csv.py --csv "normalized.csv" --manifest "normalized.manifest.json"
```

**A data de exemplo é meramente ilustrativa.** O importador não baixa arquivos, não emite ordens, não acessa conta Binance e não cria diretórios de trading. Arquivos de saída já existentes nunca são substituídos.

## Limites de autenticidade e risco

Conferir o SHA-256 com um arquivo `.CHECKSUM` **obtido junto ao ZIP** prova apenas que os bytes batem com o **sidecar local fornecido**. O sistema não confirma de forma independente que esse sidecar veio da Binance ou que não foi substituído junto com o ZIP. O status é **MATCHED_SUPPLIED_LOCAL_SIDECAR** + **UNVERIFIED_SIDECAR_ORIGIN** — não é assinatura digital, certificação Binance ou fato observado em tempo real.

Um histórico obtido publicamente pode ser útil para pesquisa, mas exige registrar URL de origem, data de coleta e revisão de dados. Esses arquivos não contêm logs históricos confiáveis da latência de entrega ao nosso sistema, e o replay ainda depende da hipótese explícita de disponibilidade na abertura/fechamento. Backtesting continua sem modelagem fiel de spread, liquidez, taxas reais, partial fills, risco independente ou carteira persistente.

**Saída da demonstração no CI:** 24 candles sintéticos no formato nativo Spot, `Replay status: SATISFIED`, `ZIP checksum: MATCHED_SUPPLIED_LOCAL_SIDECAR`, `Origin authenticity: UNVERIFIED_SIDECAR_ORIGIN`, `Receipt availability: ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`. Não houve download nem uso de ZIP externo real: tentativa de obter amostra pública nesta sessão falhou por indisponibilidade de rede; portanto **VALIDADO EM RUNTIME real de mercado: NÃO**.

**TB-005 geral continua EM ANDAMENTO.** Próximo gate **TB-005-H**: validar uma amostra genuína pública do site Binance Spot, obtida **manualmente** e trazida ao ambiente local com `.CHECKSUM`, registrar URL, data e hash calculado, verificar rejeições/revisões sem afirmar autenticação criptográfica da fonte. Depois decidir se ampliar importação por lotes é justificado. Qualquer credencial Binance/ordem/paper conectado permanece não autorizada.
