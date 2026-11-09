# TB-005-H — Auditoria offline de amostra Spot BTCUSDT 1h (2025-01-02)

**Data do exame:** 2026-11-08 (Brasil; arquivos recebidos na conversa em 2026-11-09 UTC).  
**Situação:** **VALIDADA EM RUNTIME OFFLINE NO COMPUTADOR DO USUÁRIO** em 2026-11-08 (America/Cuiaba), depois da auditoria independente. As CLIs originais `examples/convert_binance_spot_archive.py` e `examples/check_local_spot_csv.py` executaram o par ZIP/sidecar fornecido; a conversão e a readmissão reportaram **24 candles**, hashes idênticos aos da auditoria e ausência de erros. **Não é validação de autoria Binance, timestamp real de aquisição ou operação financeira.** Nenhuma conexão/ordem autorizada.  
**Baseline código:** `trader-binance/develop@0994c278c3886a1a75efb36954e34ebc464c064b`.  
**Origem declarada do conteúdo:** arquivo `BTCUSDT-1h-2025-01-02.zip` e arquivo `BTCUSDT-1h-2025-01-02.zip.CHECKSUM` enviados pelo usuário. URL de origem e momento original do download **não foram observados**. Tentativa de ler o `.CHECKSUM` diretamente da URL pública Binance no ambiente deste exame não foi acessível; não houve comparação independente dos bytes contra o domínio do provedor.

## 1. Exame dos arquivos (independente do runtime privado)

| Verificação | Evidência |
| --- | --- |
| SHA-256 ZIP em bytes | `7615431267eec61ab67add2206f2efdfd53c38cb0db21322aec013c12203a084` |
| SHA-256 sidecar `.CHECKSUM` | `fdfd3488772c37eb296d22b061b6029c79fb1876dba869afc58901d434b2c352` |
| Conteúdo do sidecar | `7615431267eec61ab67add2206f2efdfd53c38cb0db21322aec013c12203a084  BTCUSDT-1h-2025-01-02.zip` |
| Integridade ZIP vs sidecar local | **MATCH** (somente integridade relativa ao arquivo enviado; `UNVERIFIED_SIDECAR_ORIGIN`) |
| ZIP | 1.611 bytes, um membro `BTCUSDT-1h-2025-01-02.csv` |
| CSV nativo descompactado | 3.961 bytes; **24 linhas**, 12 campos por linha, sem cabeçalho |
| Precisão timestamp | microssegundos desde 2025, validada aritmeticamente |
| Primeiro `open_time` | `2025-01-02T00:00:00Z` |
| Último `open_time` | `2025-01-02T23:00:00Z` |
| Fim exclusivo da última barra | `2025-01-03T00:00:00Z` |
| OHLC e volumes | finitos e positivos/não negativos conforme o campo; OHLC coerentes; taker volumes dentro de volumes totais; quote volume dentro de faixa candle `low*base_volume..high*base_volume` |
| Continuidade | nenhum intervalo ausente, repetido ou fora de ordem |
| CSV normalizado de auditoria | 2.759 bytes; SHA-256 `3bb4a2681d42583dce31d7c7580326dafe85e8553a8bf49f377bd856f09d1cdd` |
| Manifesto de auditoria | `TB-SPOT-CSV/v1` com `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`, `UNVERIFIED_USER_DECLARATION` |
| Método da auditoria | Python stdlib executado em ambiente isolado, aplicando independentemente as invariantes documentadas da TB-005-G; **NÃO é evidência da execução da CLI exata do Trader Binance** |

A inspeção foi efetiva sobre os **arquivos anexados**, não fixtures. Conteúdo numérico extraído: primeira abertura **94.591,78000000 USDT**, primeiro fechamento **95.128,59000000 USDT**, último fechamento **96.984,79000000 USDT**, mínima **94.392,00000000 USDT**, máxima **97.839,50000000 USDT**, volume agregado **21.970,48948000 BTC**. Não inferir retorno de estratégia nem performance com isso.

## 2. Arquivos derivados e sua custódia

O exame criou três **artefatos locais na conversa** (não anexados ao repositório): `BTCUSDT-1h-2025-01-02.normalized.csv`, `BTCUSDT-1h-2025-01-02.manifest.json` e `TB-005-H-audit.json`. Não subir o ZIP nem o sidecar anexados ao GitHub sem autorização adicional; eles não eram necessários para documentar os resultados e hashes.

O manifesto temporário de auditoria utiliza `declared_obtained_at_utc=2026-11-09T00:16:00Z` como momento **aproximado de disponibilização da amostra na conversa**, não o horário original comprovado em que o usuário baixou a amostra pública. O campo permanece uma declaração, não uma atestação independente. A execução do conversor oficial deverá receber a data declarada de obtenção, sem inventar dados.

