# Trader Binance — contexto persistente e continuidade

**Estado em 2026-11-08:** repositório privado `maykomguerra/trader-binance`; `main` e `develop`; Issue Mestre [#1](https://github.com/maykomguerra/trader-binance/issues/1). O HEAD em cada sessão deve ser consultado ao vivo, não copiado daqui.

## Produto

Plataforma própria e auditável para análise e trading automatizado de criptomoedas, inicialmente Binance **Spot**, sem futuros/margem/alavancagem. Inteligência e estratégias geram sinais; motor independente de risco determina veto; execução simulada e financeira somente após gates distintos. Dashboard deve diferenciar dados sintéticos, atrasados, observados e autorizados.

### Princípio financeiro do Architecture Owner

**Não adicionar dinheiro durante o desenvolvimento.** Após validação offline e autorização específica, testar robôs com saldo virtual em ambiente Demo/Spot Testnet compatível. Validar comportamento, desconexões, limites, perdas, taxas e estabilidade; lucro hipotético não é garantia de lucro real. Somente depois de aprovação técnica e **autorização financeira separada** considerar aporte real de aproximadamente USD 200.

## Repositórios e autonomia

- Oficial: https://github.com/maykomguerra/trader-binance
- Fonte de possíveis componentes: https://github.com/maykomguerra/codex-trader
- Painel de origem (apenas consulta): https://github.com/maykomguerra/codex-trader/issues/11
- Diretiva do Owner de 2026-11-08: autonomia para **documentar e projetar**. Implementação e integração operacional carecem de escopo e permissão adequados. Não alterar o projeto original.

## Leitura mínima por tarefa

1. [Painel Mestre](https://github.com/maykomguerra/trader-binance/issues/1) — progresso e pendências, não contrato normativo.
2. [AGENTS.md](../AGENTS.md) — protocolo de continuidade.
3. [TB-ARCH-001](architecture/TB-ARCH-001-INITIAL-ARCHITECTURE-AND-REUSE.md) — arquitetura alvo **proposta**, não frozen.
4. [TB-001](architecture/TB-001-REUSE-INVENTORY.md) — evidências, paths/blobs e prioridades da origem.
5. Arquivos de código/teste e eventual contrato novo apenas conforme delta efetivamente necessário.

## Estado separado

| Elemento | Documentação | Código no Trader Binance | Runtime | Autorização financeira |
| --- | --- | --- | --- | --- |
| Novo GitHub e branches | Criado | N/A | N/A | N/A |
| Arquitetura inicial | Publicada como proposta | Não implementado | Não validado | Nenhuma |
| Inventário de reuso TB-001 | Publicado na Issue #1 | Primeira onda reutilizada no TB-002 | Testes de UI + verificação visual no destino | Nenhuma |
| Dashboard / Mercados / Screener offline (TB-002) | PR #2 integrado; manifesto publicado | Implementados na `develop` | CI UI aprovado, cenário Normal visual, quatro cenários confirmados pelo Owner; sem validação financeira | Nenhuma |
| Núcleo Spot + qualidade + EMA/SMA (TB-003) | PR #3 integrado; manifesto publicado | Implementado em Python na `develop` | CI offline de compileall/unittest aprovado; 29 testes definidos | Nenhuma |
| Exibição de indicadores e proveniência (TB-004) | PR #4 integrado; manifesto publicado | Ponte offline JSON gerada por Python e visualizada em React | CI Python/UI aprovado na develop; imagem Normal revisada pelo Owner | Nenhuma |
| Adaptador Binance Testnet/Demo | Pesquisa futura | Não implementado | Não validado | Nenhuma |
| Risk independente / ledger | Futuro | Não implementado | Não validado | Nenhuma |
| Live | Condicionado | Não implementado | Não validado | Nenhuma |

## Critérios de arquitetura

- Python 3.13 e React/TS são **candidatos de reutilização**, não obrigação irrevogável; priorizar compatibilidade de contratos e testes.
- Adaptar simbolização e `Decimal`, quantidade fracionária, UTC, negociação 24/7, regras `tickSize`/`stepSize`/`minNotional` consultadas oficialmente somente em fase própria.
- Não misturar ambiente sintético com dados de exchange, nem confundir `Testnet` e `Demo Trading`.
- Dados históricos precisam de proveniência, causalidade e avaliação fora da amostra.
- Copiar seletivamente requer lista de arquivos, proveniência SHA, dependências, licenças e teste focal. O código do CODEX Trader tem partes documentadas e implementadas, mas **não** um bot pronto para executar ordens.

## Entrega TB-002 e próximo incremento

**TB-002 integrada:** [PR #2](https://github.com/maykomguerra/trader-binance/pull/2) por squash `5af15b6f69b312efd8c5898693f1f4add2454265`. Validação do Owner: Normal, Vazio, Defasado, Erro, Indisponível; [CI PR final](https://github.com/maykomguerra/trader-binance/actions/runs/42523779885) `SUCCESS`. Esse aceite é de MVP **offline**, não de runtime financeiro ou Binance.

**TB-003 (concluída como núcleo offline):** [PR #3](https://github.com/maykomguerra/trader-binance/pull/3), squash `52ed44d2c2d7c51fc6dc6fd82fc813f1089e07ed`. Modelos e indicadores cripto implementados com `Decimal`, UTC e verificação causal; [CI develop](https://github.com/maykomguerra/trader-binance/actions/runs/42525155760) `SUCCESS`. Não é o FeatureEngine completo do CODEX nem prova de trading/runtime financeiro. Sem comunicação Python-React.

**TB-004 (próxima frente proposta):** ponte offline explícita para apresentar indicadores sintéticos com fonte/tempo/proveniência ao Dashboard React, preservando valores ausentes, limites de qualidade e desconexão de serviços externos. Investigar reuso do frontend/histórico antes de implementar. Sem SDK/credenciais/ordens.

## Diretriz de reaproveitamento externo — TB-REUSE-001 (08/11/2026)

O Owner determinou que a plataforma deve **aproveitar implementações e lições documentadas de outros projetos**, evitando repetir esforços malsucedidos ou programar do zero componentes já resolvidos. Materializá-la no desenvolvimento é prioridade, mas não se deve confundir estudo publicado com fonte integrada ou estratégia financeiramente validada.

**Documento obrigatório quando o incremento envolver componentes existentes, estratégia, Risk, ledger, backtest ou conector:** [TB-REUSE-001 — matriz de fontes, provas e backlog](research/TB-REUSE-001-EXTERNAL-CODE-AND-RESULTS.md). Consultar antes de propor implementação, junto da [TB-001](architecture/TB-001-REUSE-INVENTORY.md) e da versão real de cada repositório no momento do trabalho.

**Política:** comparar reuso direto, adaptação e reimplementação; listar código/commit, testes, licenças/dependências e falhas conhecidas; preservar casos de teste úteis; documentar evidência de origem e validação no destino. Projetos com sucesso **técnico** podem fornecer código de simulação/risco ainda que suas estratégias não sejam rentáveis. Estratégias só serão candidatas a operação após custos, validação fora da amostra, forward e gates autorizados; nenhuma das pesquisadas foi aprovada para operação.

**Continuidade atualizada:** TB-002, TB-003 e **TB-004** estão integradas à `develop`; a TB-004 [PR #4](https://github.com/maykomguerra/trader-binance/pull/4) (squash `87eeb3e9b21bfc90545484058d17eec99300081e`) disponibiliza EMA/SMA em Dashboard com qualidade/UTC/proveniência e CI pós-merge Python/UI aprovados. A captura do Owner confirmou cenário Normal. **TB-005** é a frente principal: histórico e replay offline aproveitando contratos/testes do CODEX Trader, com adaptação para 24/7/UTC/Decimal e sem ordem. TB-006+ permanecem backlog não implementado e não autorizado operacionalmente.

## Checkpoint TB-005-A — replay histórico sem ordens (2026-11-08)

[PR #5](https://github.com/maykomguerra/trader-binance/pull/5) integrado à `develop`, squash `37cbe298afa944b76b2852db04b4fffabe1411ed`; [CI Python pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42529617853) `SUCCESS`. Consulta/grade temporal 24/7, candles com horários explícitos de recebimento e confirmação, proteção contra look-ahead, gaps, conflitos e duplicação; 19 testes novos + exemplo. Contratos adaptados do CODEX Trader M7.5, com módulos originais preservados; nenhum arquivo de governança ou dependência de sessão NYSE transplantado. **TB-005 em andamento; não há estratégia simulada, fills, taxas, carteira, Risk ou execução.** Próxima única fatia: TB-005-B, estudar motor de backtest/custos de origem/externos e adaptar ao modelo Spot, offline.

## Checkpoint TB-005-B — simulação Spot offline (2026-11-08)

[PR #6](https://github.com/maykomguerra/trader-binance/pull/6) integrado à `develop`, squash `745be09c0fa355b5bdfe5c7fb739e98ac7771a0f`; [CI pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42531434237) `SUCCESS`. Código `offline_backtest.py` utiliza os candles `Decimal`/UTC da TB-003 e as admissões históricas da TB-005-A; modela apenas preenchimentos hipotéticos Spot long-only na abertura do candle seguinte com custo/taxa/slippage configuráveis, caixa e base virtuais, rejeições causalmente justificadas e patrimônio bruto final. Adicionados 23 testes unitários e um exemplo sintético. Não há estratégia geradora de sinais, ordens conectadas, Risk independente, ledger durável, validação Binance, benchmark ou walk-forward. O estudo externo é **fonte de testes**, não premissa normativa. **TB-005 total segue EM ANDAMENTO; próxima fatia TB-005-C de sinais causais e avaliação quantitativa offline**, sem conexões financeiras.

## Checkpoint TB-005-C — sinais e cenários de pesquisa causal offline (2026-11-08)

[PR #7](https://github.com/maykomguerra/trader-binance/pull/7) integrado por squash `957385cdd760f4d0af85114adf20e3a926d4cea7`; [CI pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42532673658) `SUCCESS` (**95 testes**). Sinais gerados a cada `as_of` apenas com candles já disponíveis, via EMA/SMA Decimal herdados do próprio projeto. Comparação com buy-and-hold de quantidade fixa e permanecer em caixa, mesmos custos simulados, patrimônio bruto marcado e drawdown. Caso sintético intencionalmente negativo, sem inferência sobre retorno de mercado. O reuso lógico do CODEX Trader foi seletivo (alinhamento EMA/SMA, falha fechada, holdout como referência), sem portar a semântica RTH/US/float64. **TB-005 total EM ANDAMENTO; próxima frente única TB-005-D para validação fora da amostra e análise de robustez offline.** Sem ledger/Risk independentes, execução Demo/real ou quaisquer ordens conectadas.

## Checkpoint TB-005-D — holdout pré-declarado e sensibilidade a custos (2026-11-08)

[PR #8](https://github.com/maykomguerra/trader-binance/pull/8), squash `9ece842e67cdf408a8630557a15e657b9c9a2557`; [CI PR](https://github.com/maykomguerra/trader-binance/actions/runs/42533819028) e [CI develop](https://github.com/maykomguerra/trader-binance/actions/runs/42533914883) `SUCCESS`, **116 testes Python**. `src/trader_binance/holdout_research.py` reutiliza TB-003/005-A/B/C, divide uma janela 24/7 de dados sintéticos em treino/holdout sem sobreposição, tranca seleção ao treino e expõe sensibilidades de EMA/SMA e taxas/slippage. Caso demonstrativo: EMA3/SMA4 escolhida no treino (−US$ 11,4665605 sobre US$ 200 fictícios), holdout −US$ 17,3105085, custo adverso −US$ 17,724551, custo severo −US$ 18,552738. Sem dados Binance ou inferência de rentabilidade; warmup/conta reinicializados no holdout, nenhuma carteira transportada. Pesquisa CODEX Trader I08B serviu como referência de casos, não contrato transplantado. **TB-005 geral continua aberta; prioridade proposta TB-005-E multi-janelas offline/robustez**, antes de qualquer avaliação de autorização operacional.

## Checkpoint TB-005-E — rolling walk-forward offline (2026-11-08)

[PR #9](https://github.com/maykomguerra/trader-binance/pull/9) integrado com squash `bc851895f451dab268070b96a12a0b271d1613a9`; [CI PR](https://github.com/maykomguerra/trader-binance/actions/runs/42534899419) e [CI pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42534978929) `SUCCESS`, **140 testes** (+24). Código `walk_forward.py` reutiliza holdout temporal TB-005-D, replay/indicadores e simulador existentes, aplica 3 folds de pesquisa com treino móvel e OOS consecutivos disjuntos; lock de seleção em cada corte, falha fechada quando um fold é inválido e métricas independentes/custos adversos. Cenário ficcional com 48 candles gerou OOS −17,3105085, −5,4995585 e 0 unidades quote, **sem evidência de mercado ou lucratividade**. Folds reiniciam caixa e warmup; não houve carteira contínua nem transições entre períodos. Origem CODEX Trader e pesquisa externa usadas seletivamente como referência de invariantes, sem modificações na origem. **TB-005 total EM ANDAMENTO; prioridade proposta TB-005-F, ingestão offline de dados históricos Spot de arquivos locais, com validação de proveniência, sem API/SDK ou negociação.**

## Checkpoint TB-005-F — ingestão offline de CSV Spot normalizado (2026-11-08)

[PR #10](https://github.com/maykomguerra/trader-binance/pull/10) `MERGED` por squash `c33dbf5da4c31f9f2bfba70aadd75f8e0c639a2d`. [CI PR](https://github.com/maykomguerra/trader-binance/actions/runs/42537135925) e [CI pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42537207355) `SUCCESS`, **165 testes Python** (+25). `src/trader_binance/local_spot_csv.py` recebe arquivos locais CSV Spot **normalizados**, manifesto com SHA-256, valida `Decimal`, UTC, cabeçalho, cobertura contínua e tamanho, e entrega `CandleReceipt/HistoricalWindow` para replay e TB-005-E; demonstrações e testes são **sintéticos**, não se importou ainda histórico externo verificado. Hash do próprio manifesto não comprova autenticidade nem `received_at` real; a hipótese `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED` deve permanecer visível. Reuso direto do domínio/replay do Trader Binance; CODEX Trader data_quality/market_bar_fingerprint e contrato candidato I22C serviram como referências de casos e limites de confiança, sem copiar contratos. **TB-005 total continua aberta; prioridade proposta TB-005-G: entrada offline de formatos históricos públicos nativos (ex.: CSV/ZIP Spot) e checagem de checksum da fonte quando disponível, sem API de conta e sem negociação.**

## Checkpoint TB-005-G — ZIP público Binance Spot convertido offline (2026-11-08)

[PR #11](https://github.com/maykomguerra/trader-binance/pull/11), squash `c87760714d94c1baf6ac55c614d4c46d8beee0b9`; [CI candidato](https://github.com/maykomguerra/trader-binance/actions/runs/42538328973) e [CI pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42538545518) `SUCCESS` (**199 testes**, +34). Código `src/trader_binance/binance_spot_archive.py` recebe ZIP nativo Binance Spot público **já local** + `.CHECKSUM`, verifica integridade **somente em relação ao sidecar local**, valida ZIP/colunas/UTC, distingue timestamp ms (<2025-01-01) / µs (>=2025-01-01) e reusa `load_local_spot_csv` e replay para admissão de dados. Demo usa apenas arquivo temporário sintético; não conseguiu baixar ZIP público real nesta sessão, portanto **não há validação empírica com histórico externo**. Documentação da Binance Public Data e seus exemplos de timestamp foram consultados; CODEX Trader referência `develop@a6809d9` permaneceu intacto. Autenticidade e latência históricas não são estabelecidas por checksum local. **TB-005 total EM ANDAMENTO; próxima frente única TB-005-H, testar ZIP Spot público real/manual offline, registrar checksum/failures, sem qualquer autorização operacional.**

## Checkpoint TB-005-H — validação de amostra externa no runtime offline local (2026-11-08)

O usuário executou no Windows com `develop@af7c390548f76e7da20571c6acb80ded7c1e043d` as CLIs originais TB-005-G `examples/convert_binance_spot_archive.py` e TB-005-F `examples/check_local_spot_csv.py` usando `BTCUSDT-1h-2025-01-02.zip` e `.CHECKSUM` fornecidos por ele. **Ambas concluíram e imprimiram aprovação sem traceback**; 24 candles do período UTC `2025-01-02T00:00Z..2025-01-03T00:00Z`; SHA-256 do ZIP `7615431267eec61ab67add2206f2efdfd53c38cb0db21322aec013c12203a084`, checksum `MATCHED_SUPPLIED_LOCAL_SIDECAR`; SHA-256 do CSV gerado `3bb4a2681d42583dce31d7c7580326dafe85e8553a8bf49f377bd856f09d1cdd`. Hashes idênticos à auditoria independente anterior. **TB-005-H concluída como validação funcional do conversor com arquivo externo na máquina**, mas a fonte do sidecar permanece `UNVERIFIED_SIDECAR_ORIGIN`, e o recibo histórico `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED` é apenas hipótese. Resultado não demonstra lucros, autoridade operacional ou autenticação Binance. Duas cópias ZIP/.CHECKSUM não rastreadas apareceram na raiz do working tree; preservar fora de commits. [Relatório TB-005-H](docs/validation/TB-005-H-BTCUSDT-2025-01-02-REAL-SPOT-ARCHIVE.md). **TB-005 total continua aberta. Frente única proposta TB-005-I: importação multi-dia offline com integridade e proveniência por arquivo, para viabilizar testes OOS em séries suficientemente longas.**

## Checkpoint TB-005-I — série contínua multi-arquivo offline (2026-11-08)

[PR #12](https://github.com/maykomguerra/trader-binance/pull/12), squash `28de7748c9c16c6579ba0e68ea71d9ba7d37162f`, [CI PR](https://github.com/maykomguerra/trader-binance/actions/runs/42541165310) e [CI pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42541268489) `SUCCESS`: **227 testes** (+28). Novo `src/trader_binance/multi_archive_spot.py` orquestra conversão TB-005-G e admissão TB-005-F para lote de 2–12 ZIPs Spot locais com CHECKSUM por arquivo, sem gaps/overlaps/mistura de pares ou granularidades, até 512 candles (orçamento de TB-005-E). Exporta CSV+manifesto normalizado e JSON de custódia com SHA ZIP/sidecar/parte normalizada e faixa de índices por arquivo; a própria custódia ainda é arquivo local não assinado. Demo sintética confirmou 3 dias, 72 candles, replay `SATISFIED`, 2 folds OOS independentes. Não presumir retornos de mercado: **múltiplos dias reais não foram examinados**, embora um dia real TB-005-H já tenha sido validado em runtime. `UNVERIFIED_SIDECAR_ORIGIN` e `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED` mantidos. **TB-005 geral EM ANDAMENTO; próxima frente única proposta TB-005-J, validação offline de vários ZIPs públicos reais consecutivos com custódia.** Sem conexões ou autorizações operacionais.

## Checkpoint TB-005-J — auditoria de três dias reais recebidos, CLI consolidada pendente (2026-11-08)

Log local enviado pelo usuário: `git pull --ff-only` para `fb7cccd` e **227/227 testes Python** aprovados; a demo TB-005-I teve **3 ZIPs sintéticos, 72 candles, replay SATISFIED e 2 folds**, sem dados reais. Recebidos também ZIPs/sidecars **externos** de BTCUSDT 1h para 2025-01-03 e 2025-01-04, além do dia 02 anterior. Auditoria independente offline sobre os três pares: hashes SHA-256 dos ZIPs e sidecars conferidos, 24 candles nativos por arquivo (72 contíguos, sem gaps, UTC microssegundos). CSV consolidado reconstruído SHA-256 `0d926f40855c1307641269241d58303ee13531b238db8454c723fe908f03fd0e`, 72 linhas; SHA do dia 02 corresponde exatamente à execução TB-005-H. [Relatório TB-005-J](docs/validation/TB-005-J-BTCUSDT-MULTI-DAY-2025-01-02-04.md). **TB-005-J PARCIAL:** `examples/combine_spot_archives.py` do repositório AINDA NÃO foi executada contra os três ZIPs externos no Windows; não fechar o gate ou duplicar o núcleo. ZIPs/sidecars e seus derivados não foram incluídos em commits. Autenticidade da fonte e `received_at` factual continuam não estabelecidos. **Prioridade única: conclusão do gate TB-005-J com runtime local da CLI multi-arquivo e comparação do SHA consolidado**, sem API, SDK, ordens, paper ou capital. TB-005 geral segue aberta.

## Checkpoint TB-005-J — ingestão multi-dia real validada em runtime offline (2026-11-08)

O usuário executou no Windows as CLIs originais de `examples/combine_spot_archives.py` (TB-005-I) e `examples/check_local_spot_csv.py` (TB-005-F), depois de fast-forward para `develop@4e2f717747e8eb3e8ed0cb57defb5c8ddd957224`, usando os três ZIPs Spot BTCUSDT 1h externos de 2025-01-02/03/04 e seus sidecars. Logs mostram **3 arquivos, 72 candles, intervalo UTC 2025-01-02T00:00Z..2025-01-05T00:00Z, checksums locais conferidos e custódia `[0,24)/[24,48)/[48,72)`**. SHA-256 do CSV consolidado `0d926f40855c1307641269241d58303ee13531b238db8454c723fe908f03fd0e`, idêntico à reconstrução anterior; guardas PowerShell contra erros e divergência de hash não dispararam. **TB-005-J CONCLUÍDA como validação funcional de entrada externa no runtime**, mas `UNVERIFIED_SIDECAR_ORIGIN`, `UNVERIFIED_USER_DECLARATION`, `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED` persistem; os 2 folds registrados anteriormente são **sintéticos**, não análise deste histórico real. [Relatório atualizado](docs/validation/TB-005-J-BTCUSDT-MULTI-DAY-2025-01-02-04.md). **TB-005 geral EM ANDAMENTO; próxima frente única proposta TB-005-K — pesquisa retrospectiva offline controlada sobre os 72 candles reais já admitidos utilizando avaliação existente, sem novos motores e sem alegação de rentabilidade.** Nenhuma autorização financeira emitida.

## Checkpoint TB-005-K — pesquisa quantitativa exploratória sobre arquivo Spot externo (2026-11-08)

[PR #13](https://github.com/maykomguerra/trader-binance/pull/13) `MERGED`, squash `3ba7bf0060e8bac8ccfccf3996b0ee704614a7e1`; [CI PR 42544239827](https://github.com/maykomguerra/trader-binance/actions/runs/42544239827) e [CI pós-merge 42544357430](https://github.com/maykomguerra/trader-binance/actions/runs/42544357430) `SUCCESS`, **245 testes** (+18). Orquestração `external_spot_research.py` conecta CSV validado TB-005-F + custódia TB-005-I + motor walk-forward TB-005-E. Exige SHA-256 `0d926f40855c1307641269241d58303ee13531b238db8454c723fe908f03fd0e` no CLI para o arquivo externo da TB-005-J. Plano fixo: 72h BTCUSDT, 2 folds 24h treino/24h OOS, candidatos EMA3/SMA4, EMA2/SMA5, EMA3/SMA6, 0,001 BTC, 200 USDT virtuais por fold, baseline fee 10bps/slip 5bps, estresses 20/15 e 40/35, benchmarks. Dados sintéticos na CI e demonstração, **ainda não executado sobre os 72 candles históricos externos**. A pesquisa é retrospectiva, sem pré-registro externo, retornos não compostos, falta liquidação final, custos Binance reais, Risk e ledger. Origem dos sidecars e timestamps de recebimento seguem não comprovados. **TB-005 geral aberta; prioridade única executar `examples/research_external_spot_72h.py` com `combined.csv`, `manifest.json`, `custody.json` da TB-005-J e registrar todos os resultados honestamente.** Proibidos SDK, credenciais, conta, paper/demo ou ordens.
