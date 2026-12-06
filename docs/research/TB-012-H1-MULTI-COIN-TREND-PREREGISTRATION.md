# TB-012-H1 — Pré-registro: tendência temporal multi-moeda em conjunto, com volatilidade-alvo e caixa

**Data:** 2026-12-06 · **Estado:** DOCUMENTED (pré-registro). As regras abaixo valem a partir do merge deste documento, **antes** de qualquer código da família ou de qualquer dado olhado para ela. **Não executado.**
**Origem:** [TB-RES-004](TB-RES-004-MULTI-STRATEGY-EVIDENCE-STUDY.md), seção 6; aprovação técnica do Owner em 2026-12-06 (H1 como próxima hipótese, sinal diário no fechamento UTC, execução simulada na abertura seguinte, risco intradiário, execução só depois da TB-011-C).
**Base:** `trader-binance/develop@00cd88b`. N vigente: 85 (D-039, C1 reservado).

## 0. O que este documento não autoriza

- Não executa a H1. A execução só começa depois de a **TB-011-C** (corretora simulada) estar concluída.
- Não abre o juiz 2025–2026 (D-036). Se a H1 passar em todos os portões, levar a configuração congelada ao juiz é **decisão separada do Owner**, ainda não tomada.
- Sem Binance autenticada, credenciais, ordens, derivativos ou capital real. Só arquivos públicos já coletados (D-012).
- Um resultado aprovado aqui é RUNTIME_VALIDATED offline, nunca OPERATIONALLY_AUTHORIZED.

## 1. Hipótese

Uma carteira long-only de Spot que, em cada uma das ~20 moedas mais líquidas, só fica exposta quando há tendência em vários horizontes e escala a exposição pela volatilidade, deixando o resto em USDT, tem **queda máxima bem menor que a do BTC com retorno líquido aceitável**, e é **melhor que o filtro D4** de 1–2 moedas (não apenas uma repetição da mesma proteção).

**Justificativa econômica:** subreação seguida de sobrerreação dos investidores (Moskowitz, Ooi e Pedersen, 2012; Han, Kang e Ryu atribuem o momentum temporal em cripto à sobrerreação). A vantagem documentada vem de ficar em caixa nas quedas.
**Evidência externa:** Moskowitz et al. (JFE 2012); Zarattini, Pagani e Barbon, "Catching Crypto Trends" (Concretum, 2025); Han, Kang e Ryu (working paper, dados até 2023); técnica de escala por volatilidade de Yang (FRL 2025). Força e limites de cada uma: TB-RES-004, seção 2.
**O que é novo em relação ao já testado:** P1 e D4 usaram 1–2 ativos e **escolheram** um horizonte (PBO alto); P4, D1 e D1b eram transversais (escolher a mais forte). Aqui há 20 moedas, 9 horizontes combinados sem escolha e decisão por moeda de ficar ou não exposta.

## 2. Dados

- **Fonte:** klines Spot **1d** do arquivo público `data.binance.vision`, os mesmos arquivos do P4 (2017-08 a 2024-12, 470 pares `*USDT` com deslistados), com `.CHECKSUM` e recibo de custódia. Nenhum arquivo de 2025 ou 2026 é lido.
- **Exclusões:** as mesmas do pré-registro P4 (stablecoins, fiduciárias, lastreados em ouro, tokens alavancados), com a mesma regra de **épocas de listagem** (buraco ≥ 7 dias encerra a época; nada atravessa épocas). Nenhuma moeda é excluída por ter caído ou sido deslistada depois.
- **Volume:** *quote asset volume* (USDT) do candle diário.
- **Correções do laboratório:** valem as da D-035/D-038 (buracos de velas, elegibilidade causal, `available_ms`).

## 3. Regras (configuração principal, única)

Todas as datas em UTC. "Dia t" = candle diário que fecha às 00:00 de t+1.

