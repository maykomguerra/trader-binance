# TB-010-F — Pré-registro D4: gestor de exposição BTC/ETH/caixa

**Estado: DOCUMENTED, fixado pelo agente em 2026-12-06 sob a D-024, ANTES de rodar o D4 em dados reais.** Família prevista no [plano TB-010](TB-010-AI-DISCOVERY-PROGRAM.md) desde a D-025. Não autoriza conexão, credenciais, ordens nem capital. 2025 e 2026 continuam selados.

## 1. Hipótese

D1, D1b e D2 tentaram escolher moedas e bater o BTC; nenhuma passou ([D-028](../DECISIONS.md), D-030, D-032). O D4 tem outro objetivo: uma **rede de segurança**. Ficar em BTC (ou BTC + ETH) só enquanto o preço estiver acima da média móvel, e ir para caixa abaixo dela, corta a maior parte das quedas longas (2018, 2022) e mantém boa parte da alta.

Hipótese nula aceita como resultado válido: nenhuma configuração passa. Então o filtro de tendência fica registrado como não comprovado nesta amostra, e o programa fecha as quatro famílias sem finalista.

## 2. Regra (sem nada ajustado aos dados)

- **Decisão diária às 00:00 UTC**, com o último fechamento horário antes desse instante; execução ao mesmo preço (`IDEALIZED_NEXT_OPEN_FILLS`).
- **Filtro de tendência por ativo:** comprado só se o preço de hoje estiver acima da média simples dos últimos `n` preços diários (incluindo hoje).
- **Meta de volatilidade opcional:** exposição do ativo = mín(1; 50% ÷ volatilidade anualizada dos últimos 30 retornos diários já encerrados).
- **Carteira:** cada ativo é uma fatia de 1/A do capital; o resto fica em caixa (rende zero).
- **Rebalanceamento:** uma fatia só muda quando o alvo se afasta 5 pontos percentuais ou mais, ou quando o alvo é zero (saída completa).
- **Custos:** 10 + 5 bps por lado; estresses de 20 + 15 e 40 + 35.
- **Período:** 2019 é aquecimento das médias; a medida vai de **2020-01-01 a 2024-12-31**. Só BTCUSDT e ETHUSDT do mesmo conjunto coletado (TB-010-A).

## 3. Grade (12 configurações)

`ativos ∈ {BTC, BTC + ETH}` × `média ∈ {50, 100, 200 dias}` × `meta de volatilidade ∈ {desligada, 50%}`. Ledger antes: N = 61. **Com esta grade: N = 73.** Família `tb010_d4_exposure`.

## 4. Portões (os 7 do plano, com o portão 2 próprio do D4)

1. Retorno total positivo com custo base e com custo adverso.
2. **Queda máxima ≤ 60% da queda máxima do BTC comprar-e-manter e retorno total ≥ 50% do retorno do BTC** (seção 5 do plano).
3. Deflated Sharpe ≥ 0,95 com N = 73 (retornos diários).
4. PBO < 0,25 entre as 12 configurações (retornos semanais, 16 blocos).
5. Vence o nulo aleatório: o mesmo caminho de exposição deslocado no tempo por um sorteio circular (1.000 sorteios, deslocamento de 30 dias até o tamanho da amostra menos 30), comparado antes dos custos; p < 0,05.
6. a) Pelo menos 100 operações (cada mudança de fatia conta uma). b) Em anos de queda do BTC, nunca pior que o BTC.
7. A mesma regra no ativo que não é o principal (ETH para a versão só BTC; a fatia mais fraca para BTC + ETH) tem retorno positivo.

**Aviso prévio:** médias lentas trocam pouco; é provável que o portão 6a reprove as médias de 200 dias. Ele fica como está, porque poucas decisões independentes não sustentam uma conclusão estatística.

## 5. Execução

`research/run_tb010_d4.py` (código em `research/tb010/exposure.py`, 4 testes sintéticos de causalidade, filtro, rebalanceamento e queda). Roda na máquina do Owner, sem mudança de código ou parâmetros; relatório em `docs/research/data/TB-010-F-D4-report.json`.

## 6. Limites

`ASSUMED_AT_TIMESTAMP_NOT_OBSERVED`, `IDEALIZED_NEXT_OPEN_FILLS`, `TRADE_PRICE_NOT_BID_ASK`, `DECLARED_COSTS_NOT_MEASURED`, `NO_MIN_NOTIONAL_CHECK_YET`, `TWO_ASSETS_ONLY`, `NOT_A_PROFITABILITY_CLAIM`, `NO_TRADING_AUTHORIZATION`.
