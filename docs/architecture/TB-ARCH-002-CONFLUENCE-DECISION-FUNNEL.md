# TB-ARCH-002 — Funil de decisão por confluência ("decidir como um trader completo")

**Estado: DOCUMENTED (proposta de arquitetura).** Nenhum código implementado por este documento. Não é autorização de implementação fora das fatias aprovadas, nem autorização operacional. Sem SDK, chaves, conta ou ordens.

**Origem:** pedido do Architecture Owner em 2026-12-06: a plataforma não deve aplicar uma estratégia única; deve estudar regime, preço, indicadores (tendência, topos e fundos, Fibonacci), notícias e sentimento, e **só operar quando houver confluência e boa oportunidade**, com meta e stop do dia, aceitando dias sem operação.

**Base verificada:** `develop` @ `d7a384d`. Frente única atual continua **TB-006-F (P4)**; este documento não a substitui (ver seção 8).

---

## 1. Princípio: não existe receita de bolo, existe processo

Não há combinação de indicadores que produza "operações certas". O que existe é **expectativa positiva** (ganhar mais do que perde, depois dos custos, ao longo de muitas operações), e ela só pode ser afirmada depois de medida fora da amostra. O histórico do próprio projeto mostra isso: EMA/SMA, P1, P2 e P3 foram rejeitadas (D-013, D-015, D-019), algumas antes mesmo dos custos.

A visão do Owner é tecnicamente correta em dois pontos que este documento transforma em arquitetura:

1. **Decidir é um funil, não um gatilho.** Cada camada pode vetar; "não operar" é a saída padrão.
2. **Cada elemento precisa de definição objetiva e de prova isolada** antes de entrar na combinação. Um elemento que só "parece funcionar" no gráfico entra como hipótese, não como regra.

### 1.1 Papel do Owner e autonomia da plataforma

Resposta do Owner em 2026-12-06: **o Owner não escolhe estratégia, componente nem tempo gráfico.** Ele informa apenas a **meta do dia (x%)** e o **stop do dia (y%)**; a plataforma pesquisa, estuda, compara e seleciona o que usar.

Como isso se encaixa nas regras do projeto:

- **Autônoma na pesquisa e na seleção.** Os agentes da plataforma propõem componentes, pré-registram, rodam os estudos, contam tudo no ledger e escolhem pelos portões objetivos (seção 4). Não é preciso o Owner aprovar cada componente; é preciso que cada um esteja pré-registrado antes dos dados.
- **Não autônoma na promoção.** Nenhuma estratégia vai para produção automaticamente. Passar nos portões leva no máximo a paper trading/Testnet; **ordem real só com autorização expressa do Architecture Owner** (D-003).
- **"Usar tudo o que a Binance oferece"** significa usar todos os dados públicos e tipos de ordem Spot úteis (limite, mercado, stop-limit, OCO) quando houver mandato de integração. Margem, futuros e alavancagem continuam fora (D-001); mudar isso é decisão do Owner, não da plataforma.
- **Stop e risco por operação ficam provisórios.** O Owner decidirá os valores depois de muito tempo de operação simulada. Até lá, os parâmetros da D-018 (2% por operação, 6% ao mês etc.) são **padrão provisório de pesquisa e paper**, não decisão final.

O risco novo é estatístico: **confluência multiplica graus de liberdade.** Cinco indicadores com três parâmetros cada geram milhares de combinações; alguma sempre "funciona" no passado. A seção 4 define como impedir isso.

## 2. O funil

```
 Dados ponto-no-tempo (preço, volume, eventos, sentimento)
        │  FeatureValue (cada valor com available_at ≤ decided_at)
        ▼
 [C1] Regime de mercado ─────────── RegimeLabel   (tendência/lateral × calmo/volátil)
        ▼                           regime incompatível → NO_TRADE
 [C2] Setups (gatilhos candidatos) ─ SetupSignal  (por que entrar, onde está invalidado)
        ▼                           nenhum setup → NO_TRADE
 [C3] Confluência e qualidade ────── ConfluenceDecision (votos, escore, R:R esperado)
        ▼                           escore < limiar ou R:R ruim → NO_TRADE
 [C4] Contexto de notícias/eventos ─ ContextAssessment (veto ou redução, nunca gatilho)
        ▼                           veto → NO_TRADE
 [C5] Motor de risco independente ── RiskDecision (TB-007-A + limites diários)
        ▼                           recusa → NO_TRADE
 [C6] Execução (offline hoje) ────── OfflineIntent → simulador; adaptador só com mandato
        ▼
 DecisionRecord (toda avaliação, inclusive NO_TRADE, com motivo; cadeia SHA-256)
```

