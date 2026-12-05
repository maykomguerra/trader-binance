# Trader Binance

Plataforma própria, independente e modular para trading automatizado de criptomoedas, inicialmente orientada a **Binance Spot**, com agentes especializados, análise quantitativa, estratégias, simulação e gestão de risco independente.

> **ESTADO ATUAL:** pesquisa e backtesting **offline** (núcleo Python + UI React com dados sintéticos e históricos locais). Estado detalhado e frente atual em [docs/STATUS.md](docs/STATUS.md). **Não é um robô de negociação operacional.** Nenhuma conta conectada, depósito, SDK de corretora, risco operacional, ordem ou negociação real está autorizada.

## Continuidade

- [Painel Mestre #1 — avanço e próximos passos](https://github.com/maykomguerra/trader-binance/issues/1).
- [STATUS — estado atual e frente única](docs/STATUS.md) · [DECISIONS — decisões vigentes](docs/DECISIONS.md).
- [AGENTS.md — instruções de continuidade](AGENTS.md).
- [Contexto persistente do projeto](docs/PROJECT_CONTEXT.md).
- [TB-ARCH-001 — arquitetura alvo, inicialmente proposta](docs/architecture/TB-ARCH-001-INITIAL-ARCHITECTURE-AND-REUSE.md).
- [TB-001 — inventário de componentes reutilizáveis do CODEX Trader](docs/architecture/TB-001-REUSE-INVENTORY.md).
- [TB-003 — núcleo offline de mercado e indicadores](docs/implementation/TB-003-OFFLINE-MARKET-CORE.md).
- [TB-004 — indicadores Python exibidos no Dashboard React](docs/implementation/TB-004-OFFLINE-INDICATOR-DASHBOARD.md).
- [TB-005-A — replay histórico causal 24/7 (primeira fatia)](docs/implementation/TB-005-A-OFFLINE-HISTORICAL-REPLAY.md).
- [TB-005-B — simulação Spot offline de custos/fills hipotéticos](docs/implementation/TB-005-B-OFFLINE-SPOT-COSTS-AND-FILLS.md).
- [TB-005-C — sinais causais EMA/SMA, benchmarks e métricas offline](docs/implementation/TB-005-C-CAUSAL-STRATEGY-RESEARCH.md).
- [TB-005-D — holdout cronológico e estresse de custos offline](docs/implementation/TB-005-D-SEALED-HOLDOUT-COST-STRESS.md).
- [TB-005-E — walk-forward rolling offline com múltiplos OOS](docs/implementation/TB-005-E-ROLLING-WALK-FORWARD-OFFLINE.md).
- [TB-005-F — importação de histórico Spot CSV local e proveniência](docs/implementation/TB-005-F-LOCAL-SPOT-CSV-PROVENANCE.md).
- [TB-005-G — conversor offline de ZIP Binance Spot público e CHECKSUM](docs/implementation/TB-005-G-BINANCE-PUBLIC-ARCHIVE-OFFLINE.md).
- [TB-005-H — validação com arquivo Spot externo (runtime offline)](docs/validation/TB-005-H-BTCUSDT-2025-01-02-REAL-SPOT-ARCHIVE.md).
- [TB-005-I — combinação multi-arquivo Spot e custódia por fonte](docs/implementation/TB-005-I-MULTI-ARCHIVE-CUSTODY-OFFLINE.md).
- [TB-005-J — validação multi-dia Spot externa em runtime offline](docs/validation/TB-005-J-BTCUSDT-MULTI-DAY-2025-01-02-04.md).
- [TB-005-K — estudo exploratório EMA/SMA sobre histórico Spot externo](docs/implementation/TB-005-K-EXTERNAL-HISTORY-RETROSPECTIVE-RESEARCH.md).

## Origem e independência

O [CODEX Trader](https://github.com/maykomguerra/codex-trader) é fonte de referência e componentes **potencialmente** reutilizáveis, não submódulo obrigatório nem repositório a ser modificado. Uma eventual migração será seletiva, com identificação exata do SHA/arquivo de origem, dependências, licenças e testes.

A governança, decisões normativas, congelamentos e bloqueios do CODEX Trader **não** são automaticamente importados. Os dois projetos possuem painéis, código e roadmaps independentes.

## Plano de validação: sem dinheiro real

1. Desenvolvimento com fixtures sintéticas, sem conexão a corretora.
2. Backtesting/replay com custos, eventos de falha, causalidade e limites.
3. Após autorização própria, integração controlada com ambiente compatível de **Binance Demo Trading ou Spot Testnet**, somente saldo e ordens virtuais.
4. Avaliação de estabilidade, consistência de posições/ordens, desempenho e segurança.
5. Somente depois de resultados satisfatórios e autorização expressa separada do Architecture Owner, considerar capital real (referência inicial ~USD 200). Nenhuma ativação automática.

**Fatia funcional TB-002 entregue:** Dashboard + Mercados + Screener 100% offline, portados seletivamente do CODEX Trader e adaptados. O Owner confirmou visualmente as três telas no cenário Normal e os cenários Vazio, Defasado, Erro e Indisponível. O [CI do PR](https://github.com/maykomguerra/trader-binance/actions/runs/42523779885) passou (dependências, types, testes, build); merge em `develop`: `5af15b6f69b312efd8c5898693f1f4add2454265`.

**Executar interface localmente:** `cd frontend`, `npm ci`, `npm run dev`. Verificação: `npm run typecheck`, `npm run test:ci`, `npm run build`. Nenhum serviço de corretora é necessário.

**TB-003 entregue:** núcleo Python offline com `Decimal`, UTC, volumes fracionários, avaliação de qualidade temporal e indicadores EMA/SMA determinísticos. [PR #3 integrado](https://github.com/maykomguerra/trader-binance/pull/3), commit `52ed44d2c2d7c51fc6dc6fd82fc813f1089e07ed`; [CI em `develop`](https://github.com/maykomguerra/trader-binance/actions/runs/42525155760) `SUCCESS`. 29 testes unitários definidos. O Python ainda **não** está integrado ao Dashboard React.

**Testar núcleo no PowerShell (raiz):** `$env:PYTHONPATH = "src"; python -m unittest discover -s tests -p "test_*.py" -v` e `python examples/offline_indicators.py`, com Python 3.13. Próxima frente: TB-004 — demonstração offline e leitura explícita dos indicadores no dashboard, sem corretora.

## Desenvolvimento

- `main`: branch principal, preservada.
- `develop`: documentação e desenvolvimento incremental.
- PRs/CI: todo PR para `develop` roda CI Python (ruff + testes + demos offline) e UI; ver [D-011](docs/DECISIONS.md). Template de PR com Definition of Done em `.github/pull_request_template.md`.
- Nunca registrar segredos ou credenciais em Git. Avaliar licenças de terceiros antes de copiar bibliotecas/ativos.

**Governança:** o Architecture Owner conserva autoridade final. Documentação, fonte implementada, validação em runtime e autorização operacional são estados diferentes.

## Pesquisa externa aplicada e reaproveitamento (TB-REUSE-001)

- [TB-REUSE-001 — fontes de código, evidências, armadilhas e roadmap executável](docs/research/TB-REUSE-001-EXTERNAL-CODE-AND-RESULTS.md) — **pesquisa/documentação publicada; módulos externos ainda não portados**.
- Diretriz do Owner (08/11/2026): antes de criar qualquer módulo ou estratégia, procurar componentes existentes no CODEX Trader e nos projetos externos selecionados, comparar reuso/adaptação/reimplementação, licenças, dependências, testes e custos. **Evitar repetir pesquisas com resultados negativos**, sem assumir rentabilidade apenas por backtest lucrativo.
- Reuso priorizado para incrementos futuros: simulador causal [0xRuAI](https://github.com/0xRuAI/honest-backtester), validação walk-forward [pooriag](https://github.com/pooriag/crypto-strategy-backtest), Risk/ledger [0Smallcat](https://github.com/0Smallcat0/crypto-quant-signal), ordens/recuperação [Hummingbot](https://github.com/hummingbot/hummingbot) e [Trade Lab](https://github.com/gistrec/trade-lab), UX/diagnósticos [Binance Trading Bot](https://github.com/chrisleekr/binance-trading-bot). Todas são **referências candidatas**, não integrações executadas.
- **TB-004 concluída:** [PR #4 integrado](https://github.com/maykomguerra/trader-binance/pull/4) (squash `87eeb3e9b21bfc90545484058d17eec99300081e`), indicadores sintéticos Python/Decimal mostrados no Dashboard React com proveniência, horário UTC e admissão de qualidade. [CI Python develop](https://github.com/maykomguerra/trader-binance/actions/runs/42528772605) e [CI UI develop](https://github.com/maykomguerra/trader-binance/actions/runs/42528772602) SUCCESS. O Owner compartilhou captura do cenário normal; cenários negativos estão cobertos por testes automatizados, **não** declarados aceitos visualmente nesta nova seção. **Prioridade TB-005**: histórico/replay/backtest offline incremental, reutilizando testes e contratos do CODEX Trader quando compatíveis. Nenhuma corretora conectada.

## TB-005 — desenvolvimento incremental de histórico e backtesting

**TB-005-A implementada e integrada:** [PR #5](https://github.com/maykomguerra/trader-binance/pull/5), squash `37cbe298afa944b76b2852db04b4fffabe1411ed`; [CI Python pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42529617853) `SUCCESS`. Consulta histórico causal offline 24/7 com evidências de recebimento/fechamento, deduplicação, cobertura e bloqueio de look-ahead; 19 testes novos. Código em `src/trader_binance/replay.py`; executar exemplo `python examples/offline_historical_replay.py` com `PYTHONPATH=src`.

**TB-005-B implementada e integrada:** [PR #6](https://github.com/maykomguerra/trader-binance/pull/6), squash `745be09c0fa355b5bdfe5c7fb739e98ac7771a0f`; [CI Python na develop](https://github.com/maykomguerra/trader-binance/actions/runs/42531434237) `SUCCESS`. O pacote `offline_backtest.py` simula exclusivamente **fills hipotéticos** long-only à abertura do candle posterior ao sinal, com taxa taker e slippage `Decimal` configuráveis, veto por caixa/posição insuficientes e 23 testes novos. Exemplo: `python examples/offline_spot_backtest.py` com `PYTHONPATH=src`.

**TB-005-C implementada e integrada:** [PR #7](https://github.com/maykomguerra/trader-binance/pull/7), squash `957385cdd760f4d0af85114adf20e3a926d4cea7`; [CI Python develop](https://github.com/maykomguerra/trader-binance/actions/runs/42532673658) `SUCCESS`, total **95 testes**. O novo `strategy_research.py` reutiliza diretamente EMA/SMA, replay temporal e simulação de custos para gerar hipóteses buy/sell a partir do alinhamento EMA/SMA, confrontadas com buy-and-hold de mesma quantidade e permanecer em caixa. No cenário sintético criado para expor perda, a estratégia apresentou −US$ 30,315015, buy-and-hold −US$ 30,15005 e caixa US$ 0; **nenhum valor veio do mercado real**. Exemplo: `python examples/offline_strategy_comparison.py` com `PYTHONPATH=src`.

**TB-005-D implementada e integrada:** [PR #8](https://github.com/maykomguerra/trader-binance/pull/8), squash `9ece842e67cdf408a8630557a15e657b9c9a2557`; [CI Python pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42533914883) `SUCCESS`, **116 testes**. O módulo `holdout_research.py` divide treino/teste em UTC 24/7 sem sobreposição, escolhe EMA/SMA **somente com treino**, e expõe sensibilidade a parâmetros e custos adversos predeclarados sem reescolher a configuração ao ver o teste. O exemplo `python examples/offline_sealed_holdout.py` usa 24 candles e US$ 200 **fictícios**; treino e holdout apresentaram perdas hipotéticas. Reusa diretamente TB-003/005-A/B/C e adapta a matriz de casos de holdout do CODEX Trader, sem importar contratos de sessão de ações.

**TB-005-E implementada e integrada:** [PR #9](https://github.com/maykomguerra/trader-binance/pull/9), squash `bc851895f451dab268070b96a12a0b271d1613a9`; [CI Python pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42534978929) `SUCCESS`, **140 testes**. O módulo `walk_forward.py` reaproveita o holdout TB-005-D para avaliar três ou mais janelas móveis de treino e períodos OOS consecutivos sem sobreposição, com parâmetros escolhidos apenas no passado de cada corte, cenários de custos e bloqueio integral de métricas parciais se houver falhas. Exemplo: `python examples/offline_walk_forward.py`, com `PYTHONPATH=src`. Os três OOS sintéticos deram −17,3105085 / −5,4995585 / 0 unidades quote fictícias, uma troca de configuração treinada e agravamento sob custos maiores.

**TB-005-F implementada e integrada:** [PR #10](https://github.com/maykomguerra/trader-binance/pull/10), squash `c33dbf5da4c31f9f2bfba70aadd75f8e0c639a2d`; [CI Python pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42537207355) `SUCCESS`, **165 testes** (+25 TB-005-F). `local_spot_csv.py` importa somente CSV Spot **normalizado** de arquivo local e manifesto de SHA-256, com colunas fechadas, valores `Decimal`, carimbos UTC, sequência contínua, limites de tamanho e replay completo. Exemplo `python examples/offline_local_csv_demo.py` (gera apenas arquivos **sintéticos temporários**); para arquivo escolhido pelo usuário, executar `python examples/check_local_spot_csv.py --csv <caminho.csv> --manifest <caminho.json>` com `PYTHONPATH=src`. A origem declarada é sempre **UNVERIFIED_USER_DECLARATION**: um hash armazenado em manifesto local não comprova que veio da Binance. A disponibilidade histórica `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED` é hipótese, não log de recebimento real. Teste integrou 48 candles locais fictícios no walk-forward sem criar outro backtester.

**TB-005-G implementada e integrada:** [PR #11](https://github.com/maykomguerra/trader-binance/pull/11), squash `c87760714d94c1baf6ac55c614d4c46d8beee0b9`; [CI Python pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42538545518) `SUCCESS`, **199 testes** (+34 TB-005-G). O módulo `binance_spot_archive.py` converte ZIPs públicos de klines **Spot** diários/mensais de intervalos fixos suportados para o formato da TB-005-F, verifica SHA-256 do ZIP contra o arquivo `.CHECKSUM` local, distingue timestamps **ms antes de 2025** e **µs desde 2025-01-01**, exige candles completos/sem gaps e valida a saída com `load_local_spot_csv` e replay já existentes. CLI: `examples/convert_binance_spot_archive.py`; exemplo sintético: `python examples/offline_binance_spot_archive_demo.py` com `PYTHONPATH=src`. O software **não faz download** nem instala SDK de corretora.

**TB-005-H validada em runtime offline:** o ZIP externo `BTCUSDT-1h-2025-01-02.zip` fornecido pelo usuário foi convertido na CLI original no Windows, com `24` candles, SHA de ZIP e CSV iguais aos da auditoria independente. O `.CHECKSUM` local ainda **não autentica a origem**. [Relatório TB-005-H](docs/validation/TB-005-H-BTCUSDT-2025-01-02-REAL-SPOT-ARCHIVE.md).

**TB-005-I implementada e integrada:** [PR #12](https://github.com/maykomguerra/trader-binance/pull/12), squash `28de7748c9c16c6579ba0e68ea71d9ba7d37162f`; [CI pós-merge](https://github.com/maykomguerra/trader-binance/actions/runs/42541268489) `SUCCESS`, **227 testes Python** (+28). `multi_archive_spot.py` combina **2–12** ZIPs+sidecars Spot já obtidos localmente, em ordem cronológica e mesmo par/intervalo, exigindo checksums por ZIP e cobertura sem gaps/overlap; para em **512 candles**, sem truncar. Entrega CSV normalizado da TB-005-F e manifesto de custódia `TB-SPOT-ARCHIVE-BUNDLE/v1` com hashes e índices por arquivo. CLI: `examples/combine_spot_archives.py`; exemplo: `python examples/offline_multi_archive_demo.py` com `PYTHONPATH=src`. O CI montou **72 candles sintéticos de três ZIPs**, replay `SATISFIED` e **2 folds** no motor TB-005-E. Dados do exemplo NÃO foram obtidos da Binance.

**TB-005-J concluída:** execução no Windows das CLIs originais de consolidação de **três ZIPs externos BTCUSDT 1h** (02–04/01/2025) e de admissão do CSV, com **72 candles** e SHA-256 da série `0d926f40855c1307641269241d58303ee13531b238db8454c723fe908f03fd0e` idêntico à auditoria independente. [Relatório TB-005-J](docs/validation/TB-005-J-BTCUSDT-MULTI-DAY-2025-01-02-04.md). A origem do sidecar continua não autenticada; tampouco há prova de recebimento histórico na hora do fechamento.

**TB-005-K implementada e CI validada:** [PR #13](https://github.com/maykomguerra/trader-binance/pull/13), squash `3ba7bf0060e8bac8ccfccf3996b0ee704614a7e1`, [CI pós-merge 42544357430](https://github.com/maykomguerra/trader-binance/actions/runs/42544357430) `SUCCESS`, **245 testes Python** (+18). `external_spot_research.py` é apenas um coordenador do replay/holdout/walk-forward existentes: exige o SHA do CSV BTCUSDT 1h/72 candles, confere manifesto e índices/hash de custódia por arquivo, avalia duas janelas de 24h de treino/OOS com três parâmetros EMA/SMA, **200 USDT virtuais**, **0,001 BTC por hipótese**, taxas/slippage e benchmarks explícitos, gerando JSON com `Decimal`, inclusive perdas. CLI: `examples/research_external_spot_72h.py`. O CI validou um exemplo **sintético**, não retornos sobre o arquivo histórico externo; **gate runtime externo TB-005-K ainda pendente**. `200 USDT` aqui é unidade de moeda-cotação **fictícia**, não capital autorizado. [Documento TB-005-K](docs/implementation/TB-005-K-EXTERNAL-HISTORY-RETROSPECTIVE-RESEARCH.md).

**Limites:** `UNVERIFIED_SIDECAR_ORIGIN` e `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`; apenas dois folds OOS pequenos, caixas/indicadores reiniciados, sem carteira composta, taxas efetivas ou liquidez validada. **TB-005 geral EM ANDAMENTO. Próxima frente única: executar a CLI TB-005-K com os 72 candles externos já disponíveis e documentar os resultados exploratórios honestamente, sem alegar lucro ou antecipar operação.** Ainda faltam filtros Spot oficiais, risco independente, ledger e execução realista.
