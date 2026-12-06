# TB-009-E — Dados de 15m/1h/4h e portões 1–3 do P5 (engenharia)

**Estado: IMPLEMENTADO + TESTADO só com dados sintéticos.** Nenhum preço real foi lido ainda. Não conecta à Binance com conta, não usa credenciais e não envia ordens. 2025 continua selado.

**Origem:** pré-registro [TB-009-D](../research/TB-009-D-P5-CONFLUENCE-PREREGISTRATION.md) (D-023), seção 7 e adendo 7.1.

## Delta

| Arquivo | Mudança |
| --- | --- |
| `src/trader_binance/strategy_plugin.py` | caminho rápido do avaliador: em vez de reconsultar o replay a cada barra (custo quadrático), verifica se todas as velas do prefixo já estavam disponíveis; é **exatamente equivalente** (os testes de reprodução bit a bit do TB-005-C, com recebimentos atrasados, continuam passando). A suíte caiu de 22 s para 12 s. Limite por janela 512 → 10.000 barras |
| `src/trader_binance/replay.py`, `variant_study.py` | limites de 10.000 → 300.000 barras no total e 512 → 10.000 por segmento (só orçamento; nenhuma aritmética muda) |
| `src/trader_binance/kline_archive.py` (novo) | leitor de arquivo mensal para qualquer intervalo, mesmas regras da TB-006-F: integridade recusa, anomalia de uma vela descarta e conta, **falha da corretora é contada e nunca preenchida**; `contiguous_runs` divide o histórico nas falhas; recusa 2025 |
| `src/trader_binance/public_archive_collector.py`, `examples/collect_binance_spot_history.py` | opção `--gap-tolerant` para meses com falhas (o padrão continua exigindo mês completo) |
| `src/trader_binance/event_study.py` | estudo sobre vários trechos contínuos (BTC + ETH somados), `min_signal_at`, nulo em ponto flutuante (só estatística) |
| `src/trader_binance/tb009_research.py` (novo) | portões 1–3 do P5 com os parâmetros do adendo |
| `examples/research_tb009_events.py` (novo) | CLI offline: lê os arquivos coletados, roda os portões, grava relatório JSON e o ledger |
| `tests/test_tb009_data_and_gates.py` (novo) | 6 testes |

## Regra de qualidade nova (achada na coleta real)

`BTCUSDT-15m-2020-12.zip` (SHA-256 confere com o `.CHECKSUM` oficial) tem uma linha de 2020-12-21 14:00 UTC, provavelmente da manutenção da Binance, com O=H=L=C, volume 0, 0 negócios e `close_time` **anterior** ao `open_time`. O leitor recusava o mês inteiro. Regra nova, decidida só pelo formato da linha (nenhum retorno foi olhado): linha na grade, depois da anterior, dentro do mês, com `close_time` antes do `open_time`, volume zero e zero negócios é **descartada e contada** (`ZERO_TRADE_ROW_CLOSE_BEFORE_OPEN`), como uma vela faltando. Qualquer outro defeito de horário continua recusando o arquivo (teste cobre os dois casos).

## Custo medido

Em dados sintéticos de 1h com 52 mil velas, cada setup leva ~12–15 s com 1.000 sorteios do nulo. Estimativa para 15m (BTC + ETH, ~420 mil velas): poucos minutos por setup.

## Limites

- A rede deste ambiente de nuvem bloqueia `data.binance.vision`; a coleta e a execução rodam no computador do Owner (como nas TB-006-C/F).
- Portões 4–11 (confluência em walk-forward, DSR, PBO, ablação, holdouts) ficam na TB-009-F.

## Próximo passo único

Coletar BTCUSDT e ETHUSDT em 15m/1h/4h (2019-01 a 2024-12) e 1d (2018-01 a 2024-12) com `--gap-tolerant` e rodar `examples/research_tb009_events.py`.
