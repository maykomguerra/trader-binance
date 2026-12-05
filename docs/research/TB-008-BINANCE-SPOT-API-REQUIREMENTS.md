# TB-008 — Requisitos para operar via APIs Binance Spot

**Tipo:** pesquisa documental. **Estado:** `DOCUMENTED` (candidato). Não `RATIFIED`, não `IMPLEMENTED`, não `OPERATIONALLY_AUTHORIZED`.
**Data da pesquisa:** 2026-12-05. **Baseline:** `trader-binance/develop@9aa8e4d`.
**Escopo:** levantar o que o projeto precisa para operar via APIs oficiais da Binance (Spot), comparar Spot Testnet e Demo Mode e registrar restrições regionais. Nenhuma conexão, SDK, chave ou ordem foi criada.

## 1. Situação regional (Brasil)

| Item | Estado verificado | Fonte |
|---|---|---|
| Spot | Disponível; é a conta para onde os saldos de produtos encerrados foram movidos | criptonoticias, 2026-10-09 |
| Margem, empréstimos, Launchpool, Pool, Cloud Mining e outros | Encerrados para usuários brasileiros a partir de 2026-10-27 | idem |
| Derivativos | Não oferecidos no Brasil | idem; criptonoticias, 2026-10-27 |
| Tokens retirados | 22 pares deslistados em 2026-10-27 (ex.: USDE, ONE, ZIL, STORJ, RVN) | idem |
| Licença BCB (SPSAV) | Pedido protocolado em 2026-10-23 pela entidade BBrasil; **pendente** na data da fonte | criptonoticias, 2026-10-27 |
| Depósitos internacionais de maior risco | Retidos a partir de 2026-11-01 até declaração de origem | idem |

**Consequências para o projeto:** o escopo Spot-only já adotado está alinhado; universo de símbolos deve vir sempre de `exchangeInfo` (nunca de lista fixa), pois deslistagens regionais ocorrem; o resultado do pedido de licença é risco externo a reavaliar antes de qualquer autorização de capital real. A API em si não foi citada nas restrições; **não verificado** se há limitação de API específica para contas brasileiras.

## 2. Ambientes de teste: Spot Testnet × Demo Mode

| Critério | Spot Testnet | Spot Demo Mode |
|---|---|---|
| REST | `https://testnet.binance.vision/api` | `https://demo-api.binance.com/api` |
| WebSocket API | `wss://ws-api.testnet.binance.vision/ws-api/v3` | `wss://demo-ws-api.binance.com/ws-api/v3` |
| Streams | `wss://stream.testnet.binance.vision/stream` | `wss://demo-stream.binance.com/stream` |
| Conta | Login próprio em testnet.binance.vision | Exige conta Binance (chave criada dentro do Demo Trading) |
| Preços e livro | Independentes do mercado real | Semelhantes ao real (não idênticos) |
| Filtros, limites de IP e de ordens | Em geral iguais à produção | Iguais à produção |
| Funcionalidades | Às vezes recebe novidades antes da produção | Sempre igual à produção |
| Saldos | Virtuais; reset ~mensal sem aviso | Virtuais; reset pelo usuário na UI |
| `/sapi` | Indisponível | não verificado |

**Recomendação (proposta):** Testnet para testes de integração do conector (assinatura, filtros, ciclo de ordens, reconexão), por não depender da conta real. Demo Mode para a fase de paper trading supervisionado (Fase 5), por ter regras e preços mais próximos da produção. Ambos só com mandato específico do Owner e ordens exclusivamente virtuais. Nenhum dos dois prova rentabilidade real.

## 3. Autenticação e credenciais

- Tipos aceitos: **Ed25519 (recomendado pela Binance)**, RSA (2048–4096) e HMAC-SHA256 (desaconselhado, segredo compartilhado).
- Com Ed25519 a Binance recebe só a chave pública; a privada fica sob custódia do projeto.
- Permissões mínimas por fase: leitura apenas → negociação Spot só com autorização → **saque nunca habilitado**.
- Restrição da chave a IP fixo (exige servidor com IP estático na fase conectada).
- Segredos fora do Git, logs e relatórios (já previsto no `AGENTS.md`).

## 4. Mudanças recentes da API que afetam o design

- Fluxo `listenKey` de dados de usuário (REST e WS) desativado em 2026-02-20: usar `userDataStream.subscribe` na WebSocket API. Bibliotecas antigas que dependem de `listenKey` ficam inviáveis.
- Endpoints v1 legados (ping, time, klines, depth etc.) aposentados em 2026-03-25: usar `/api/v3`.
- `RAW_REQUESTS` 300.000 / 5 min (desde 2026-04-02); ordens/cancelamentos bem-sucedidos com peso 0, falhas mantêm o peso.
- Eventos `serverShutdown` no WebSocket: o cliente deve reconectar de forma limpa.
- Price Range Execution Rule (`executionRules`, `referencePrice`) desde 2026-03: possíveis rejeições adicionais a tratar.
- `quoteNotionalLimit` para compras anunciado (sem data); status `CANCEL_ONLY` de símbolo existe e deve bloquear novas ordens no Risk.

## 5. Requisitos consolidados por camada

1. **Dados públicos (sem chave):** arquivos históricos públicos (já cobertos por TB-005-G/I/J) e, quando autorizado, REST `/api/v3/klines`, `exchangeInfo` e streams de mercado.
2. **Regras de símbolo:** `PRICE_FILTER`, `LOT_SIZE`, `MIN_NOTIONAL/NOTIONAL`, status do símbolo; validar antes de qualquer ordem (alinhado ao backlog TB-006).
3. **Conector de execução (futuro):** assinatura Ed25519, controle de peso/rate limit, reconexão, idempotência via `newClientOrderId`, reconciliação de ordens com resultado incerto.
4. **Risk e ledger independentes (TB-006):** veto antes do conector, perda diária/drawdown, recusa por dado defasado, parada de emergência.
5. **Infraestrutura (futuro):** servidor de baixo custo com IP fixo, banco de dados, cofre de segredos, relógio sincronizado (`recvWindow`).

## 6. Pendências do Owner (não bloqueiam trabalho offline)

- Confirmar conta Binance verificada.
- Decidir qual ambiente virtual usar primeiro (recomendado: Testnet).
- Autorização específica, futura e separada, para qualquer conexão com chave.

## Fontes

- [CHANGELOG Binance Spot API](https://developers.binance.com/docs/binance-spot-api-docs)
- [Tipos de chave de API](https://developers.binance.com/docs/zh-CN/binance-spot-api-docs/faqs/api_key_types)
- [Spot Testnet — General Info](https://developers.binance.com/docs/binance-spot-api-docs/testnet/general-info)
- [Spot Demo Mode — General Info](https://developers.binance.com/docs/binance-spot-api-docs/demo-mode/general-info)
- [Binance limita serviços e retira 22 tokens no Brasil (2026-10-09)](https://www.criptonoticias.com/regulacion/binance-limita-servicios-retira-22-tokens-brasil/)
- [Binance solicita autorização ao BCB (2026-10-27)](https://www.criptonoticias.com/regulacion/binance-autorizacion-exchange-regulado-brasil/)