| Item | Regra |
| --- | --- |
| **Universo** | No último dia de cada mês: pares elegíveis com ≥ 365 dias na época atual; ordenar pelo volume mediano diário em USDT dos 30 dias anteriores; os **20** primeiros formam o universo do mês seguinte. Uma moeda que sai do universo vai a peso zero no rebalanceamento seguinte. Moeda deslistada no meio do mês é vendida ao último preço disponível com custo adverso. |
| **Sinal por horizonte** | Para cada L ∈ {5, 10, 20, 30, 60, 90, 150, 250, 360} dias: canal Donchian de L sobre fechamentos **anteriores** ao dia t (sem incluir t). Entrada quando o fechamento de t > máxima do canal. Enquanto comprado, stop móvel = máx(stop anterior, meio do canal de t); saída quando o fechamento de t < stop. O stop nunca desce. |
| **Sinal da moeda** | s_i(t) = fração dos 9 horizontes em estado comprado (0, 1/9, …, 1). Nenhum horizonte é escolhido ou ponderado de outro jeito. |
| **Volatilidade** | σ_i(t) = desvio-padrão dos retornos logarítmicos diários dos 90 dias até t, anualizado por √365. Moeda com menos de 90 retornos válidos na época: peso zero. |
| **Peso-alvo** | w_i(t) = s_i(t) × min(1, σ\* / σ_i(t)) / 20, com **σ\* = META_VOL** (seção 3.1). Se Σ w_i > 1, todos são reduzidos na mesma proporção (Spot, sem alavancagem). Caixa = 1 − Σ w_i, em USDT. |
| **Rebalanceamento** | Diário. Uma moeda só é negociada se o novo alvo mudar o sinal de zero para positivo ou de positivo para zero, ou se diferir do peso atual em mais de 20% relativos. |
| **Execução simulada** | Decisão com dados até o fechamento de t; ordem a mercado no preço de **abertura do candle de t+1**, mais o custo do cenário. Toda ordem passa pelo RiskEngine (D-018) e pelos filtros declarados da Binance da TB-011-C (mínimo de ordem, passo de quantidade); o RiskEngine só reduz ou recusa. Recusas são contadas e reportadas. |
| **Capital** | 10.000 USDT virtuais (D-037), com uma execução de verificação em 200 USDT que reporta recusas por mínimo e o efeito do arredondamento. A de 200 USDT não decide aprovação. |

### 3.1 Meta de volatilidade

`META_VOL` é fixada em **um único valor** neste pré-registro antes do merge: **50% ao ano** (valor já usado no D4, D-033), salvo decisão diferente do Owner registrada aqui antes do merge. O artigo da Concretum usa 25% com peso por ativo até 200% (alavancagem); sem alavancagem, 25% deixaria a carteira perto de 15–30% exposta mesmo com tendência plena, o que reprovaria por construção a parte de retorno do portão 2. A escolha é feita **sem** ter visto qualquer resultado da H1 e não pode ser mudada depois.

### 3.2 Controle de risco intradiário

O sinal é diário. Stop intradiário e kill switch pertencem ao loop de paper trading (TB-011-D) e **não fazem parte da hipótese medida aqui**: com dados diários não há como simulá-los sem inventar preços. Qualquer stop intradiário testado depois é uma variante nova, com pré-registro próprio e contada no N.

## 4. Configurações, benchmarks e N

| Papel | Configuração | Conta no N |
| --- | --- | --- |
| **Principal** | Seção 3, universo de 20 | Sim |
| **Controle** | A mesma regra só em BTCUSDT (peso = s × min(1, σ\*/σ), sem divisão por 20) | Sim |
| Benchmark | BTC comprar-e-manter | Não |
| Benchmark | Pesos iguais nas 20 do universo, comprar-e-manter, rebalanceamento mensal | Não |
| Benchmark | D4 "BTC+ETH, média 50, vol 50%" reproduzido no mesmo avaliador e janela | Não (já contado) |

**N:** 85 → **87**. Se outra família rodar antes, o DSR usa o N acumulado no momento da execução, nunca menos de 87. Sensibilidades (15 e 30 moedas; σ\* de 25% e 75%; sem limiar de 20%) são reportadas em seção separada, contam no N (+5 = 92 no máximo) e **não podem substituir a principal** em caso algum.

## 5. Janela e custos

- **Aquecimento:** dados desde 2017-08; o primeiro universo exige 365 dias de época, e o Donchian de 360 dias exige 360 fechamentos anteriores.
- **Medida:** **2020-01-01 a 2024-12-31**, a mesma janela do D4 e do C1. Todos esses anos já foram usados por famílias anteriores; por isso a H1 entra no N acumulado.
- **2025–2026:** selados (D-036).
- **Custos** (por lado, sobre o valor negociado): base 10 + 5 bps; adverso 20 + 15 bps; severo 40 + 35 bps (D-014).