Regras do funil:

- **Só compra (Spot, D-001).** "Sinal de baixa" significa ficar fora ou sair, nunca vender a descoberto.
- **Camadas só restringem.** Nenhuma camada posterior pode transformar um NO_TRADE anterior em entrada. O contexto de notícias e o risco só podem vetar ou reduzir.
- **Estratégia não vê o risco** (já garantido em TB-007-A) e **não vê a meta diária**: o setup não "se esforça mais" porque o dia está ruim.
- **Todo NO_TRADE é registrado com motivo.** Um dia sem operação é um resultado auditável ("regime lateral", "sem setup", "escore 1/3", "evento FOMC", "trava diária"), não um silêncio.

## 3. Contratos entre módulos

Todos `frozen dataclass`, `Decimal` para preço/quantidade, UTC (D-004, D-005), sem rede em `src/` (D-002). Nomes são propostos; a assinatura final sai da fatia de implementação.

| Contrato | Campos essenciais | Reaproveita | Regra de causalidade |
| --- | --- | --- | --- |
| `FeatureValue` | `name`, `version`, `symbol`, `as_of`, `available_at`, `value`, `inputs_sha256` | padrão `_admit`/`IndicatorValue` de `indicators.py` | `available_at ≤ decided_at`, senão a feature não existe naquele instante |
| `RegimeLabel` | `symbol`, `as_of`, `direction ∈ {UP, DOWN, SIDEWAYS}`, `volatility ∈ {CALM, VOLATILE}`, `method_id`, `thresholds_sha256` | conceito G1 (Tharp) e G3 (DMI) de `livros/CONCEITOS-PARA-A-PLATAFORMA.md` | limiares calculados só com dados ≤ 2024 e congelados |
| `SetupSignal` | `setup_id`, `symbol`, `as_of`, `allowed_regimes`, `reference_price`, `invalidation_price`, `target_price?`, `evidence: tuple[FeatureValue]` | `StrategySpec` (o setup é um plugin; famílias existentes viram setups) | invalidação conhecida na decisão, nunca ajustada depois |
| `ConfluenceDecision` | `rule_id`, `votes: tuple[(component, -1/0/+1)]`, `score`, `threshold`, `expected_rr`, `cost_bps`, `verdict ∈ {CANDIDATE, NO_TRADE}`, `reasons` | — (novo, pequeno) | regra fixa no pré-registro |
| `ContextAssessment` | `as_of`, `events: tuple[(kind, source, published_at, ingested_at)]`, `effect ∈ {NONE, REDUCE, VETO}` | avisos de confiança D-009 | usa `max(published_at + latência, ingested_at)` |
| `DailyLimits` (na `RiskPolicy`) | `daily_loss_limit_fraction`, `daily_target_pause_fraction?`, `max_entries_per_day`, `day_boundary` | `RiskEngine`, trava mensal já existente | estado do dia calculado do patrimônio marcado no início do dia |
| `EntryRequest` / `RiskDecision` | já existem | **TB-007-A sem mudança de semântica**; só novos `RiskReason` (`DAILY_LIMIT_REACHED`, `DAILY_TARGET_PAUSE`, `DAILY_ENTRY_CAP`) | — |
| `DecisionRecord` | `decided_at`, `symbol`, `stage_reached`, `verdict`, `reasons`, hashes das entradas, `policy_sha256` | `write_audit`/`verify_audit` do motor de risco | cadeia SHA-256, append-only |
| Execução | `OfflineIntent` → simulador TB-005-B/TB-006-F | já existe | adaptador Binance só por TB-008 + mandato |

