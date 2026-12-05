# TB-005-J — Auditoria offline de 3 ZIPs Spot BTCUSDT 1h, 2025-01-02 a 2025-01-04

**Estado: CONCLUÍDA — VALIDADA EM RUNTIME OFFLINE NA MÁQUINA DO USUÁRIO.** Auditoria independente dos três ZIPs externos e seus `.CHECKSUM` aprovada anteriormente; a execução das **duas CLIs originais** `examples/combine_spot_archives.py` (TB-005-I) e `examples/check_local_spot_csv.py` (TB-005-F) contra os três arquivos externos **também foi comprovada por log PowerShell**, com 72 candles, SHA consolidado idêntico e três registros de custódia. Esta conclusão diz respeito **somente à compatibilidade e integridade local**; não é autenticação independente da Binance, prova de disponibilidade histórica ou validação financeira.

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

**Auditoria independente anterior (agora confrontada com a execução da CLI original):**
- CSV normalizado `TB-SPOT-CSV/v1`, **72 candles**, **8.143 bytes**, SHA-256: `0d926f40855c1307641269241d58303ee13531b238db8454c723fe908f03fd0e`.
- Hash CSV normalizado **somente do dia 02**: `3bb4a2681d42583dce31d7c7580326dafe85e8553a8bf49f377bd856f09d1cdd`, idêntico à auditoria TB-005-H e aos bytes gerados pela CLI original para aquele dia.
- Manifesto consolidado normalizado de auditoria: SHA-256 `d40de837909d793f837d86dd63e677dc78c63c1423840a3feb00e1f09a9120eb`.
- JSON de custódia de auditoria `TB-SPOT-ARCHIVE-BUNDLE/v1`: SHA-256 `6d66fed71a8e1bd920f73e1a2d307984d85a946d4f83aa85cec80d5afdaf2edc`. Inclui hashes individuais, `first_bar_index/next_bar_index` `[0,24)`, `[24,48)`, `[48,72)` e intervalos UTC por arquivo. Valores de `declared_obtained_at_utc` (aprox. 00:16Z e 00:47Z) são **referências à disponibilização dos anexos nesta conversa**, NÃO horários do download real.
- Fechamento inicial informado: `95128.59000000` USDT; último fechamento `98220.50000000` USDT; mínima `94392.00000000`, máxima `98976.91000000` USDT; volume total reportado `46214.37535000` BTC. Apenas descrição do arquivo, **não desempenho de estratégia**.
- Artefatos CSV/manifesto/custódia/relatório produzidos **na conversa**, não publicados em commits. ZIPs e sidecars originais **não** enviados ao GitHub.

**Limite de autenticidade:** `MATCHED_SUPPLIED_LOCAL_SIDECAR` só comprova igualdade entre arquivos locais fornecidos; **não autentica quem publicou os dois arquivos**. `UNVERIFIED_SIDECAR_ORIGIN`, `UNVERIFIED_LOCAL_SIDECARS` e `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED` permanecem. Nenhum log real de chegada/confirmacão original das barras foi observado.

## Gate executado — execução original no PowerShell do usuário

**Condição de ambiente:** na raiz `C:\Projetos\trader-binance`, `git status --short` sem linhas de alteração; `git pull --ff-only origin develop` por fast-forward `fb7cccd..4e2f717` (somente atualizações documentais TB-005-J). As CLIs já integradas à `develop` foram executadas em seguida. A data `--obtained-at-utc` de cada arquivo é uma **declaração** da disponibilização dos anexos na conversa, não um timestamp original de download verificado.

O log do usuário apresenta exatamente:

