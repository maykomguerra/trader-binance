# TB-010 — Programa de descoberta por IA com juiz único 2025–2026

**Estado: DOCUMENTED. Escolhido pelo Owner em 2026-12-06** (cartão de decisão no tópico do projeto: "Descoberta por IA + juiz 2025"), com autonomia delegada ao agente para mudar a governança da pesquisa offline e o capital virtual dos testes (D-024, D-025). Nenhum preço real foi lido para escrever este documento. Não autoriza conexão autenticada, credenciais, ordens nem capital real.

## 1. Por que mudar

P1–P4 (N = 28) foram rejeitadas: regras públicas de tendência, reversão, livros e momentum de carteira não bateram o comprar-e-manter depois de corrigir por múltiplas tentativas. A única evidência repetida é que filtros de tendência **reduzem risco** (Sharpe maior, retorno menor). Testar mais regras de livro, uma família por vez, tem chance baixa e custa semanas por família.

A IA pode procurar num espaço muito maior (milhares de regras e modelos, dados que ainda não usamos). O risco disso é óbvio: com busca ampla, alguma regra sempre parece ótima por acaso. Este programa troca **liberdade de busca** por **um juiz que a busca não consegue enganar**.

## 2. Princípios

1. **Busca livre, juiz fixo.** Dentro de 2019–2024 o agente pode testar o que quiser: regras geradas por programação genética, modelos de machine learning, combinações, a confluência P5. Tudo é contado no ledger e entra no N do Deflated Sharpe.
2. **Juiz único:** os dados de **2025-01-01 a 2026-11-30** continuam selados. São abertos **uma vez**, para no máximo **3 finalistas** congelados por SHA-256 antes da abertura. Nenhum ajuste depois. Se nenhum passar, o resultado é negativo e fica registrado.
3. **Orçamento de tentativas declarado:** no máximo **N = 600** configurações no total do programa (hoje 28 + P5 48 + controles). Passar disso exige novo registro.
4. **Ponto-no-tempo sempre:** todo dado usado numa decisão precisa existir antes do fechamento da barra que decide. Testes automáticos de vazamento obrigatórios em cada feature.
5. **Custos realistas:** 10+5 bps base, estresses 20+15 e 40+35 bps; intradiário paga o mesmo custo por operação.

## 3. Dados

| Fonte | Conteúdo | Uso | Estado |
| --- | --- | --- | --- |
| Spot klines 1d (já coletado) | 470 pares USDT com deslistados, 2019–2024 | universo e features diárias | coletado (TB-006-F) |
| Spot klines 1h | ~50 pares mais líquidos ponto-no-tempo, 2019–2024 | features e alvos intradiários | a coletar |
| Volume comprador agressor (`taker_buy_base_volume`, já nas klines) | fluxo de compra × venda | feature nova, nunca usada | disponível |
| Funding rate dos futuros USD-M | sentimento e alavancagem do mercado | **só como informação**; não opera futuros (D-001 continua) | confirmar disponibilidade na coleta |
| Métricas dos futuros (open interest, razão long/short) | posicionamento | só como informação | confirmar período disponível na coleta |
| Calendário (hora, dia da semana) | sazonalidade | feature | derivado |

Todos os arquivos vêm do `data.binance.vision`, anônimos, pela exceção da D-012 ampliada para os prefixos de futuros (só leitura de arquivos públicos). Nenhum dado de 2025 ou 2026 é baixado antes da abertura do juiz.

## 4. Famílias de busca

| ID | Família | O que a IA faz | Contagem no N |
| --- | --- | --- | --- |
| D1 | **Modelos de previsão** | prever o retorno de 1 dia e de 4 h (transversal: ranking entre moedas; temporal: cada moeda contra o caixa) com regressão regularizada e gradient boosting; walk-forward com purga e embargo (López de Prado) | cada combinação de modelo + alvo + conjunto de features + hiperparâmetros |
| D2 | **Regras geradas** | programação genética de regras legíveis (indicadores, limiares, operadores), com penalidade de complexidade e validação interna | cada regra avaliada na validação interna |
| D3 | **Confluência P5** | conforme o pré-registro TB-009-D, sem mudança. **Arquivada (D-026):** falhou nos portões 1–3 ([TB-009-E](../validation/TB-009-E-P5-SETUP-AND-REGIME-GATES-RESULT.md)); a grade de 48 não roda | 12 usadas (N = 40) |
| D4 | **Gestor de exposição** | alocação BTC/ETH/caixa com objetivo de **reduzir drawdown** mantendo parte do retorno (rede de segurança) | cada configuração |

Ordem: D1 primeiro (maior chance e usa dados novos), depois D2, D3 e D4. Podem andar em paralelo quando não disputarem o mesmo tempo de máquina.

## 5. Seleção dos finalistas (dentro de 2019–2024)

Um candidato só vira finalista se, na validação walk-forward de 2019–2024:

1. soma positiva com custo base **e** com estresse adverso;
2. Sharpe acima do comprar-e-manter BTC **ou** (para D4) drawdown máximo ≤ 60% do BTC com retorno ≥ 50% do BTC;
3. Deflated Sharpe ≥ 0,95 com o N total do programa no momento;
4. PBO < 0,25 dentro da família;
5. vence o nulo aleatório com a mesma exposição (p < 0,05, 1.000 sorteios);
6. ≥ 100 operações e nenhum regime (alta, baixa, lateral) com perda maior que o do comprar-e-manter;
7. resultado não depende de uma moeda só (lucro sem a melhor moeda continua positivo).

## 6. Juiz 2025–2026

Para cada finalista congelado: rodar uma vez sobre 2025-01-01 a 2026-11-30, com 10.000 USDT e com 200 USDT virtuais.

**Passa** se: retorno líquido positivo com estresse adverso; Sharpe ≥ 0,5 e ≥ metade do Sharpe da validação; drawdown máximo dentro do limite do motor de risco; vence o nulo aleatório do mesmo período. Os números de todos os finalistas são publicados, passem ou não.

Passar no juiz **não** autoriza operar. Permite propor ao Owner paper trading na Testnet/Demo (TB-008), que continua exigindo mandato específico.

## 7. Fatias

| Fatia | Entrega | Aceite |
| --- | --- | --- |
| TB-010-A | Coleta 1h e dados públicos de futuros (funding, métricas) até 2024-12-31; feature store ponto-no-tempo | checksums conferidos; testes de vazamento; nenhum arquivo ≥ 2025 |
| TB-010-B | Avaliador vetorizado de pesquisa (`research/`, fora de `src/`) com walk-forward purgado, custos, DSR/PBO, nulo aleatório e ledger; conferência cruzada com o replay `Decimal` | mesmo resultado do replay em casos conhecidos (P1/P4) dentro de tolerância |
| TB-010-C | D1 modelos de previsão | relatório + ledger |
| TB-010-D | D2 regras geradas; D3 P5; D4 gestor de exposição | relatório + ledger |
| TB-010-E | Congelamento dos finalistas e abertura do juiz | SHA dos finalistas registrado antes da coleta de 2025–2026 |

## 8. Limites

- Machine learning e busca ampla **aumentam** o risco de overfitting; o N e o juiz existem por isso.
- Mesmo um finalista aprovado tem amostra curta (23 meses) no juiz. Aprovação no juiz é evidência, não garantia.
- Com 200 USDT, o retorno absoluto será pequeno; o valor é validar o sistema para escalar depois, com decisão do Owner.
- `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
