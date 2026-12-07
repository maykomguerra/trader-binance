# TB-013-F1 — Pré-registro: mix constante BTC/ETH/USDT com rebalanceamento por bandas

**Data:** 2026-12-07 · **Estado:** DOCUMENTED (pré-registro). As regras abaixo valem a partir do merge deste documento, **antes** de qualquer código da família ou de qualquer dado olhado para ela. **Não executado.**
**Origem:** [TB-RES-005](TB-RES-005-NEXT-SPOT-FAMILY-PLAN.md), seção 6, aceita pelo Owner sem ajustes em 2026-12-07 ("aceito"). Este documento só detalha o que a seção 6 já fixou; onde ela era omissa, a escolha está marcada como **detalhe operacional** e foi feita sem olhar dados.
**Base:** `trader-binance/develop@4db02aa`. N vigente: 87 (D-042).

## 0. O que este documento não autoriza

- Não executa a F1. Nenhum dado de BTC/ETH foi lido para escrevê-lo.
- Não abre o juiz 2025–2026 (D-036). Se a F1 passar em todos os portões, levar a configuração congelada ao juiz é **decisão separada do Owner**, ainda não tomada.
- Sem Binance autenticada, credenciais, ordens, derivativos ou capital real. Só arquivos públicos já coletados (D-012).
- Um resultado aprovado aqui é RUNTIME_VALIDATED offline, nunca OPERATIONALLY_AUTHORIZED. Não muda o mandato D-001 nem os limites D-018.

## 1. Hipótese

Uma carteira Spot com pesos fixos de 1/3 em BTC, 1/3 em ETH e 1/3 em USDT, rebalanceada ao alvo só quando algum peso sai de uma banda fixa, ganha **mais que a mesma carteira sem rebalancear** depois dos custos (retorno de rebalanceamento > 0), com queda máxima bem menor que a do BTC.

**Justificativa econômica:** rebalancear vende o que subiu e compra o que caiu; o investidor fornece liquidez em nível de carteira e é pago quando os preços relativos revertem, e ganha o "retorno de volatilidade" de ativos muito voláteis combinados com caixa. Pagamento côncavo: ganha em mercado oscilante, perde em tendência forte.
**Evidência externa:** Hallerbach (*J. Asset Management*, 2014); Cuthbertson, Hayley, Motson e Nitzsche (*IJFE*, 2016), que alertam que boa parte do "prêmio" é diversificação e que o comprar-e-manter também a tem, por isso o benchmark principal aqui é o mesmo mix parado; Quantpedia (cripto, sem custos, força C); reversão relativa de 4–6 semanas (Dobrynskaya). Força e limites: TB-RES-005, seção 4.
**O que é novo em relação ao já testado:** todas as famílias rejeitadas (P1–P5, D1–D4, H1) compram força e saem na fraqueza. A F1 faz o oposto e não tem sinal de previsão. O ledger não tem nenhuma tentativa de mix constante.

## 2. Dados

- **Fonte:** klines Spot **1d** de BTCUSDT e ETHUSDT do arquivo público `data.binance.vision`, os mesmos arquivos já coletados para P4/H1, com `.CHECKSUM` e recibo de custódia. Nenhum arquivo de 2025 ou 2026 é lido.
- **Campos usados:** abertura e fechamento diários. Nada mais.
- **Buracos:** se faltar a vela de um dos dois ativos num dia, nesse dia não há verificação de banda nem execução; a carteira é marcada pelo último fechamento disponível. A contagem de dias faltantes é reportada. **Detalhe operacional.**
- **Correções do laboratório:** valem as da D-035/D-038 (buracos de velas, `available_ms`).

## 3. Regras (configuração principal, única)

Todas as datas em UTC. "Dia t" = candle diário que fecha às 00:00 de t+1.