```text
TB-005-I: CONSECUTIVE LOCAL SPOT ARCHIVES ACCEPTED OFFLINE
Archives: 3
Candles: 72
Pair: BTCUSDT
Period: 2025-01-02T00:00:00+00:00 to 2025-01-05T00:00:00+00:00
Archive 1: BTCUSDT-1h-2025-01-02.zip rows=[0,24) ZIP SHA256=7615431267eec61ab67add2206f2efdfd53c38cb0db21322aec013c12203a084 CHECKSUM=MATCHED_SUPPLIED_LOCAL_SIDECAR ORIGIN=UNVERIFIED_SIDECAR_ORIGIN
Archive 2: BTCUSDT-1h-2025-01-03.zip rows=[24,48) ZIP SHA256=f5bb795fe2f7d3a8c5e2ff17af092a9b9345432be679e8b53111c9864dc3dbb2 CHECKSUM=MATCHED_SUPPLIED_LOCAL_SIDECAR ORIGIN=UNVERIFIED_SIDECAR_ORIGIN
Archive 3: BTCUSDT-1h-2025-01-04.zip rows=[48,72) ZIP SHA256=ba95b069e29acd31966f76a93be19bed36c48224e56efbaa742c9afaeee93046 CHECKSUM=MATCHED_SUPPLIED_LOCAL_SIDECAR ORIGIN=UNVERIFIED_SIDECAR_ORIGIN
Combined CSV: C:\Users\mayko\AppData\Local\Temp\tb005j-20261108-205615\combined.csv
Combined manifest: C:\Users\mayko\AppData\Local\Temp\tb005j-20261108-205615\manifest.json
Per-archive custody: C:\Users\mayko\AppData\Local\Temp\tb005j-20261108-205615\custody.json
NO INDEPENDENT ORIGIN AUTHENTICATION OR OBSERVED HISTORICAL RECEIPTS
NO NETWORK, NO ORDERS, NO FINANCIAL AUTHORIZATION
TB-005-F: LOCAL CSV VERIFIED FOR STRUCTURE/COVERAGE ONLY
Candles: 72
Pair: BTCUSDT
Window: 2025-01-02T00:00:00+00:00 to 2025-01-05T00:00:00+00:00
SHA256 checked: 0d926f40855c1307641269241d58303ee13531b238db8454c723fe908f03fd0e
Provider claim: BINANCE_MULTI_PUBLIC_ARCHIVES_UNVERIFIED
Availability: ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED
Origin: UNVERIFIED_USER_DECLARATION
TB-005-J: HASH CONSOLIDADO CONFIRMADO
```

Os comandos PowerShell tinham verificações que lançariam erro se qualquer CLI retornasse código de saída diferente de zero ou se o hash final fosse diferente do esperado. Não houve exceção, e a confirmação final apareceu. A tabela de custódia impressa contém exatamente os três ZIPs e os três SHA-256 já identificados na auditoria anterior.

**Comparação cruzada:** os SHA de cada ZIP e o SHA consolidado do CSV coincidem com a auditoria independente. O validador TB-005-F aceitou novamente os 72 candles do intervalo completo. Nenhuma divergência material foi constatada; **não há correção de código nem reexecução da auditoria necessária** para fechar este gate.

## Conclusão e continuidade

**TB-005-J encerrada como VALIDADA EM RUNTIME OFFLINE.** O pipeline original TB-005-G → TB-005-I → TB-005-F consumiu uma sequência externa de três dias e preservou a custódia por arquivo. **Limites preservados:** `MATCHED_SUPPLIED_LOCAL_SIDECAR` compara apenas ZIP e checksum locais; `UNVERIFIED_SIDECAR_ORIGIN` e `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED` não são certificação de origem nem logs de recepção reais. **Não** foi executado walk-forward com os 72 candles externos nesta TB-005-J; os 2 folds anteriores foram apenas da demo sintética da TB-005-I.

**TB-005 geral continua EM ANDAMENTO. Próxima frente técnica única PROPOSTA TB-005-K:** usar **sem novo backtester** os 72 candles externos já admitidos para uma pesquisa EMA/SMA offline com plano e custos explícitos, registrando resultados negativos, benchmarks e limites, **classificada como análise exploratória retrospectiva**, não avaliação prospectiva pré-registrada, independência estatística ou promessa de lucro. Evitar sobreajuste e não conceder permissões operacionais. Nenhum SDK, credencial, conta, paper conectado, ordem ou capital autorizado.
