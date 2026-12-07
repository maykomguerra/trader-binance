# TB-014-F2 — Pré-registro: freio por funding alto no BTC Spot

**Data:** 2026-12-07 · **Estado:** DOCUMENTED (pré-registro). As regras abaixo valem a partir do merge deste documento, **antes** de qualquer código da família ou de qualquer dado olhado para ela. **Não executado.**
**Origem:** [TB-RES-007](TB-RES-007-NEXT-SPOT-FAMILY-AFTER-F1.md), seção 5, aceita pelo Owner no cartão de decisão de 2026-12-07 ("Pré-registrar a F2"). Onde o rascunho era omisso, a escolha está marcada como **detalhe operacional** e foi feita sem olhar dados.
**Base:** `trader-binance/develop@3fa4337`. N vigente: 89 (D-049). Regras de multiplicidade da D-047 (White's Reality Check como portão; RAS só relatado).

## 0. O que este documento não autoriza

- Não executa a F2.
- Usa o funding do perpétuo **só como informação** para decidir uma posição Spot. Nenhum futuro, margem ou alavancagem é simulado ou operado; a D-001 não muda.
- Não usa 2025–2026 para nada (D-036); o juiz, se houver, é o paper trading **para frente** (seção 8).
- Sem Binance autenticada, credenciais, ordens ou capital real. Aprovado aqui é RUNTIME_VALIDATED offline, nunca OPERATIONALLY_AUTHORIZED.

## 1. Hipótese

Ficar fora do BTC (em USDT) nos dias em que o funding do perpétuo BTCUSDT está no topo da sua própria distribuição recente **melhora o Sharpe e reduz a queda máxima** do comprar-e-manter BTC, depois dos custos, e o momento escolhido pelo funding é melhor que o acaso.

**Justificativa econômica:** funding alto significa comprados alavancados pagando para manter posição; o mercado fica frágil e quedas pequenas viram liquidações em cascata. Quem paga a "vantagem" são os alavancados liquidados; o freio só evita estar exposto nessa hora.
**Evidência externa:** Schmeling, Schrimpf e Todorov, "Crypto carry", BIS WP 1087 (carry alto prevê quedas de preço). Força e limites: TB-RES-007, seção 2.
**O que é novo:** o funding só foi usado como indicador transversal (D1/D2) e como fonte de retorno (C1). Nunca como freio de exposição no tempo. O D4 sai depois da queda; a F2 sai antes.

## 2. Dados

- **BTCUSDT Spot 1d:** os mesmos arquivos públicos do P4/H1/F1 (`xs_universe_1d`, com `.CHECKSUM`); abertura e fechamento diários.
- **Funding USD-M BTCUSDT:** arquivos públicos mensais `um_funding` da TB-010-A, 2019-09 a 2024-12 (o mesmo conjunto usado no C1). Cada registro vale no seu `fundingTime`; o intervalo entre registros **não** é assumido.
- Nenhum arquivo com data ≥ 2025-01-01 é lido. Open interest (`um_metrics`) **não** é usado.

## 3. Regras (configuração principal, única)

Todas as datas em UTC. "Dia t" = vela diária que fecha às 00:00 de t+1; T(t) = 00:00 de t+1 é o instante da decisão.

| Item | Regra |
| --- | --- |
| **Sinal** | f7(t) = soma das taxas de funding com `fundingTime` em [T(t) − 7 dias, T(t)), × 365/7. Sem nenhum registro na janela: f7(t) indefinido (a mesma função do C1, `funding_signal`) |
| **Limiar** | p90(t) = percentil 90 (interpolação linear, padrão do numpy) dos valores definidos de f7 nos dias anteriores a t, no máximo os últimos 365; exige pelo menos 90 valores. **Detalhe operacional:** sem 90 valores, o freio fica desligado |
| **Freio** | Ligado se f7(t) ≥ p90(t); desligado se f7(t) < p90(t); f7(t) indefinido: mantém o estado anterior |
| **Principal** | Alvo em BTC = 100% com freio desligado, 0% (tudo em USDT) com freio ligado |
| **Execução** | Decisão no fechamento de t; ordem a mercado na **abertura de t+1** só quando o alvo muda; corretora simulada da TB-011-C (filtros declarados, passo, mínimo de 5 USDT; nunca arredonda para cima). A carteira começa 100% em USDT antes da janela; o alvo do fechamento de 2019-12-31 é executado na abertura de 2020-01-01 |
| **Motor de risco D-018** | Fora dos portões, como na H1 e na F1; uma execução com o RiskEngine é só relatada |
| **Capital** | 10.000 USDT virtuais (D-037) e uma verificação em 200 USDT (portão 7) |

## 4. Configurações, benchmarks e N

| Papel | Configuração | Conta no N |
| --- | --- | --- |
| **Principal** | Seção 3 | Sim |
| **Controle** | D4 `sma50` BTC (sem vol-alvo, mínimo de troca 5%) com o mesmo freio: alvo = alvo do D4 × (1 se freio desligado, 0 se ligado) | Sim |
| Benchmark | BTC comprar-e-manter (benchmark do Reality Check) | Não |
| Benchmark | D4 `sma50` BTC sem freio, no mesmo avaliador diário | Não (já contado) |

**N:** 89 → **91**. Se outra família rodar antes, o DSR usa o N acumulado na execução, nunca menos de 91. Nenhuma sensibilidade é pré-registrada; rodar qualquer variação depois é tentativa nova, com pré-registro próprio.

## 5. Janela e custos

- **Medida:** 2020-01-01 a 2024-12-31, a mesma de D4, H1, F1 e C1. Esses anos (preço e funding) já foram usados; por isso o N cresce.
- **Custos** (por lado, sobre o valor negociado): base 10 + 5 bps; adverso 20 + 15 bps; severo 40 + 35 bps (D-014).

## 6. Portões (todos obrigatórios, sobre a principal)

Retornos diários líquidos, marcados no fechamento.

| # | Portão |
| --- | --- |
| 1 | Retorno total > 0 **e** Sharpe líquido > 0 com custo severo |
| 2 | Com custo base: Sharpe líquido maior que o do BTC comprar-e-manter **e** queda máxima ≤ 80% da queda máxima do BTC |
| 3 | Deflated Sharpe ≥ 0,95 com o N acumulado (≥ 91); variância entre tentativas estimada com os Sharpes arquivados de D4 (12), H1 (2) e F1 (2) mais as variantes da F2 rodadas |
| 4 | **White's Reality Check** (D-047): retornos diários (custo base) da principal e do controle contra o BTC comprar-e-manter; bootstrap estacionário com bloco médio de 20 dias; 2.000 sorteios; semente 20261210. Exige p < 0,05 **e** que a principal seja a variante de maior média de excesso |
| 5 | Nulo de episódios deslocados: a série diária de estados do freio na janela é deslocada circularmente por um mesmo k sorteado em [30, n − 30) (mantém número e duração dos episódios); 1.000 sorteios, semente 20261209, custo base. p = fração de sorteios com Sharpe ≥ o da principal; exige p ≤ 0,05 |
| 6 | Pelo menos **8 episódios** de freio na janela (episódio = sequência máxima de dias consecutivos com o freio ligado) **e** Sharpe da principal maior que o do BTC em cada metade (2020-01 a 2022-12 e 2023-01 a 2024-12), custo base |
| 7 | Na verificação em 200 USDT: zero ordens recusadas por mínimo |

**PBO:** não se aplica (uma configuração principal). **RAS** (D-047): relatado, não decide.

**Reprovação:** falhar em qualquer portão. Não se ajusta janela do funding, percentil, histórico mínimo, regra de volta, ativo ou janela de medida depois de ver o resultado.

## 7. Relatar (não é portão)

- Controle × D4 sem freio: Sharpe, queda e retorno (o freio acrescenta algo ao D4?).
- Lista de episódios (início, fim, duração, retorno do BTC durante o episódio) e retorno total perdido ou evitado nos dias de freio.
- Correlação dos retornos diários com BTC e D4, inteira e nos 10% piores dias do BTC.
- RAS da família; execução com o RiskEngine D-018.

## 8. Juiz

O funding de 2025-01 a 2026-10 já foi visto em agregado no juiz do C1 (D-048); por isso 2025–2026 **não** serve de juiz para a F2. Se a principal passar em todos os portões, o juiz será o **paper trading para frente** com velas e funding posteriores a 2026-10-31, com duração mínima e critérios fixados num protocolo próprio **antes** de começar, e decisão do Owner para abri-lo. Se reprovar, a família é arquivada sem juiz.

## 9. Execução, código e reuso

1. **Código novo, só depois do merge deste documento:** `research/tb014/` com o limiar causal, o freio, os episódios e o nulo deslocado; `research/run_tb014_f2.py`. Reuso: `research/tb_res003/carry.py` (leitura e `funding_signal`), `research/tb012/h1.py` (painel 1d, simulador, D4, `simulate_d018`), `research/multiplicity.py` (Reality Check, RAS), `trader_binance.overfitting` (DSR), ledger.
2. **Testes sintéticos antes de dados reais:** f7 exclui registros no instante da decisão e posteriores; p90 usa só dias anteriores e exige 90 valores; freio mantém o estado com f7 indefinido; execução na abertura seguinte e só quando o alvo muda; controle = D4 × freio; contagem de episódios; nulo deslocado preserva número e duração dos episódios; Reality Check reprova quando o controle é o melhor; nenhuma ordem abaixo de 5 USDT em 200 USDT; leitura recusa 2025+.
3. **Rodada única** na máquina do Owner, sem mudança de código ou parâmetros entre os testes sintéticos e a rodada; registro no ledger inclusive se reprovada; resultado em `docs/validation/`.

## 10. Avisos prévios

- É um freio de risco sobre o mesmo BTC, não uma fonte de retorno nova.
- Em 2020–2021 o funding ficou alto durante as maiores altas; sair nessas horas pode custar muito retorno e reprovar o portão 2. Isso é um resultado válido.
- Poucos episódios independentes em cinco anos: o teste tem pouco poder estatístico, e o portão 6 existe para não aprovar por dois ou três acertos.