| Item | Regra |
| --- | --- |
| **Ativos e pesos-alvo** | BTC 1/3, ETH 1/3, USDT 1/3. Sem otimização, sem outros ativos |
| **Início** | Carteira 100% USDT antes de 2020-01-01; compra inicial dos alvos na **abertura** da vela de 2020-01-01, com custo do cenário. O benchmark do mix parado começa com a mesma compra, no mesmo preço e custo |
| **Gatilho (banda)** | No fechamento de cada dia t, calcula os pesos com os fechamentos de t. Se **algum** dos três pesos estiver fora de [1/3 × 0,75; 1/3 × 1,25] = [0,25; 0,41667], dispara o rebalanceamento. A banda é relativa de 25% e não muda |
| **Rebalanceamento** | Leva **todos** os ativos ao alvo de 1/3, calculado com o patrimônio no fechamento de t. Vendas antes das compras, ambas na **abertura de t+1** com custo do cenário. Se o preço de abertura afastar os pesos do calculado, executa-se a quantidade calculada no fechamento, limitada ao saldo disponível; não há segunda rodada no mesmo dia. **Detalhe operacional** |
| **Ordens** | Quantidade arredondada para baixo ao passo declarado (TB-011-C); ordem abaixo do mínimo de 5 USDT não é enviada e conta como recusa. Nunca arredonda para cima |
| **Motor de risco D-018** | **Fora dos portões** na rodada principal, como na H1 (D-042). A D-018 limita BTC+ETH a 50% do patrimônio, e o alvo da F1 é 2/3; ligá-lo mudaria a hipótese. Uma segunda execução com o RiskEngine ligado é **reportada à parte**, sem decidir nada. Operar a F1 com BTC+ETH acima de 50% exigiria decisão do Owner sobre a D-018 |
| **Capital** | 10.000 USDT virtuais (D-037), com uma execução de verificação em 200 USDT que reporta recusas por mínimo e o efeito do arredondamento. A de 200 USDT decide só o portão 7 |
| **Execução simulada** | Corretora simulada TB-011-C (filtros declarados de BTCUSDT/ETHUSDT, conferidos com o `exchangeInfo` público) e ledger TB-011-B |

## 4. Configurações, benchmarks e N

| Papel | Configuração | Conta no N |
| --- | --- | --- |
| **Principal** | Seção 3 (bandas de 25%) | Sim |
| **Controle** | Mesmo mix, rebalanceado ao alvo no **primeiro dia UTC de cada mês** (decisão no fechamento do último dia do mês anterior, execução na abertura do dia 1), sem banda | Sim |
| Benchmark principal | Mesmo mix **sem rebalancear** (compra inicial e nada mais) | Não |
| Benchmark | BTC comprar-e-manter | Não |
| Benchmark | D4 `sma50` BTC reproduzido no mesmo avaliador e janela | Não (já contado) |
| Só correlação | H1 arquivada (D-042) | Não (já contada) |

**N:** 87 → **89**. Se outra família rodar antes, o DSR usa o N acumulado no momento da execução, nunca menos de 89. **Sensibilidades** (bandas de 15% e 40%; pesos 40/40/20) são reportadas em seção separada, contam no N (+3 = 92 no máximo) e **não podem substituir a principal** em caso algum.

## 5. Janela e custos

- **Medida:** **2020-01-01 a 2024-12-31**, a mesma janela do D4, da H1 e do C1. Esses anos já foram usados por famílias anteriores; por isso a F1 entra no N acumulado. A F1 não precisa de aquecimento.
- **2025–2026:** selados (D-036).
- **Custos** (por lado, sobre o valor negociado): base 10 + 5 bps; adverso 20 + 15 bps; severo 40 + 35 bps (D-014).

## 6. Portões (todos obrigatórios, sobre a configuração principal)

"Retorno de rebalanceamento" (RR) = patrimônio final da principal ÷ patrimônio final do mix parado − 1, ambos no mesmo cenário de custo.

