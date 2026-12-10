# TB-006-B — Famílias P1, dimensionamento por patrimônio e métricas anti-overfitting

**Estado: IMPLEMENTADO + TESTADO com dados sintéticos.** Nenhum dado real de mercado foi usado nesta entrega. Não é validação de estratégia nem autorização operacional.

**Baseline:** TB-006-A (PR #19). **Decisão:** D-014.

## O que entra

| Arquivo | Conteúdo |
| --- | --- |
| `strategy_plugin.py` | `EquityFractionSizing`: exposição 1 = todo o patrimônio marcado no fechamento, arredondado ao passo de lote (0,00001), com folga de preço de 200 bps e banda de rebalanceio de 5%. O rastreador causal replica a aritmética do simulador TB-005-B e é conferido contra ele no fim de cada execução |
| `strategy_families.py` | `TimeSeriesMomentum`, `DonchianBreakout`, `LongTrendFilter`, `VolatilityTarget` (camada sobre qualquer regra binária) |
| `strategy_library.py` | 9 variantes P1 pré-registradas (abaixo); EMA/SMA continua `ARCHIVED` |
| `overfitting.py` | Sharpe, PSR, Deflated Sharpe (N = variantes já testadas no ledger + novas) e PBO por CSCV |
| `variant_study.py` | Estudo de variantes com parâmetros fixos sobre segmentos OOS contíguos, aquecimento só leitura, estresse de custos e portões 3, 4, 5, 6 e 8 |
| `library_research.py` | Pipeline completo sobre bundle coletado: custódia → admissão → estudo → JSON. Também calcula os portões 1, 2, 7 (regimes) e 9 (vizinhos), **recusa dados de 2025** (selado) e grava cada variante no ledger |
| `examples/research_strategy_library.py` | CLI para rodar no Windows |

### Variantes pré-registradas (barras diárias)

| Família | Variantes | Fonte |
| --- | --- | --- |
| `tsmom` | 30, 90, 180 dias | Moskowitz, Ooi e Pedersen (2012); Liu e Tsyvinski (2021) |
| `donchian` | 20/10 e 55/20 (Sistemas 1 e 2 das Tartarugas, sem stop ATR) | Faith (2007); Covel |
| `trend_filter` | SMA 100 e SMA 200 | Brock, Lakonishok e LeBaron (1992); Faber (2007) |
| `vol_target` | TSMOM 90 e SMA 200 com alvo de 40% a.a., vol de 30 dias | Moreira e Muir (2017); Harvey et al. (2018) |

Com as 3 EMA/SMA arquivadas, **N = 12** para o Deflated Sharpe na primeira rodada real.

### Plano do estudo real (fixo antes de ver dados)

O aquecimento é de 365 barras, só leitura. Em seguida vêm segmentos de 90 barras, cada um com 200 USDT virtuais. As barras mais antigas que sobram são descartadas para fechar o número exato de segmentos. Custos base: 10 bps de taxa e 5 bps de slippage. Estresses: 20+15 bps (adverso) e 40+35 bps (severo). O benchmark é o buy-and-hold 100% investido. O PBO usa 16 blocos.

| Portão D-014 | Como é avaliado |
| --- | --- |
| 1 Dados antes de 2025 | Entrada que chega a 2025-01-01 é recusada |
| 2 Fora da amostra | Parâmetros fixos; todo segmento é OOS |
| 3 Custos | Soma líquida > 0 e soma no estresse adverso > 0 |
| 4 Buy-and-hold | Sharpe por barra maior que o do buy-and-hold 100% |
| 5 Múltiplos testes | Deflated Sharpe ≥ 0,95 |
| 6 Overfitting | PBO < 0,25 entre as variantes do estudo |
| 7 Regimes | Soma positiva em pelo menos 2 de 3: alta (2020–21), baixa (2022), lateral (2019, 2023); usa o ano do meio do segmento |
| 8 Concentração | ≥ 30 fills fora da amostra (a parte "sem as 10% melhores operações" fica `NOT_EVALUATED`) |
| 9 Vizinhança | Todas as variantes da mesma família positivas |
| 10 Holdout 2025 | `NOT_EVALUATED` até a abertura única de 2025 |

Uma variante com qualquer `FAIL` fica `REJECTED`; sem `FAIL` fica `PENDING_SEALED_HOLDOUT`. Nenhum dos dois estados autoriza operar.

## Testes

297/297 locais (+19): regras de cada família, dimensionamento (investimento quase total, meia exposição, gap acima da folga rejeitado e não redimensionado, saída zera posição), PSR = 0,5 para média zero, DSR cai com mais tentativas, PBO alto para ruído e baixo para habilidade persistente, estudo positivo em tendência conhecida, DSR reprova ruído puro, ledger aumenta N, lacuna bloqueia tudo, bundle diário gerado de ponta a ponta e recusa de 2025.

## Limites

- Estatísticas (Sharpe, PSR, DSR, PBO) em ponto flutuante sobre retornos que vêm do simulador Decimal. Dinheiro continua em Decimal.
- Segmentos reiniciam o caixa; a soma não é carteira composta.
- Donchian sem stop por ATR (o canal de saída faz esse papel); fills idealizados na próxima abertura.
- Momentum entre ativos (P3) e reversão à média (P2) ainda não implementados.

## Próximo passo único

TB-006-C: no Windows, coletar BTCUSDT e ETHUSDT 1d de 2018-01 a 2024-12 e rodar `examples/research_strategy_library.py` para cada par. Registrar o resultado, positivo ou negativo, e fazer commit do ledger atualizado.
