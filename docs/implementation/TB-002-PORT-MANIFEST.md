# TB-002 — Manifesto de reutilização da UI offline (integrada)

**Fonte:** `maykomguerra/codex-trader/develop@a6809d9ad175c0f331bfe0658082c8230fe7881e`.  
**Destino:** branch candidata `feature/tb-002-offline-ui` do Trader Binance, base `develop@c2564078beb5519b62b51427e40ca2dfb86deb86`.  
**Estado:** IMPLEMENTADO / PUBLICADO EM `develop` pelo [PR #2](https://github.com/maykomguerra/trader-binance/pull/2), commit squash `5af15b6f69b312efd8c5898693f1f4add2454265`. CI e inspeção visual do MVP verificados; nenhum freeze financeiro nem autorização operacional.

## Arquivos transportados seletivamente

- Build/setup: `frontend/package.json`, `package-lock.json`, `index.html`, `tsconfig.json`, `vite.config.ts`, `src/main.tsx`, `src/styles.css`, `src/test/setup.ts`.
- DTO/dados: `src/model.ts`, `src/data/market-read-port.ts`, `src/data/synthetic-fixtures.ts`, `src/data/synthetic-market-read-adapter.ts`, `src/data/screener.ts`, `src/research/temporal-query.ts`.
- Componentes: `src/components/AvailabilityBadge.tsx`, `StatePanel.tsx`, `ObservationTable.tsx`, `AssetList.tsx`, `MarketDetail.tsx`, `HistoryChart.tsx`.
- Páginas: `src/pages/DashboardPage.tsx`, `MarketsPage.tsx`, `ScreenerPage.tsx`.
- Testes originais focais: `src/data/screener.test.ts`. Testes novos: `src/App.test.tsx`.

Esses caminhos vêm da **mesma versão Git de origem**; para identidade de cada blob consulte a árvore desse commit. Referência técnica detalhada: [TB-001](../architecture/TB-001-REUSE-INVENTORY.md).

## Adaptações pontuais

- `package.json` / lockfile: nome do pacote para Trader Binance; versões e árvore de dependências do CODEX preservadas.
- `index.html`: identidade Trader Binance e indicação de demo offline.
- `vite.config.ts`: **removeu proxy `/codex-core`**; nenhuma dependência de serviço de rede.
- `src/App.tsx` e `src/components/AppShell.tsx`: recriados com somente três rotas, banner de segurança e seletor de cenários.
- `src/pages/MarketsPage.tsx`: removeu `CoreMarketSnapshotPanel`, que carregava código de HTTP Core local; preservou a experiência sintética e diagnóstico.
- CSS e componentes visualmente reutilizados, sem conexão ativa.
- Workflow novo `.github/workflows/ui-offline.yml`: `npm ci`, TypeScript, testes, build.

## Fronteiras e validação

1. Verificar grafo de imports completo, ausência de `fetch`/`WebSocket`/SDK na fatia e nenhum proxy Vite.
2. Executar CI de UI na PR e corrigir **somente** achados materiais, preservando origem e testes relevantes.
3. Inspeção visual do cenário Normal realizada com capturas; Owner confirmou também Vazio, Defasado, Erro e Indisponível. Isso comprova o aceite do MVP offline, não funcionalidade financeira.
4. CI [run 42523779885](https://github.com/maykomguerra/trader-binance/actions/runs/42523779885) `SUCCESS` no head `c584a59d8c9db97cc0abcd5e4fda298e7873626f` do PR, com Typecheck, Tests, Build. Merge por squash `5af15b6f69b312efd8c5898693f1f4add2454265` — esse CI pertence ao HEAD do PR, não ao commit squash.
5. Merge concluído; produto permanece exclusivamente offline e sem dinheiro real. `.gitignore` do destino passou a ignorar `node_modules/`, build Vite e arquivos locais `.env.*` preservando exemplos sanitizados.

**Não incluídos:** Runtime Python, IBKR, Risk, OrderIntent, execução, posições, estratégia ativa, serviço Core HTTP ou APIs Binance.