**Pesquisa:** cada estudo continua usando `variant_study`/avaliador de carteira, `overfitting.py` (PSR, DSR, PBO) e o ledger `docs/research/ledger/` (`research_ledger.py`). Nenhum avaliador novo é necessário para a primeira versão; o funil roda como um `StrategySpec` composto cujo `target_exposure` é o resultado de C1–C4, e o risco continua fora dele.

## 4. Validação de cada camada (mesma disciplina de D-014)

Regras gerais, iguais às já em uso: **pré-registro antes dos dados**, walk-forward, custos e estresse, **toda variante no ledger**, DSR com o N acumulado do ledger, PBO por CSCV, **2025 selado**.

### 4.1 O que cada camada precisa provar

| Camada | Pergunta | Teste | Aceite proposto |
| --- | --- | --- | --- |
| Features (C0) | Usa o futuro? | **Teste de truncamento**: o valor em `t` é idêntico com e sem barras posteriores a `t`; teste de repintura (pivô não muda depois de confirmado) | obrigatório no CI, por feature |
| Regime (C1) | Separa comportamentos diferentes? | Distribuição dos retornos futuros por regime em 2018–2024 (não é teste de lucro); estabilidade (troca de regime não pode ocorrer a cada barra) | diferença estável entre regimes em ≥ 2 de 3 subperíodos; duração mediana do regime ≥ 5 barras |
| Setup (C2) | O gatilho, sozinho, tem alguma vantagem? | **Estudo de evento**: retorno até alvo/invalidação/tempo após cada sinal, com custos, contra entradas aleatórias com a mesma frequência e duração (nulo por permutação) | acerto × payoff acima do nulo no percentil 90; ≥ 100 eventos; entra no ledger |
| Confluência (C3) | Combinar melhora sobre cada parte? | Mesmo walk-forward da D-014, comparado com **cada componente isolado**, com o **melhor componente isolado** e com o nulo aleatório de mesma frequência | supera o melhor componente isolado em Sharpe líquido **e** DSR ≥ 0,95 com N acumulado **e** PBO < 0,25 |
| Notícias (C4) | O veto evita perdas sem matar o lucro? | Ablação pré-registrada: funil com e sem o veto | só entra se melhora drawdown sem piorar Sharpe além do ruído; nunca adicionado depois de ver o resultado |
| Risco e limites diários (C5) | As travas funcionam como escritas? | Testes de propriedade com dados sintéticos (nunca abrir após a trava, saídas nunca bloqueadas) | **parâmetros não são otimizados no histórico**; o Owner os fixa |

### 4.2 Como limitar o overfitting da confluência

1. **Orçamento de graus de liberdade declarado no pré-registro.** Proposta: no máximo **5 componentes**, cada um com **parâmetros da literatura, sem ajuste**; no máximo **2 limiares** de combinação; grade ≤ 12 variantes **por tempo gráfico**. Tudo entra no ledger; o N do DSR é o acumulado (hoje 28 + as novas, incluindo todos os tempos gráficos testados).
2. **Regra de combinação simples e fixa**: votos iguais (`+1` a favor, `0` neutro, `−1` contra), entra se `soma ≥ k` com `k ∈ {2, 3}`. **Sem pesos estimados**, sem árvore de decisão, sem aprendizado de máquina nesta etapa. Pesos ótimos estimados no passado são a forma mais rápida de overfitting.
3. **Comparação contra cada componente isolado e contra o acaso.** Um filtro que "melhora" só porque reduz o número de operações precisa vencer entradas aleatórias com a mesma frequência.
4. **Ablação:** retirar um componente de cada vez. Se tirar não piora, o componente sai (parcimônia).
5. **Componentes já rejeitados** (D-013, D-015, D-019) só voltam como **componentes**, com hipótese escrita de por que funcionariam combinados, e contam no N.
6. **Poder estatístico:** ser seletivo reduz o número de operações. Proposta: ≥ 100 operações fora da amostra somando BTCUSDT e ETHUSDT; abaixo disso o resultado é INCONCLUSIVE, não aprovado.
7. **Tempo gráfico é hipótese testada, não escolha.** Ver 4.3.
8. **2025 continua selado** e é aberto **uma vez**, só para a configuração final pré-registrada. Os meses já fechados de 2026 ficam como segundo holdout, também selado, para confirmar o que passar em 2025.

