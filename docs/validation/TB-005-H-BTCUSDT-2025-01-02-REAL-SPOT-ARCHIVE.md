# TB-005-H — Auditoria offline de amostra Spot BTCUSDT 1h (2025-01-02)

**Data do exame:** 2026-11-08 (Brasil; arquivos recebidos na conversa em 2026-11-09 UTC).  
**Situação:** **PARCIALMENTE VALIDADA** — bytes, checksum, ZIP, 24 linhas nativas e conversão independente foram examinados. **PENDENTE**: executar a CLI `examples/convert_binance_spot_archive.py` do repositório sobre o ZIP real no ambiente de usuário e registrar a saída/código de retorno. Nenhuma conexão/ordem autorizada.  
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

## 3. Gate pendente — executar o módulo já integrado em ambiente de usuário

Com `develop` atualizada e os arquivos ZIP + sidecar no computador (usar **caminhos reais**, sem presumir diretórios), executar:

```powershell
$env:PYTHONPATH = "src"
python examples/convert_binance_spot_archive.py --zip "CAMINHO\\BTCUSDT-1h-2025-01-02.zip" --checksum "CAMINHO\\BTCUSDT-1h-2025-01-02.zip.CHECKSUM" --base BTC --quote USDT --obtained-at-utc "2026-11-09T00:16:00Z" --csv-out "tb005h-BTCUSDT-normalized.csv" --manifest-out "tb005h-BTCUSDT-normalized.manifest.json"
python examples/check_local_spot_csv.py --csv "tb005h-BTCUSDT-normalized.csv" --manifest "tb005h-BTCUSDT-normalized.manifest.json"
```

O `obtained-at-utc` acima é **apenas o horário de disponibilização nesta sessão**, não timestamp de download certificado. Os destinos precisam estar vazios: a CLI recusa sobrescrever arquivos. Registrar: CLI exit code, total de 24 candles, janela UTC, SHA do ZIP, `MATCHED_SUPPLIED_LOCAL_SIDECAR`, `UNVERIFIED_SIDECAR_ORIGIN`, `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`, `ReplayStatus.SATISFIED` e hashes derivados. Confrontar CSV normalizado com a auditoria acima; se houver divergência, abrir reparo de formato em TB-005-G e teste de regressão proporcional. Não criar outro motor.

## 4. Encerramento e restrições

**TB-005-H não concluída** até execução do conversor existente contra este par de arquivos e comparação dos resultados; uma auditoria independente não substitui esse gate. Mesmo após a execução, a autenticação independente da fonte continuaria **não demonstrada**. A TB-005 geral permanece `EM ANDAMENTO`; próximas decisões de importação em lotes dependem desse resultado. Nenhuma credencial, SDK de negociação, paper, live, ordem ou capital autorizado.