O SHA-256 local pode detectar adulteração **entre** ZIP e sidecar, mas alguém que substitua os dois pode produzir um par consistente. Nenhum certificado/assinatura Binance ou log factual de disponibilidade histórica foi apresentado. **Não classificar a origem como autenticada.**

## 3. Gate executado — CLIs do Trader Binance com arquivo externo (evidência de terminal)

**Execução demonstrada em PowerShell local:** `git pull --ff-only origin develop` avançou `0994c27..af7c390` por fast-forward, sem conflito. As CLIs foram executadas com o ZIP + sidecar em `$HOME\Downloads` e saída na pasta `%TEMP%\tb005h-20261108-202426`. O próprio `git status --short` mostrou **dois arquivos não rastreados também na raiz do repositório**; não adicioná-los a commit por engano. O código de saída explícito (`$LASTEXITCODE`) não foi impresso no log; entretanto, ambas as ferramentas imprimiram suas linhas de sucesso e nenhum traceback ou erro foi apresentado. Comandos equivalentes para repetição, apenas se houver necessidade:

```powershell
$env:PYTHONPATH = "src"
python examples/convert_binance_spot_archive.py --zip "CAMINHO\\BTCUSDT-1h-2025-01-02.zip" --checksum "CAMINHO\\BTCUSDT-1h-2025-01-02.zip.CHECKSUM" --base BTC --quote USDT --obtained-at-utc "2026-11-09T00:16:00Z" --csv-out "tb005h-BTCUSDT-normalized.csv" --manifest-out "tb005h-BTCUSDT-normalized.manifest.json"
python examples/check_local_spot_csv.py --csv "tb005h-BTCUSDT-normalized.csv" --manifest "tb005h-BTCUSDT-normalized.manifest.json"
```

O `obtained-at-utc` acima é **apenas a data declarada de disponibilização nesta sessão**, não timestamp de download certificado. Os destinos não podem existir: a CLI recusa sobrescrever arquivos.

**Saída observada da execução original:**

```text
TB-005-G: ZIP SPOT CONVERTED OFFLINE (NO NETWORK/ORDERS)
Candles: 24
Pair: BTCUSDT
Window: 2025-01-02T00:00:00+00:00 to 2025-01-03T00:00:00+00:00
ZIP SHA256: 7615431267eec61ab67add2206f2efdfd53c38cb0db21322aec013c12203a084
CHECKSUM status: MATCHED_SUPPLIED_LOCAL_SIDECAR
Authenticity: UNVERIFIED_SIDECAR_ORIGIN
Receipt assumption: ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED
Normalized CSV: C:\Users\mayko\AppData\Local\Temp\tb005h-20261108-202426\candles.csv
Manifest: C:\Users\mayko\AppData\Local\Temp\tb005h-20261108-202426\manifest.json
TB-005-F: LOCAL CSV VERIFIED FOR STRUCTURE/COVERAGE ONLY
Candles: 24
Pair: BTCUSDT
Window: 2025-01-02T00:00:00+00:00 to 2025-01-03T00:00:00+00:00
SHA256 checked: 3bb4a2681d42583dce31d7c7580326dafe85e8553a8bf49f377bd856f09d1cdd
Provider claim: BINANCE_PUBLIC_ARCHIVE_CLAIM_UNVERIFIED
Availability: ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED
Origin: UNVERIFIED_USER_DECLARATION
```

Comparação com a auditoria independente anterior: **ZIP SHA-256 idêntico, CSV convertido SHA-256 idêntico, 24 candles/mesma janela UTC e contratos aceitos**. Não houve divergência material no formato; não há motivo para reimplementar o conversor TB-005-G. O `Replay: SATISFIED` da demonstração sintética anterior **não é a saída direta desta execução**; a segunda CLI confirmou `STRUCTURE/COVERAGE` e, pelo seu contrato, utiliza o replay para admitir a janela. Não transformar isso em backtest de rentabilidade real.

## 4. Encerramento e restrições

**TB-005-H CONCLUÍDA quanto ao gate de compatibilidade/runtime offline.** O arquivo Spot externo do usuário passou na CLI original de conversão e no validador existente, com hashes de ZIP/CSV iguais aos da auditoria independente. **A origem do sidecar continua não autenticada**, não existem logs factuais de recebimento histórico e nenhum histórico real foi ainda usado para validar uma estratégia lucrativa. TB-005 geral permanece `EM ANDAMENTO`. **Próxima frente única proposta: TB-005-I — admitir, com checksum e procedência por arquivo, uma sequência de múltiplos dias Spot obtidos localmente para estudos fora da amostra, sem novos motores de replay e sem download automático.** Nenhuma credencial, SDK de negociação, paper, live, ordem ou capital autorizado.