### 4.3 Qual tempo gráfico é "o mais assertivo"

O Owner quer o tempo gráfico mais assertivo e com melhor tempo de estudo. Isso vira um teste, não uma opinião:

- **Candidatos pré-registrados:** **15m, 1h, 4h e 1d** para o gatilho; regime sempre em 1d (o contexto maior). 1m e 5m ficam fora: os custos de ida e volta (~0,2% mais slippage no Spot) são maiores que o movimento típico, e o ruído domina.
- **Mesmo funil, mesmos componentes, mesmos parâmetros em todos.** Só muda a barra do gatilho; parâmetros de janela ficam em **tempo de calendário** quando a literatura permitir (ex.: "20 dias"), para não virar uma grade escondida.
- **Custos reais por tempo gráfico:** taxa Spot e slippage proporcionais ao tamanho do candle; o estresse de custos da D-014 vale em todos. Um tempo gráfico que só ganha antes dos custos é rejeitado.
- **"Assertivo" medido por expectativa, não por taxa de acerto:** ganho médio por operação em R, líquido de custos, Sharpe e DSR. Acertar 70% com perdas grandes é pior que acertar 40% com ganhos de 3R.
- **Correção para múltiplos testes:** cada tempo gráfico multiplica o N do DSR; o vencedor também precisa ter PBO < 0,25 no conjunto de todos os tempos gráficos e vencer, no mesmo tempo gráfico, cada componente isolado e o nulo aleatório.
- **Resultado possível e aceitável:** nenhum tempo gráfico passar. Então a plataforma não opera nenhum.

## 5. Notícias e sentimento sem viés de antecipação

### 5.1 Regras ponto-no-tempo

- Todo registro externo guarda `published_at` (da fonte) e `ingested_at` (quando nós gravamos). No histórico só existe `published_at`; aplica-se **latência conservadora** (a notícia só vale a partir do **fechamento da barra seguinte**).
- **Fontes revisam o passado** (índices recalculados, matérias editadas ou apagadas). Por isso: aviso de confiança no estilo D-009 (`UNVERIFIED_HISTORICAL_REVISION`), e a evidência forte só virá da **coleta própria daqui para frente**, com hash por arquivo, que é ponto-no-tempo de verdade.
- **Não usar LLM para classificar notícias históricas em backtest.** Um modelo treinado depois de 2024 "sabe" o que aconteceu depois de cada notícia; isso é antecipação disfarçada. LLM só em coleta futura (classificação gravada no momento) ou com modelo cujo corte de treino seja anterior ao período testado.
- Notícias entram primeiro como **veto ou redução**, não como gatilho de compra.

### 5.2 Fontes gratuitas candidatas (a confirmar na fatia, termos de uso incluídos)

| Fonte | O que dá | Ponto-no-tempo | Custo |
| --- | --- | --- | --- |
| Calendário do Fed (FOMC) e do BLS (CPI, payroll) | datas de eventos macro agendados | **seguro**: publicado com meses de antecedência | zero |
| Anúncios da Binance (listagem, deslistagem, manutenção) | eventos por moeda | `published_at` da página; histórico parcial | zero |
| Crypto Fear & Greed (alternative.me) | índice diário desde 2018 | valor diário; possível revisão de metodologia → aviso | zero |
| Métricas públicas de derivativos em `data.binance.vision` (funding, open interest) | sentimento/alavancagem do mercado | arquivos com timestamp | zero; **só como feature, sem operar futuros (D-001)** |
| GDELT 2.0 (arquivos de 15 min desde 2015) | volume e tom de notícias globais | timestamp de captura | zero; volume grande |
| Agregadores de notícias cripto com plano gratuito | manchetes | histórico curto no plano gratuito | zero até limite |

Coletar qualquer uma dessas exige uma exceção do tipo D-012 (download anônimo por CLI fora de `src/`). Ver pergunta Q5.

