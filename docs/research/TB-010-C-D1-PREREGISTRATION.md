# TB-010-C — Pré-registro D1: previsão transversal com regressão ridge

**Estado: DOCUMENTED, fixado pelo agente em 2026-12-06 sob a D-024, ANTES de qualquer resultado com dados reais.** Nenhum preço real foi lido para escrever este documento: os testes e a checagem de fumaça usaram só painéis sintéticos. Não autoriza conexão, credenciais, ordens nem capital. 2025 e 2026 continuam selados.

**Base:** plano [TB-010](TB-010-AI-DISCOVERY-PROGRAM.md) (D-025), dados TB-010-A, código `research/tb010/` e `research/run_tb010_d1.py`.

## 1. Hipótese

Entre as 30 moedas Spot USDT mais líquidas em cada momento, um modelo linear simples sobre indicadores de preço, volatilidade, volume, **fluxo comprador agressor** e **funding** prevê qual moeda vai render mais que as outras nas próximas `h` horas. Comprar as K de maior previsão rende mais que comprar K ao acaso e, depois dos custos, mais que segurar BTC.

Hipótese nula aceita como resultado válido: nenhuma variante passa nos portões. Nesse caso, a família D1 linear é arquivada e o próximo passo é a família D2 (regras geradas) ou modelos não lineares, com o N somado.

## 2. Fixo antes dos dados

| Item | Valor |
| --- | --- |
| Período | 2019-01-01 a 2024-12-31 (1h). Primeiro ano só treino; teste de 2020 a 2024 |
| Universo por decisão | ≥ 90% das últimas 720 h presentes; top 30 por volume em USDT das últimas 720 h; preço de entrada existente |
| Indicadores por moeda (posição relativa entre as elegíveis, de −0,5 a 0,5) | retorno 1/4/24/72/168 h; volatilidade 24/168 h e razão; volume 24 h × 720 h; fração compradora agressora 24/168 h; último funding e média de 7 dias; distância à máxima de 168 h |
| Indicadores de mercado (valor bruto) | retorno do BTC 24/168 h; volatilidade do BTC 168 h; hora do dia (seno e cosseno) |
| Alvo | retorno log da abertura de t+1 à abertura de t+1+h, menos a média das elegíveis |
| Modelo | ridge, α = 10, sem ajuste |
| Walk-forward | retreino a cada 90 dias com tudo o que veio antes; purga = h + 1 h; embargo 24 h |
| Carteira | só compra, pesos iguais nas K maiores previsões, rebalanceada a cada h horas; caixa se houver menos de K elegíveis |
| Saída sem preço | fechamento de t+h; se também faltar (parada ou deslistagem), último fechamento − 2% |
| Custos | 10 + 5 bps por lado sobre o giro; estresses 20 + 15 e 40 + 35 bps |
| Capital | resultados em retorno percentual; valem para 10.000 e para 200 USDT, exceto o mínimo por ordem, conferido antes de qualquer finalista |

## 3. Grade (12 variantes)

`h ∈ {4, 24, 168}` × `K ∈ {3, 5}` × `filtro BTC ∈ {desligado, ligado}` (ligado: só investe quando o retorno do BTC em 168 h é positivo). Ledger antes: N = 40. **Com esta grade: N = 52.**

## 4. Portões (todos precisam passar)

1. Retorno total positivo com custo base e com estresse adverso.
2. Sharpe anualizado acima do comprar-e-manter BTC no mesmo período.
3. Deflated Sharpe ≥ 0,95 com o N total.
4. PBO < 0,25 entre as 12 variantes (retornos semanais, 16 blocos).
5. Vence o nulo aleatório: K moedas sorteadas entre as mesmas elegíveis, 1.000 sorteios, comparação antes dos custos, p < 0,05.
6. ≥ 100 rebalanceamentos com compra; nos anos em que o BTC caiu, perda menor ou igual à do BTC.
7. Retorno total positivo sem a moeda que mais contribuiu.

Quem passar vira **candidato a finalista** (`PASSED_GATES` no ledger), não estratégia aprovada. No máximo 3 finalistas de todo o programa vão ao juiz 2025–2026, que só o Owner abre.

## 5. Limites

`ASSUMED_AT_TIMESTAMP_NOT_OBSERVED`, `IDEALIZED_NEXT_OPEN_FILLS`, `DECLARED_COSTS_NOT_MEASURED`, `NO_MIN_NOTIONAL_CHECK_YET`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