## 6. Portões (todos obrigatórios, sobre a configuração principal)

| # | Portão |
| --- | --- |
| 1 | Retorno total > 0 com custo base, adverso **e** severo; Sharpe líquido > 0 com custo severo |
| 2 | Com custo base: queda máxima ≤ 60% da queda máxima do BTC comprar-e-manter **e** retorno total ≥ 50% do retorno do BTC na mesma janela (mesmo portão 2 do D4) |
| 3 | Deflated Sharpe ≥ 0,95 com o N acumulado (≥ 87), retornos diários |
| 4 | Vence o nulo: o caminho diário de pesos-alvo de todas as moedas é deslocado no tempo por um mesmo sorteio circular (1.000 sorteios, deslocamento entre 30 dias e o tamanho da amostra menos 30), comparado antes dos custos; p < 0,05 |
| 5 | Retorno líquido positivo em ≥ 6 dos 10 semestres da janela |
| 6 | Nenhuma moeda responde por mais de 30% do lucro líquido total; e, em anos de queda do BTC, o retorno nunca é pior que o do BTC |
| 7 | **Melhor que o D4 de referência**: queda máxima menor **e** Sharpe líquido maior que os do D4 "BTC+ETH, média 50, vol 50%" no mesmo avaliador. Se o D4 reproduzido diferir do arquivado (Sharpe 1,49, queda 49%) em mais de 0,05 de Sharpe ou 2 pontos de queda, a execução para e a divergência é investigada antes de qualquer veredito |
| 8 | Pelo menos 100 operações na janela (cada compra ou venda conta uma) |

**PBO:** não se aplica, porque há uma única configuração principal e nenhuma escolha entre configurações. O controle de sobreajuste é feito pelo DSR com N acumulado, pelo nulo e pela proibição de trocar a principal.

**Reprovação:** falhar em qualquer portão. Não se ajusta horizonte, σ\*, universo, limiar, janela ou custo sobre 2020–2024 depois de ver o resultado. Uma nova versão só com hipótese nova documentada e novo pré-registro.

**O que vale se for aprovada:** RUNTIME_VALIDATED offline; candidata a ser ligada ao loop de paper trading da TB-011 e, por decisão do Owner, ao juiz 2025–2026. Nada mais.

## 7. Correlação a reportar (não é portão)

Correlação dos retornos diários líquidos da principal com BTC comprar-e-manter, D4 de referência e, quando houver resultado, o C1 (TB-RES-003): na janela inteira e nos 10% piores dias do BTC. Serve para a futura carteira multiestratégia (TB-RES-004, seção 4).

## 8. Execução, código e reuso

1. **Pré-requisito:** TB-011-C concluída (corretora simulada com filtros declarados).
2. **Código novo, só depois do merge deste documento:** sinal Donchian em conjunto com stop móvel, seletor mensal de universo e o deslocamento do nulo. Reuso: coletor e leitura 1d do P4 (TB-006-F), avaliador de carteira com caixa e RiskEngine (TB-011-A), ledger (TB-011-B), DSR e custos do TB-006-B, D4 do TB-010-F.
3. **Testes sintéticos antes de dados reais:** causalidade do canal (fechamento de t fora do canal de t), stop que nunca desce, sinal entre 0 e 1, soma dos pesos ≤ 1, universo sem olhar o futuro, deslistagem no meio do mês, nulo com deslocamento comum, reprodução do D4.
4. **Rodada única** na máquina do Owner, sem mudança de código ou parâmetros entre o teste sintético e a rodada real; registro no ledger `docs/research/ledger/TB-RESEARCH-TRIALS.jsonl` inclusive se reprovada; resultado em `docs/validation/`.

## 9. Avisos prévios

- As 20 moedas líquidas andam muito junto com o BTC; diversificar nomes pode não diversificar o risco. O portão 7 existe para impedir que uma versão mais complexa do D4 passe sem ganho real.
- 2020–2021 foi uma alta excepcional; a parte de retorno do portão 2 é exigente para uma carteira que passa parte do tempo em caixa. Ele fica como está.
- A Concretum reporta resultados sem teste fora da amostra e com preços agregados; não esperamos reproduzir os números dela.
