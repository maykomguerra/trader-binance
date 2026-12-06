# TB-010-A — Coleta pública 1h, funding e métricas (até 2024-12)

**Estado: IMPLEMENTED (só dados gerados nos testes).** A coleta real roda na máquina do Owner; este servidor não acessa `data.binance.vision`. Plano: [TB-010](../research/TB-010-AI-DISCOVERY-PROGRAM.md), D-025.

## O que faz

- `src/trader_binance/tb010_public_data.py` (stdlib, sem rede):
  - planeja os arquivos públicos de três tipos: `spot_1h` (klines 1h mensais), `um_funding` (funding mensal dos futuros USD-M) e `um_metrics` (métricas diárias: open interest e razões long/short);
  - **recusa 2025 e depois** (juiz selado) no planejamento, na coleta e na leitura;
  - baixa com CHECKSUM, valida com o leitor estrito do tipo, grava com recibo e retoma sem baixar de novo; 404 vira `MISSING_UPSTREAM`, sem parar a coleta;
  - leitores com `available_ms` (fechamento do candle, hora do cálculo do funding, hora de criação da métrica) para a base de features ponto-no-tempo;
  - o 1h mantém o **volume comprador agressor** (`taker_buy_*`) e o número de negócios; candles anômalos são descartados e contados, como no TB-006-F;
  - `select_liquid_symbol_months`: escolhe o que coletar em 1h, as top-N por volume no mês anterior ou no mesmo mês. É regra de **coleta**; o estudo escolhe as moedas depois, de forma causal.
- `examples/collect_tb010_public_data.py`: subcomandos `select` (usa o universo 1d já coletado) e `collect` (um tipo por execução), com relatório de arquivos ausentes.

Reuso: verificação de ZIP/CHECKSUM, gravação atômica e bloqueio de pasta temporária do TB-005-G/L; leitura do universo do TB-006-F.

## Limites

- Os cabeçalhos de funding e métricas seguem o formato conhecido do arquivo público. Se o formato real for outro, o leitor **recusa** e mostra o cabeçalho encontrado; o ajuste só acontece depois de conferir o arquivo real.
- `ASSUMED_AT_TIMESTAMP_NOT_OBSERVED`: o momento em que cada dado ficou público é presumido pelo carimbo de tempo.
- Funding e métricas são só informação para decisões Spot. Nada é negociado em futuros (D-001).
- Ainda não existe a base de features nem o avaliador (TB-010-B).

## Correção após a primeira coleta real (2026-12-06)

- `AAVEUSDT-1h-2020-12` foi recusado pela linha de manutenção da corretora de 2020-12-21 (zero negócios, `close_time` antes do `open_time`). O leitor 1h passa a descartar e contar essa linha como `ZERO_TRADE_ROW_CLOSE_BEFORE_OPEN`, a mesma regra do TB-009-E. A regra foi decidida só pelo formato da linha, sem olhar retorno. Qualquer outro defeito de horário continua recusando o arquivo.
- A CLI passa a tratar queda de conexão (`WinError 10054`) como erro que pode ser repetido, com até 5 tentativas.
- `BTCUSDT-1h-2017-09`, linha 136: uma vela normal (441 negócios) com `close_time` 1 ms além do fim da hora. Passa a ser aceita como vela completa, com `available_ms` igual a abertura + 1 h.
- `BTCUSDT-1h-2018-02`, linhas 170–212: depois da parada da corretora de 08 e 09/02/2018, 43 velas abrem fora da grade horária (xx:08:14.789). Passam a ser descartadas e contadas como `OFF_GRID_CANDLE`, e a hora fica ausente. Arquivo fora de ordem, fora do mês ou em microssegundos continua sendo recusado.
- Vela completa com `close_time` até 5 s além do fim da hora (VENUSDT 2018-07, +1 s; nove moedas em 24/12/2021 04:00 UTC, de +0,1 a +2,4 s, encontradas numa varredura prévia dos 76 símbolos restantes) passa a ser aceita, com disponibilidade contada a partir do fim da hora. Acima de 5 s, o arquivo continua sendo recusado.
