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
