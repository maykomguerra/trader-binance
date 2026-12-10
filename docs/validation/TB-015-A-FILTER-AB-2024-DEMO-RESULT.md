# TB-015-A — Demonstração 2024 do comparador A/B de filtro (prova de engenharia)

**Data:** 2026-12-10. **Código:** `develop` após o [PR #87](https://github.com/maykomguerra/trader-binance/pull/87). **Estado:** RUNTIME_VALIDATED (offline) para a ferramenta. **Nenhum veredito** sobre o filtro: dados de 2024 já usados, filtro D4 `sma50` já rejeitado (D-034), N continua 89.

## Como foi rodado

Os 60 arquivos públicos de candles 1h (BTCUSDT e ETHUSDT, 2023-10 a 2024-12, ZIP + CHECKSUM) foram lidos de `C:\TraderBinanceData\tb010\spot_1h` na máquina do Owner, copiados sem alteração para o ambiente do agente e verificados pelo leitor estrito da TB-010-A. Comando:

```
python examples/compare_filter_ab.py --data-dir <tb010> --run-root <ab> \
  --strategy BUY_HOLD_BTC --entry-filter D4_SMA50 --out ab-2024-report.json
```

- `dataset_sha256 = 049fd3ec882e724cf0cefd6e2f6aa29fd34cc69d1a1366fb344b4932d9997c10`
- Capital virtual 10.000 USDT, taxa 10 bps, slippage 5 bps, filtros declarados `cea29760…`, política de risco `956625bb…`, janela 2024-01-01 a 2025-01-01.
- Relatório (`TB-FILTER-AB-REPORT/v1`) com SHA-256 `59f886c5aeebbf5b3b19db936d423fcdf358d6284eff0beaec0388b5a5f783c3`; abre na aba "A/B de filtro" da Conta simulada.

## Reprodução

O braço A (BUY_HOLD_BTC sem filtro) terminou com **12.419,57 USDT**, exatamente o valor do [resultado TB-011-D](TB-011-D-PAPER-LOOP-2024-RUNTIME-RESULT.md). O gancho do filtro não mudou o loop quando está desligado.

## Resultado

| | Braço A (regra sozinha) | Braço B (com D4 `sma50`) |
| --- | --- | --- |
| Patrimônio final | 12.419,57 | 12.720,91 |
| Retorno | +24,20% | +27,21% |
| Maior queda (marcada) | 10,57% | 12,09% |
| Taxas estimadas | 7,99 | 8,44 |
| Operações | 2 | 2 |

Operação por operação:

- **A0001** BTCUSDT, entrada em 2024-01-02, stop em 2024-01-18, −227,32. Filtro permitiu (fecho 44.179,55 acima da média de 50 dias, 40.620,75). **Tomada pelo B**, mesmo tamanho e mesmo resultado.
- **A0002** BTCUSDT, reentrada em 2024-01-19, aberta no fim, +2.646,90 marcado. Filtro **vetou** (fecho 41.327,50 abaixo da média, 42.957,29).
- **B0002**, **adicionada pelo B** em 2024-01-30, quando o fecho voltou acima da média: +2.948,23 marcado, com quantidade maior (0,05872 contra 0,05072), porque entrou mais barato. O alerta `TRADES_ADDED_BY_ARM_B` apareceu como esperado: é divergência de caminho, não o filtro adicionando operação.
- O filtro vetou também 10 entradas em dias em que o braço A já estava posicionado (listadas no relatório com motivo e hash da entrada).

**Custo das decisões:** em **valor fixo** (tamanhos do A) o filtro custou **−2.646,90**, porque pulou a única operação vencedora do A. Na **carteira** o B terminou **+301,33** à frente, porque a entrada atrasada de 11 dias saiu mais barata. Os dois números mostram exatamente o que a TB-RES-008 pediu: pular muda o caminho, e só o valor fixo isola a decisão do filtro.

**Nulo de pulo aleatório:** 1 pulada em 2 operações, p = 1,0. **Amostra abaixo do mínimo** (1 de 30 entradas puladas): qualquer veredito seria INCONCLUSIVE, e este não é um teste do filtro.

## O que isto prova e o que não prova

- Prova: a ferramenta roda nos dados reais coletados, reproduz o braço A já validado, recusaria braços com manifestos diferentes, registra motivo e hash de cada decisão do filtro, separa custo em valor fixo e na carteira e sinaliza divergência de caminho.
- Não prova: nada sobre o D4 `sma50` nem sobre qualquer filtro de IA. Para isso vale o pré-registro de cada filtro, só para frente (após 2026-10-31 e após o corte de treino do modelo).
- Limites que continuam: um nível de custo por rodada, filtros declarados, disponibilidade presumida no fechamento da vela, capital virtual, sem ordens.
