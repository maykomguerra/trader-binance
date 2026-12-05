# Registro de decisões

Uma linha por decisão relevante. Fonte única de "por que é assim". Para mudar uma decisão, acrescente uma nova linha que a substitui (não apague a antiga) e cite o PR. Decisões marcadas **Owner** só mudam com aprovação expressa do Architecture Owner.

Estados: **Aprovada** (vale como regra), **Proposta** (aguarda Owner), **Substituída**.

| ID | Data | Decisão | Por quê | Estado | Fonte |
| --- | --- | --- | --- | --- | --- |
| D-001 | 2026-11-08 | Mercado inicial apenas Binance **Spot**; sem margem, futuros ou alavancagem. | Menor risco; capital planejado ~USD 200. | Aprovada (Owner) | Instruções do projeto; [PROJECT_CONTEXT](PROJECT_CONTEXT.md) |
| D-002 | 2026-11-08 | **Offline primeiro.** Sem SDK Binance, chaves, endpoints privados ou rede no pacote `src/`; o CI verifica a fronteira. | Segurança; validar antes de conectar. | Aprovada (Owner) | [AGENTS.md](../AGENTS.md) |
| D-003 | 2026-11-08 | Zero depósito durante desenvolvimento. Demo/Testnet só com saldo virtual e autorização específica; capital real (~USD 200) só com autorização financeira separada. | Proteger capital; simulação ≠ autorização. | Aprovada (Owner) | [PROJECT_CONTEXT](PROJECT_CONTEXT.md) |
| D-004 | 2026-11-08 | Python 3.13 (núcleo, só stdlib) e React/TypeScript (UI). | Reuso do CODEX Trader; zero dependências de runtime no núcleo. | Aprovada | [TB-ARCH-001](architecture/TB-ARCH-001-INITIAL-ARCHITECTURE-AND-REUSE.md) |
| D-005 | 2026-11-08 | Preços/quantidades em `Decimal`; tempo em UTC; mercado 24/7. | Evitar erros de `float` e de sessão de bolsa. | Aprovada | [TB-003](implementation/TB-003-OFFLINE-MARKET-CORE.md) |
| D-006 | 2026-11-08 | **Reuso primeiro** (TB-REUSE-001): menor delta seguro, com SHA, licença, dependências e testes da origem registrados. | Não refazer o que já existe nem repetir estratégia rejeitada. | Aprovada (Owner) | [TB-REUSE-001](research/TB-REUSE-001-EXTERNAL-CODE-AND-RESULTS.md) |
| D-007 | 2026-11-08 | CODEX Trader é só referência: não é modificado, e sua governança/bloqueios não são importados. | Projetos independentes. | Aprovada (Owner) | Instruções do projeto |
| D-008 | 2026-11-08 | Vocabulário de estado distinto: DOCUMENTED, IMPLEMENTED, RUNTIME_VALIDATED, OPERATIONALLY_AUTHORIZED etc. | Não confundir teste, validação e autorização. | Aprovada | [AGENTS.md](../AGENTS.md) |
| D-009 | 2026-11-08 | Dados externos sempre carregam avisos de confiança (`UNVERIFIED_SIDECAR_ORIGIN`, `ASSUMED_AT_BAR_CLOSE_NOT_OBSERVED`) até haver autenticação independente. | Checksum local não autentica a fonte. | Aprovada | [TB-005-G](implementation/TB-005-G-BINANCE-PUBLIC-ARCHIVE-OFFLINE.md) |
| D-010 | 2026-11-08 | Fluxo Git: branch de tarefa → PR para `develop` (squash); `main` preservada. | Histórico auditável. | Aprovada | [AGENTS.md](../AGENTS.md) |
| D-011 | 2026-12-05 | CI roda em **todo** PR para `develop` (sem filtro de paths) e é obrigatório na proteção da branch; lint Python mínimo com `ruff` (`E9`, `F`). Arquivos de mercado (`*.zip`, `*.CHECKSUM`) ignorados pelo Git. | Impedir merge com CI vermelho; pegar imports/nomes quebrados que os testes não cobrem. | Aprovada (Owner, 2026-12-05) | PR TB-GOV-001 |
| D-012 | 2026-12-05 | Exceção à D-002: download **anônimo** de arquivos públicos de `data.binance.vision`, somente pela CLI `examples/collect_binance_spot_history.py` com `--allow-public-download`; `src/` continua sem rede (CI proíbe `urllib`/`http.client`). | Ampliar a base histórica com custódia por arquivo. | Aprovada (merge do PR #17 pelo Owner) | [TB-005-L](implementation/TB-005-L-PUBLIC-ARCHIVE-COLLECTOR.md) |
| D-013 | 2026-12-05 | Família EMA/SMA de cruzamento **arquivada** como candidata; não reotimizar sem hipótese nova documentada. | 2024: 271 de 365 folds negativos, −171,74 vs +11,93 do comprar-e-manter, perda antes dos custos. | Aprovada (Owner) | [TB-005-L resultado](validation/TB-005-L-BTCUSDT-1H-2024-COLLECTED-RESULT.md) |
