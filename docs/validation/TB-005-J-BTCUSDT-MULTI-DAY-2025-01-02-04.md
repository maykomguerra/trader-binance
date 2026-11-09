# TB-005-J — Auditoria offline de 3 ZIPs Spot BTCUSDT 1h, 2025-01-02 a 2025-01-04

**Estado: PARCIALMENTE VALIDADA.** Auditoria independente sobre os três arquivos históricos fornecidos pelo usuário (ZIP e `.CHECKSUM` de cada dia) **APROVADA**. A execução da **CLI original** `examples/combine_spot_archives.py` contra os três arquivos reais no ambiente do usuário permanece **PENDENTE**. Não marcar o gate concluído somente por reconstrução independente ou pela demo sintética.

**Data do exame:** 2026-11-08 no Brasil / disponibilização dos anexos em 2026-11-09 UTC.  
**Baseline funcional:** `develop@fb7cccd2694fd64f9a9ba72ff6234c383ec5f881`.  
**CI código:** [PR #12](https://github.com/maykomguerra/trader-binance/pull/12), [CI develop 42541268489](https://github.com/maykomguerra/trader-binance/actions/runs/42541268489), **227/227 testes** com dados sintéticos. Log local do usuário confirma também `227/227`, `3 ZIPs sintéticos / 72 candles / replay SATISFIED / 2 folds`. Isso **não** prova execução multi-ZIP real na CLI.

## Arquivos externos recebidos: hashes e cobertura

| Dia UTC | SHA-256 do ZIP | SHA-256 do `.CHECKSUM` | Candles |
|---|---|---|---:|
| 2025-01-02 | `7615431267eec61ab67add2206f2efdfd53c38cb0db21322aec013c12203a084` | `fdfd3488772c37eb296d22b061b6029c79fb1876dba869afc58901d434b2c352` | 24 |
| 2025-01-03 | `f5bb795fe2f7d3a8c5e2ff17af092a9b9345432be679e8b53111c9864dc3dbb2` | `be220f2b7c34069f031c0bdc1b73c8d4669a097c23084d3d86f09d1a8b2d978b` | 24 |
| 2025-01-04 | `ba95b069e29acd31966f76a93be19bed36c48224e56efbaa742c9afaeee93046` | `5a833db5be6ced109c84756a1b77a732cc00bdf15401fb635584991a38dea084` | 24 |

**Resultado dos bytes anexados:** para cada dia, o texto do `.CHECKSUM` coincide com o SHA-256 calculado do ZIP e menciona o nome correspondente; ZIP único contém o CSV nativo esperado, sem header, **24 linhas com 12 campos**; timestamps de abertura e fechamento no formato Spot de **microssegundos**, horários contíguos, `Decimal` para OHLCV, valores sem inconsistências de bounds, volumes taker <= volume total. Os **72 slots horários** de `2025-01-02T00:00:00Z` a `2025-01-05T00:00:00Z` (fim exclusivo) são consecutivos, sem gap/duplicação.

**Saída da reconstrução independente (não CLI original):**
- CSV normalizado `TB-SPOT-CSV/v1`, **72 candles**, **8.143 bytes**, SHA-256: `0d926f40855c1307641269241d58303ee13531b238db8454c723fe908f03fd0e`.
- Hash CSV normalizado **somente do dia 02**: `3bb4a2681d42583dce31d7c7580326dafe85e8553a8bf49f377bd856f09d1cdd`, idêntico à auditoria TB-005-H e aos bytes gerados pela CLI original para aquele dia.
- Manifesto consolidado normalizado de auditoria: SHA-256 `d40de837909d793f837d86dd63e677dc78c63c1423840a3feb00e1f09a9120eb`.
- JSON de custódia de auditoria `TB-SPOT-ARCHIVE-BUNDLE/v1`: SHA-256 `6d66fed71a8e1bd920f73e1a2d307984d85a946d4f83aa85cec80d5afdaf2edc`. Inclui hashes individuais, `first_bar_index/next_bar_index` `[0,24)`, `[24,48)`, `[48,72)` e intervalos UTC por arquivo. Valores de `declared_obtained_at_utc` (aprox. 00:16Z e 00:47Z) são **referências à disponibilização dos anexos nesta conversa**, NÃO horários do download real.
- Fechamento inicial informado: `95128.59000000` USDT; último fechamento `98220.50000000` USDT; mínima `94392.00000000`, máxima `98976.91000000` USDT; volume total reportado `46214.37535000` BTC. Apenas descrição do arquivo, **não desempenho de estratégia**.
- Artefatos CSV/manifesto/custódia/relatório produzidos **na conversa**, não publicados em commits. ZIPs e sidecars originais **não** enviados ao GitHub.

**Limite de autenticidade:** `MATCHED_SUPPLIED_LOCAL_SIDECAR` só comprova igualdade entre arquivos locais fornecidos; **não autentica quem publicou os dois arquivos**. `UNVERIFIED_SIDECAR_ORIGIN`, `UNVERIFIED_LOCAL_SIDECARS` e `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED` permanecem. Nenhum log real de chegada/confirmacão original das barras foi observado.

## Gate pendente (não reimplementar TB-005-I)

Executar no Windows local `examples/combine_spot_archives.py` com os três ZIPs e sidecars (ordem 02, 03, 04), `--base BTC --quote USDT` e uma data UTC declarada por arquivo, saída em pasta externa ao Git. Em seguida executar `examples/check_local_spot_csv.py` no CSV + manifesto agregado; conferir **3 arquivos, 72 candles, intervalo `2025-01-02T00:00Z .. 2025-01-05T00:00Z`** e hash do CSV resultante `0d926f40855c1307641269241d58303ee13531b238db8454c723fe908f03fd0e`. Preservar a custódia por fonte; se houver divergência material, registrar e corrigir no módulo existente sem duplicar validação.

Até essa saída real da CLI, TB-005-J **não pode ser marcada como VALIDADA EM RUNTIME ORIGINAL**. Mesmo após a execução, não haverá autorização operacional, autenticação independente da Binance ou demonstração de estratégia lucrativa. A TB-005 geral permanece aberta.
