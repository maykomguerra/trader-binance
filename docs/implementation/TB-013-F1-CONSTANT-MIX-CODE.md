# TB-013-F1 — Código do mix constante e testes sintéticos

**Data:** 2026-12-07 · **Estado:** IMPLEMENTED (só dados sintéticos). **Não executado em dados reais.** A rodada única do [pré-registro TB-013-F1](../research/TB-013-F1-CONSTANT-MIX-PREREGISTRATION.md) (D-043) é o próximo passo, na máquina do Owner.

## O que foi feito

| Arquivo | Conteúdo |
| --- | --- |
| `research/tb013/f1.py` | Simulador do mix BTC/ETH/USDT: compra inicial na abertura do primeiro dia; decisão no fechamento de t só com as duas velas; regras `band` (principal), `monthly` (controle), `none` (mix parado) e `dates` (nulo); execução na abertura de t+1, vendas antes das compras, compras limitadas ao caixa, quantidade arredondada para baixo ao passo declarado, recusa abaixo de 5 USDT; ordem descartada se t+1 não tem as duas velas. Métricas, retorno de rebalanceamento (RR), RR semestral e por metade, nulo de datas aleatórias (portão 6), nulo informativo de caminhos embaralhados e a função dos 7 portões |
| `research/run_tb013_f1.py` | Rodada única: lê os arquivos 1d do P4 (recusa 2025+), roda principal e controle (e, com `--sensitivities`, as 3 sensibilidades) nos três custos, mix parado, BTC comprar-e-manter, D4 `sma50` BTC no mesmo avaliador diário, nulos, verificação em 200 USDT, D-018 informativo, correlações com BTC, D4 e H1 arquivada (refeita no mesmo painel); grava o relatório JSON e o ledger |
| `research/tests/test_tb013_f1.py` | 14 testes sintéticos da seção 8.2 do pré-registro |
| CI | `run_tb013_f1.py --help` no job de pesquisa |

## Testes sintéticos (seção 8.2)

Limites da banda em [0,25; 0,41667], com o peso do caixa contando; banda só dispara fora dela; rebalanceamento leva os três a 1/3 sem custo; execução na abertura de t+1 com a quantidade do fechamento de t; sem rebalanceamento o resultado é idêntico ao mix parado; ordem abaixo de 5 USDT recusada; dia sem vela não decide e execução sem vela é descartada; controle decide só no último dia do mês; mercado lateral oscilante dá RR > 0 e tendência pura dá RR < 0; nulo de datas reproduzível e com a mesma contagem de rebalanceamentos; nulo embaralhado reproduzível; portões calculados sobre 10 semestres e 2 metades; D4 `sma50` BTC do avaliador diário igual ao avaliador do TB-010-F.

Também rodou de ponta a ponta sobre arquivos ZIP **gerados** (8 moedas sintéticas, 2018–2024, fora do Git), só para provar que o script funciona; nada desses números é evidência.

## Escolhas de código que o pré-registro não fixava

Feitas sem olhar dados reais; registradas aqui e no relatório:

1. **Compra inicial:** valor por ativo = capital × peso ÷ (1 + custo), para a taxa caber no caixa; o mix parado faz a mesma compra.
2. **Sorteio do nulo (portão 6):** dias da janela em que há decisão possível (as duas velas presentes, exceto o último dia), sem reposição, com a semente `20261207`; p = fração de sorteios com RR ≥ RR da principal (sem correção +1, como está escrito). Contagem = rebalanceamentos **executados** da principal.
3. **Portão 7:** conta só as ordens de rebalanceamento (a compra inicial fica fora); sem nenhuma ordem, o portão é verdadeiro e o portão 2 reprova de qualquer forma (RR = 0).
4. **DSR:** variância entre tentativas estimada com os Sharpes arquivados do D4 (12) e da H1 (2) mais as variantes da F1 rodadas; N acumulado com piso 89 e os 12 do C1 reservados enquanto o C1 não estiver no ledger (mesma regra da H1).
5. **D4 de referência:** `btc_sma50_novol` refeito no avaliador diário; divergência do arquivado (1 h) é só reportada, não para a rodada, porque a F1 não tem portão contra o D4.
6. **D-018 informativo:** os mesmos alvos fixos pelo `simulate_d018` da H1, que entra a partir de zero e não redimensiona; logo não rebalanceia. Serve só para mostrar o efeito do limite de 50% em BTC+ETH.

## Como rodar (máquina do Owner, quando ela estiver livre)

```powershell
$env:PYTHONPATH = "src;."
python research/run_tb013_f1.py `
  --universe-manifest docs/research/data/TB-006-F-UNIVERSE-LISTING.json `
  --data-dir C:\TraderBinanceData\xs_universe_1d `
  --ledger docs/research/ledger/TB-RESEARCH-TRIALS.jsonl `
  --out C:\TraderBinanceData\reports\tb013-f1.json
```

Sem `--sensitivities` na rodada principal, salvo decisão do Owner (contam no N). Tempo esperado: dominado pelos 2 × 1.000 sorteios de cada nulo e pela H1 refeita; minutos, não horas.

## Limites

- Só dados sintéticos; nenhum resultado sobre BTC/ETH reais.
- Sem Binance, credenciais, ordens ou dados de 2025–2026.
- Passar nos portões seria RUNTIME_VALIDATED offline, nunca autorização operacional.