## 6. Fibonacci, topos e fundos e padrões como features testáveis

O problema clássico é que topos, fundos e Fibonacci são desenhados **depois** de ver o gráfico. A definição abaixo só usa o que era conhecido no momento.

| Feature | Definição objetiva | Momento em que passa a existir |
| --- | --- | --- |
| **Pivô (topo/fundo) confirmado** | barra `i` é topo se sua máxima é maior que as máximas das `k` barras antes **e** das `k` depois (`k` fixo, ex.: 3) | fechamento da barra `i + k` (nunca antes) |
| **ZigZag por ATR** (alternativa) | novo topo/fundo confirmado quando o preço volta `m × ATR` a partir do extremo | barra em que a volta de `m × ATR` ocorre |
| **Estrutura de tendência (Dow)** | alta = últimos dois fundos confirmados ascendentes e último topo acima do anterior; "fim de topo" = falha em fazer topo maior **e** fechamento abaixo do último fundo confirmado | barra do fechamento que rompe |
| **Níveis de Fibonacci** | do último fundo confirmado `L` ao último topo confirmado `H` (alta): `nível_r = H − r × (H − L)`, `r ∈ {0,382; 0,5; 0,618}` fixos | quando ambos os pivôs estão confirmados |
| **Toque com rejeição** | mínima dentro de `± 0,25 × ATR` do nível e fechamento acima dele | fechamento da barra |
| **Alvos por extensão** | `L + e × (H − L)` (corrigido na TB-009-B; antes `H + e × (H − L)`), `e ∈ {1,272; 1,618}`; usados só para calcular R:R esperado | idem |
| **Zona de suporte/resistência** | ≥ 2 pivôs confirmados dentro de `0,5 × ATR` | último pivô confirmado |
| **Padrões** (poucos, pré-registrados) | ex.: fundo duplo = dois fundos confirmados dentro de `0,5 × ATR` com topo intermediário, ativado no fechamento acima do topo intermediário; engolfo de alta com definição numérica | fechamento da barra de ativação |

**Teste de placebo obrigatório para Fibonacci:** comparar o resultado dos toques em 0,382/0,5/0,618 com toques em níveis sem significado (ex.: 0,45 e 0,55). Se os níveis "mágicos" não superam os de placebo, Fibonacci não entra na confluência como componente próprio; no máximo serve para medir alvo e R:R.

## 7. Meta e stop do dia

**Meta e stop do dia são entradas configuráveis do Owner** (`x%` e `y%`), lidas pelo motor de risco a cada dia; a plataforma não as altera. O restante (risco por operação, trava mensal, redução por drawdown) é **padrão provisório** até o Owner decidir com base na operação simulada.

Semântica (implementação no motor de risco, não na estratégia):

- **Stop diário = trava do motor de risco.** Perda do dia (patrimônio marcado desde o início do dia) **+ risco aberto até o stop + risco da nova entrada** ≤ `y%`. Atingido, bloqueia **novas entradas** até o dia seguinte; saídas e stops nunca são bloqueados. É a mesma mecânica da trava mensal de 6% que já existe, em escala diária.
- **Meta diária = teto que pausa novas entradas, nunca objetivo.** Ao atingir `x%` realizado no dia, a plataforma **para de abrir** novas posições; as abertas seguem com seus stops. A meta **nunca** aumenta tamanho, nunca baixa o limiar de confluência e nunca força uma operação. Um dia que fecha em 0% sem operar é um dia correto se não houve oportunidade.
- **Coerência entre limites:** risco por operação ≤ stop diário ≤ trava mensal. O motor recusa configuração incoerente (ex.: stop diário menor que o risco de uma operação) com motivo explícito, em vez de ajustar sozinho. Com o padrão provisório de 2% por operação, um stop diário de 3% permite só uma perda por dia; isso será medido no paper, não decidido agora.
- **Cuidado honesto com a meta:** um teto diário corta os dias muito bons, que em cripto costumam pagar os ruins. Por isso a meta é um **parâmetro a testar uma vez, com e sem**, pré-registrado; não é otimizado (não se testa 1%, 2%, 3%… até achar o melhor).
- **Fronteira do dia:** 00:00 UTC (alinhado aos candles e à trava mensal), salvo decisão contrária do Owner.
- **Também proposto:** máximo de entradas por dia (ex.: 2), para impedir sequência de operações por impulso.

