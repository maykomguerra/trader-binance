# TB-016-A — Paper trading para frente com velas públicas após 2026-10-31

**Estado:** IMPLEMENTED (testes sintéticos; nenhuma vela real lida no CI). A rodada real na máquina do Owner ainda não foi feita.
**Decisões:** D-050 (o juiz daqui para frente é o paper trading após 2026-10-31), D-052 (aquecimento com set–out/2026, cartão do Owner de 2026-12-10).
**Não muda:** D-001, D-034 (D4 rejeitado), N = 91. Nada aqui é estratégia candidata nem autorização para operar.

## Objetivo

Rodar o loop de paper trading do TB-011 (estratégia → motor de risco → corretora simulada → ledger → diário) sobre **velas públicas 1h de BTCUSDT e ETHUSDT abertas a partir de 2026-11-01 00:00 UTC**. A rodada é retomada todo dia com os arquivos novos de `data.binance.vision`. O D4 `sma50` serve de referência.

## Estado inicial verificável

- `main` em 67391dd (PR #89) e `develop` em 94b4f83; `develop` é ancestral de `main`. Este trabalho parte de `main` para incluir a D-051.
- Reaproveitado sem mudar o comportamento: `paper_loop.py` (TB-011-D), `paper_broker.py` (TB-011-C), `ledger.py` (TB-011-B), `risk_engine.py` (TB-007-A), `paper_report.py` (TB-011-E), `filter_ab.py` e `entry_filters.py` (TB-015-A), além do leitor estrito 1h da TB-010-A.

## O que foi feito

1. **`forward_public_data.py`** (sem rede; o `fetch` é injetado):
   - planeja meses fechados (arquivo mensal) e o mês corrente (arquivos diários). Se o mensal ainda não saiu (404), cai para os diários;
   - recusa qualquer arquivo antes de 2026-11, exceto os **mensais** 2026-09 e 2026-10 com `seen_warmup` (D-052);
   - grava em `DATA_DIR/spot_1h_forward/SÍMBOLO/`, fora da pasta de pesquisa, com `.CHECKSUM` conferido e recibo `TB-016-FORWARD-FILE-RECEIPT/v1` gravado por último;
   - recusa o dia corrente (só pede dia já fechado em UTC);
   - a carga para no primeiro arquivo faltante, sem buraco silencioso, e corta todas as moedas no último dia comum.
2. **`tb010_public_data.parse_hourly_rows`**: as regras de linha do `parse_hourly` foram extraídas sem mudança, para servir também ao arquivo diário.
3. **Modo FORWARD no `PaperConfig`** (`window="FORWARD"`, `warmup_data`):
   - o início precisa ser em 2026-11-01 ou depois;
   - qualquer vela anterior a 2026-11-01 é recusada, ou anterior a 2026-09-01 com o aquecimento da D-052;
   - as rodadas HISTORICAL continuam seladas e com o mesmo `run_id`, porque a chave `window` só aparece no FORWARD.
4. **Retomada com dados que crescem:**
   - cada execução acrescenta uma linha em `data_segments.jsonl` com o SHA-256 do **conteúdo** das velas já processadas. Um mensal que substitui os diários dá o mesmo hash;
   - se uma vela já processada mudar, o loop para por INTEGRITY;
   - retomar dia a dia gera arquivos idênticos aos de uma rodada contínua (teste).
5. **CLI `examples/run_forward_paper.py`:**
   - `collect` só baixa com `--allow-public-download`;
   - `run` retoma os quatro braços até o último dia com dados e grava `ab-report.json` para a aba "A/B de filtro".

## Protocolo (fixado antes de qualquer vela para frente)

| Item | Valor |
| --- | --- |
| Janela | ticks de 2026-11-01 00:00 a 2027-05-01 00:00 UTC (6 meses, fim exclusivo) |
| Aquecimento | 2026-09-01 a 2026-10-31, somente para SMA 50, volatilidade 30 d e ATR 20; nenhuma métrica usa esse período (D-052) |
| Braços (10.000 USDT virtuais cada, D-037) | `CASH`; `BUY_HOLD_BTC` (braço A); `BUY_HOLD_BTC` + veto `D4_SMA50` (braço B, TB-015-A); `D4_MA50` (BTC/ETH, vol 50%) |
| Custos e filtros | os declarados em `config/binance_spot_filters_declared.json` (TB-011-C), já conferidos com o `exchangeInfo` público (TB-008-A) |
| Motor de risco | política padrão do TB-007-A, sem mudança |
| Leitura | mensal e só descritiva: patrimônio, queda máxima, ordens, recusas, kill switch e custo do filtro no A/B |
| Aceite de engenharia | (a) nenhuma parada por INTEGRITY sem causa explicada; (b) cadeias e reconciliação do relatório da Conta simulada sempre verdes; (c) retomada diária sem divergência; (d) todo buraco de dado aparece como DATA_STALE, nunca é preenchido |

**O que este protocolo não faz:**
- não promove nem reprova estratégia. O D4 continua rejeitado (D-034), e 6 meses com 1 a 3 trocas de posição não têm poder estatístico;
- não acrescenta tentativa ao ledger (N = 91);
- nenhum parâmetro é escolhido olhando dados de 2025–2026.

Qualquer filtro novo (IA, funding) precisa de pré-registro próprio antes de entrar como braço.

## Como evitar contaminação

- Parâmetros vêm todos de D-033 (D4) e TB-007-A (risco); nada é calibrado.
- O código recusa velas antes da janela, e a pasta para frente é separada. Os carregadores de pesquisa continuam recusando 2025+.
- Os únicos dados pré-janela lidos são set–out/2026, já abertos no juiz do C1 (D-046), e só como aquecimento (D-052).
- Disponibilidade continua `ASSUMED_AT_TIMESTAMP_NOT_OBSERVED`. A vela é usada só depois de publicada no arquivo diário, então a rodada nunca vê o futuro, mas também não mede latência real.

## Uso (máquina do Owner, uma vez por dia depois de 00:00 UTC)

```powershell
$env:PYTHONPATH = "src"
python examples/run_forward_paper.py collect --allow-public-download `
  --data-dir C:\TraderBinanceData\forward --seen-warmup
python examples/run_forward_paper.py run --data-dir C:\TraderBinanceData\forward `
  --run-root C:\TraderBinanceData\paper\forward-2026-11 --seen-warmup
python examples/export_paper_report.py --run-dir C:\TraderBinanceData\paper\forward-2026-11\D4_MA50 `
  --out C:\TraderBinanceData\paper\forward-2026-11\D4_MA50-report.json
```

## Testes

`tests/test_forward_paper.py` (9 testes, sem rede):
- janela e meses de aquecimento;
- coleta mensal mais diária, sem baixar duas vezes;
- mensal não publicado cai para os diários, e o dia corrente é recusado;
- a carga para no buraco e corta no dia comum;
- regras do `PaperConfig` e `run_id` histórico inalterado;
- velas antes da janela são recusadas;
- retomada diária com dados crescentes dá arquivos idênticos à rodada contínua;
- vela já processada revisada causa INTEGRITY, e revisão posterior ao segmento é aceita.

Suíte completa: 500 testes do núcleo verdes, `ruff` limpo.

## Limites

- Origem dos arquivos não autenticada (`UNSIGNED_SAME_HOST_SIDECAR`); filtros e custos declarados, não observados.
- Execução simulada na abertura da hora seguinte; sem livro de ofertas, latência ou rejeição real.
- Sem Binance autenticada, chave, SDK, ordem, Testnet/Demo ou capital. **Autorização financeira: nenhuma.**
