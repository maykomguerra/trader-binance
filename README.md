# Trader Binance

Plataforma própria, independente e modular para trading automatizado de criptomoedas, inicialmente orientada a **Binance Spot**, com agentes especializados, análise quantitativa, estratégias, simulação e gestão de risco independente.

> **ESTADO ATUAL:** MVP de interface **offline implementado** (Dashboard, Mercados e Screener com dados sintéticos), integrado à `develop` no [PR #2](https://github.com/maykomguerra/trader-binance/pull/2). **Não é um robô de negociação operacional.** Nenhuma conta conectada, depósito, SDK de corretora, risco operacional, ordem ou negociação real está autorizada.

## Continuidade

- [Painel Mestre #1 — avanço e próximos passos](https://github.com/maykomguerra/trader-binance/issues/1).
- [AGENTS.md — instruções de continuidade](AGENTS.md).
- [Contexto persistente do projeto](docs/PROJECT_CONTEXT.md).
- [TB-ARCH-001 — arquitetura alvo, inicialmente proposta](docs/architecture/TB-ARCH-001-INITIAL-ARCHITECTURE-AND-REUSE.md).
- [TB-001 — inventário de componentes reutilizáveis do CODEX Trader](docs/architecture/TB-001-REUSE-INVENTORY.md).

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

**Executar localmente:** `cd frontend`, `npm ci`, `npm run dev`. Verificação: `npm run typecheck`, `npm run test:ci`, `npm run build`. Nenhum serviço de corretora é necessário. Próximo estudo: TB-003, núcleo offline de dados cripto e indicadores.

## Desenvolvimento

- `main`: branch principal, preservada.
- `develop`: documentação e desenvolvimento incremental.
- PRs/CI: usar verificações relevantes e proteger contra alterações inadvertidas; configurações de proteção ainda dependem de verificação específica.
- Nunca registrar segredos ou credenciais em Git. Avaliar licenças de terceiros antes de copiar bibliotecas/ativos.

**Governança:** o Architecture Owner conserva autoridade final. Documentação, fonte implementada, validação em runtime e autorização operacional são estados diferentes.