## 8. Roadmap em fatias pequenas

Nada abaixo substitui a P4 como frente única. As fatias marcadas "antes da P4" **não usam dados reais nem abrem holdout**: são contratos, código determinístico e testes sintéticos, e podem andar em paralelo se o Owner aprovar (Q6).

| Fatia | Conteúdo | Antes da P4 terminar? | Estado ao final |
| --- | --- | --- | --- |
| **TB-009-0** | Este documento | sim | DOCUMENTED |
| **TB-009-A** | `DailyLimits` no `RiskEngine` (stop diário, pausa por meta, máximo de entradas) + novos `RiskReason` + `DecisionRecord` com NO_TRADE auditável; testes sintéticos | sim | IMPLEMENTED (sintético) |
| **TB-009-B** | Features estruturais: pivôs confirmados, ZigZag ATR, estrutura de Dow, níveis de Fibonacci, zonas S/R, 2–3 padrões; **teste de truncamento e de repintura no CI** | sim | IMPLEMENTED (sintético) |
| **TB-009-C** | Classificador de regime (Tharp G1 + DMI G3) como código; limiares ainda não calculados | sim | IMPLEMENTED (sintético) |
| **TB-009-D** | **Pré-registro P5 — confluência**: componentes, regra de votos, grade ≤ 12 por tempo gráfico, candidatos 15m/1h/4h/1d, portões da seção 4 | escrever sim; aprovar antes de qualquer dado | DOCUMENTED |
| TB-009-E | Coleta 15m/1h/4h BTCUSDT e ETHUSDT 2018–2024 (D-012), calibração de regime e estudos de evento por componente | depois da P4 | RUNTIME_VALIDATED (offline) |
| TB-009-F | Estudo da confluência P5 em walk-forward, com ledger, DSR/PBO e nulo aleatório | depois da P4 | RUNTIME_VALIDATED (offline) |
| TB-009-G | Notícias: calendário macro (seguro, sem rede em `src/`), Fear & Greed histórico como veto, coletor próprio daqui para frente | calendário sim; coleta depende de Q5 | IMPLEMENTED |
| depois | Paper trading com limites diários, só se algo passar nos portões e com mandato (TB-008) | — | — |

## 9. Decisões do Owner

Resposta do Owner em 2026-12-06 e como fica cada ponto:

| # | Ponto | Situação |
| --- | --- | --- |
| Q1 | Tempo gráfico | **Não é escolha do Owner.** Vira teste pré-registrado entre 15m, 1h, 4h e 1d (seção 4.3). |
| Q2 | Fronteira do dia | **00:00 UTC**, pela recomendação, enquanto o Owner não disser o contrário. |
| Q3 | Stop diário e risco por operação | **Adiado.** Owner decide depois de muito tempo de operação simulada. Valores atuais são provisórios; meta `x%` e stop `y%` do dia são entradas do Owner. |
| Q4 | Meta diária na pesquisa | Desligada por padrão; testada uma vez com e sem, pela recomendação. |
| Q5 | Coleta anônima de dados públicos de sentimento/eventos (exceção tipo D-012) | Segue a recomendação, mas **será confirmada com o Owner antes da primeira coleta**. |
| Q6 | Fatias TB-009-A/B/C em paralelo à P4 | Sim, pela recomendação (só código e dados sintéticos). |

## 10. Limites

- Este documento **não prova** que confluência tem vantagem. É provável, pelo histórico do projeto, que vários componentes falhem isolados; a combinação pode falhar também, e isso será um resultado válido.
- Fontes de notícias listadas são **candidatas** cujos termos, disponibilidade e histórico precisam ser verificados na fatia; nenhuma foi conectada.
- Nenhuma autorização financeira, de conexão ou de ordens é criada aqui (D-002, D-003).
