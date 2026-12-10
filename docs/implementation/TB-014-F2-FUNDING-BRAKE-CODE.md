# TB-014-F2 — Código do freio por funding e testes sintéticos

**Data:** 2026-12-07 · **Estado:** IMPLEMENTED. Rodada única do [pré-registro TB-014-F2](../research/TB-014-F2-FUNDING-BRAKE-PREREGISTRATION.md) (D-050) feita em 2026-12-10 na máquina do Owner: principal **REJEITADA** ([resultado](../validation/TB-014-F2-FUNDING-BRAKE-2020-2024-RESULT.md), D-051).

## O que foi feito

| Arquivo | Conteúdo |
| --- | --- |
| `research/tb014/f2.py` | f7 pela mesma `funding_signal` do C1 (reusada, não copiada); limiar p90 causal; estados do freio; alvos da principal (BTC × freio) e do controle (D4 × freio); episódios; nulo de episódios deslocados (portão 5); Sharpe por metade; tabela de episódios; função dos 7 portões |
| `research/run_tb014_f2.py` | Rodada única: painel 1d do P4 (recusa 2025+) e funding BTCUSDT da TB-010-A (o leitor recusa 2025+, e o módulo recusa de novo); principal e controle nos três custos no simulador diário da H1 (TB-011-C); BTC comprar-e-manter e D4 sem freio; White's Reality Check (bloco 20, 2.000 sorteios, semente 20261210); nulo deslocado (1.000 sorteios, semente 20261209); verificação em 200 USDT; D-018 e RAS informativos; correlações; relatório JSON e ledger |
| `research/tests/test_tb014_f2.py` | 16 testes sintéticos da seção 9.2 |
| CI | `run_tb014_f2.py --help` no job de pesquisa |

## Testes sintéticos (seção 9.2)

f7 ignora registros no instante da decisão e depois dele (um registro 1 ms antes entra); f7 indefinido sem registros e sem supor intervalo de 8 h; leitura recusa funding de 2025; p90 usa só dias anteriores, exige 90 valores, pula indefinidos e limita a 365; freio desligado sem limiar, mantém o estado com f7 indefinido; episódios; execução na abertura seguinte e só quando o alvo muda (3 ordens para um episódio); controle = D4 × freio; nenhuma ordem recusada em 200 USDT; tabela de episódios; nulo deslocado preserva número e duração dos episódios e é reproduzível; cada portão reprova sozinho; Reality Check reprova quando o controle é o melhor.

Também rodou de ponta a ponta com painel e funding **gerados** (sem arquivos, sem ledger), só para provar que o script funciona; nada desses números é evidência.

## Escolhas de código que o pré-registro não fixava

Feitas sem olhar dados reais:

1. **"No máximo os últimos 365":** os últimos 365 valores **definidos** de f7 antes de t.
2. **Execução:** regra `h1` do simulador diário para alvos 0/1 (entra quando a posição é zero, sai inteira quando o alvo é zero; não reajusta deriva), regra `d4` para o controle (mínimo de troca 5%, como o D4).
3. **Nulo deslocado:** desloca a série de estados que comanda os dias de negociação da janela (decididos na véspera); um episódio pode ser cortado no ponto de volta do deslocamento circular. p = fração de sorteios com Sharpe ≥ o da principal, custo base.
4. **Episódios e portão 6:** contados na mesma série deslocada pelo nulo.
5. **DSR:** variância entre tentativas com D4 (12), H1 (2) e F1 (2) arquivados mais as 2 variantes da F2; N = máximo entre 91 e o N do ledger + variantes novas (hoje 89 + 2).
6. **Funding:** lido com o leitor da TB-010-A (`research/tb010/panel._load_funding`), que usa o instante do registro (`calc_time`) como `fundingTime`.

## Como rodar (máquina do Owner)

```powershell
$env:PYTHONPATH = "src;."
python research/run_tb014_f2.py `
  --universe-manifest docs/research/data/TB-006-F-UNIVERSE-LISTING.json `
  --data-dir C:\TraderBinanceData\xs_universe_1d `
  --funding-dir C:\TraderBinanceData\tb010 `
  --ledger docs/research/ledger/TB-RESEARCH-TRIALS.jsonl `
  --out C:\TraderBinanceData\reports\tb014-f2.json
```

`--funding-dir` é a pasta que contém `um_funding/BTCUSDT/*.zip`; na máquina do Owner, `C:\TraderBinanceData\tb010` (corrigido em 2026-12-10: a versão anterior deste doc apontava para `C:\TraderBinanceData`, e uma tentativa parou em BLOCKED antes de calcular ou gravar no ledger). Tempo real: 918 s. Tempo esperado: minutos (1.000 simulações do nulo e 2.000 sorteios do Reality Check).

## Limites

- Só dados sintéticos; nenhum resultado sobre BTC real.
- Sem Binance, credenciais, ordens, futuros ou dados de 2025–2026.
- Passar nos portões seria RUNTIME_VALIDATED offline, nunca autorização operacional; o juiz seria paper trading para frente, com protocolo próprio e decisão do Owner.