| # | Portão |
| --- | --- |
| 1 | Retorno total > 0 **e** Sharpe líquido > 0 com custo severo |
| 2 | RR > 0 com custo base **e** com custo severo |
| 3 | Com custo base: queda máxima ≤ 60% da queda máxima do BTC comprar-e-manter na mesma janela |
| 4 | Deflated Sharpe ≥ 0,95 com o N acumulado (≥ 89), retornos diários líquidos (custo base) |
| 5 | RR semestral (retorno da principal no semestre menos o do mix parado no mesmo semestre, custo base) positivo em ≥ 6 dos 10 semestres **e** RR positivo em cada metade: 2020-01 a 2022-12 e 2023-01 a 2024-12 |
| 6 | Vence o nulo de datas aleatórias: 1.000 sorteios com semente fixa registrada no ledger; em cada um, o mesmo número de rebalanceamentos da principal, em dias sorteados uniformemente sem reposição dentro da janela, mesma regra de execução; RR com custo base. p = fração de sorteios com RR ≥ RR da principal; exige p ≤ 0,05 |
| 7 | Na execução de 200 USDT: ordens recusadas por mínimo ≤ 5% das ordens de rebalanceamento geradas |

**PBO:** não se aplica, porque há uma única configuração principal e nenhuma escolha entre configurações. O controle de sobreajuste é feito pelo DSR com N acumulado, pelo nulo e pela proibição de trocar a principal.

**Reprovação:** falhar em qualquer portão. Não se ajusta pesos, banda, ativos, janela ou custo sobre 2020–2024 depois de ver o resultado. Uma nova versão só com hipótese nova documentada e novo pré-registro.

**O que vale se for aprovada:** RUNTIME_VALIDATED offline; candidata a ser ligada ao loop de paper trading da TB-011 e, por decisão do Owner, ao juiz 2025–2026. Nada mais.

## 7. Medir e reportar (não é portão)

- Correlação dos retornos diários líquidos da principal **e** do excesso sobre o mix parado com BTC, D4 `sma50` e H1 arquivada: na janela inteira e nos 10% piores dias do BTC. Quando houver resultado do C1, também com ele.
- Número de rebalanceamentos, giro anual e custo total pago.
- Nulo informativo de reversão: retornos diários de BTC e ETH embaralhados em conjunto (mantém volatilidade e correlação, destrói reversão), 1.000 sorteios; mostra quanto do RR vem só da mecânica de volatilidade e quanto de reversão relativa. **Não decide nada.**
- Execução com o RiskEngine D-018 ligado (seção 3).

## 8. Execução, código e reuso

1. **Código novo, só depois do merge deste documento:** `research/tb013/` com a regra de banda, o controle mensal, o mix parado, o nulo de datas e o nulo informativo. Reuso: leitura 1d e custódia do P4/H1 (TB-006-F, `research/tb012/`), corretora simulada TB-011-C, ledger TB-011-B, DSR e custos do TB-006-B, D4 do TB-010-F.
2. **Testes sintéticos antes de dados reais:** banda dispara só fora de [0,25; 0,41667]; rebalanceamento leva os três a 1/3 antes dos custos; execução na abertura de t+1, nunca no fechamento de t; sem rebalanceamento o resultado iguala o mix parado; ordem abaixo de 5 USDT recusada; preço lateral oscilante dá RR > 0 e tendência pura dá RR < 0 (sanidade do sinal do RR); nulo com mesma contagem de rebalanceamentos; reprodução do D4 arquivado.
3. **Rodada única** (máquina do Owner ou ambiente com os arquivos já coletados), sem mudança de código ou parâmetros entre o teste sintético e a rodada real; registro no ledger `docs/research/ledger/TB-RESEARCH-TRIALS.jsonl` inclusive se reprovada; resultado em `docs/validation/`.

## 9. Avisos prévios

- Em 2020–2024 o BTC subiu muito e o ETHBTC caiu por longos períodos: o cenário menos favorável para rebalancear entre os dois. É provável que o RR seja negativo; isso seria um resultado válido.
- O 1/3 em USDT reduz retorno e queda ao mesmo tempo; por isso a comparação que decide é com o mix parado (portão 2), não com o BTC.
- Com BTC e ETH muito correlacionados, a amplitude é pequena. A F1 não promete bater o BTC.
- O nulo de datas aleatórias (portão 6) testa se o **momento** escolhido pela banda importa. Se o prêmio vier só da mecânica de rebalancear, datas aleatórias também o capturam e o portão 6 reprova. Isso foi aceito com a seção 6 do TB-RES-005 e não muda depois.
