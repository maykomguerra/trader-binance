# TB-011-C — Corretora simulada (paper broker)

**Estado: IMPLEMENTED (só dados sintéticos, offline).** Fatia TB-011-C do [plano TB-011](../architecture/TB-011-PLATFORM-BUILD-PLAN.md). Não liga estratégia, não muda limite da D-018 nem o capital virtual da D-037. Sem Binance, SDK, credenciais, rede, ordens reais ou dados de 2025–2026.

## Definição da fatia

| Item | Conteúdo |
| --- | --- |
| Objetivo | Contrato de execução (`ExecutionPort`) que um futuro adaptador Testnet/Demo implementaria sem mudar o resto, e sua implementação offline `SimulatedSpotBroker`. |
| Estado inicial | `develop` em `00cd88b` (PR #61); ledger TB-011-B mergeado. |
| Reaproveitado | `FinancialLedger` (TB-011-B), `RiskEngine`/`RiskDecision`/`SymbolRules` (TB-007-A), `CostAssumptions` (TB-005-B), `Candle` (TB-003), padrão de cadeia SHA-256 do ledger. Externos do TB-REUSE-001 (trade-lab `clientorder.py`/`order_state.py`, MIT) só como referência de padrão; nenhum código copiado. |
| Aceite | Nenhuma quantidade arredondada para cima; ordem abaixo do mínimo recusada com motivo; ordem repetida com o mesmo `client_order_id` não executa duas vezes; o fill vira evento no ledger. |
| Restrições | Só stdlib, sem rede (D-002, D-004); filtros declarados em arquivo, nunca buscados da API. |

## O que foi feito

`src/trader_binance/paper_broker.py`:

- **Filtros declarados** em [`config/binance_spot_filters_declared.json`](../../config/binance_spot_filters_declared.json) (BTCUSDT, ETHUSDT): status do símbolo, `PRICE_FILTER`, `LOT_SIZE`, `MARKET_LOT_SIZE`, `NOTIONAL`, taxa 10 bps e slippage 5 bps. Nomes de campos e regras seguem a documentação pública da Binance Spot (páginas *Filters* e *Enums*); os números por símbolo foram escritos à mão e **não** vêm do `exchangeInfo`. O arquivo é obrigado a declarar `verified_against_exchange: false`; o SHA-256 do arquivo acompanha cada execução. Conferência em 2026-12-07 contra o `exchangeInfo` público ([resultado](../validation/TB-011-C-DECLARED-FILTERS-PUBLIC-CHECK.md)): tick, step e mínimos conferem; só `MARKET_LOT_SIZE.maxQty` diverge, com o declarado mais restritivo, e foi mantido. `SymbolFilters.to_risk_rules()` dá ao motor de risco os mesmos mínimos, para risco e corretora nunca discordarem.
- **Ligação com o risco:** `submit(intent, risk)` exige a `RiskDecision`. Compra só com `ENTRY` aprovada ou reduzida e quantidade ≤ aprovada; venda só com saída aprovada. Decisão ausente, de outro evento, recusada ou já usada por outra ordem vira `REJECTED` com motivo e fica no log.
- **Validação sem ajuste:** só `TRADING` aceita ordem nova (`CANCEL_ONLY`, `HALT`, `BREAK`, `END_OF_DAY` só permitem cancelar); preço (mín., máx., tick) para LIMIT; quantidade (mín., máx., passo) e `MARKET_LOT_SIZE` para MARKET; nocional mínimo e máximo (em MARKET pelo preço de referência da decisão, como a Binance usa o preço de referência/médio). A corretora nunca arredonda nem redimensiona: quem arredonda (sempre para baixo) é o motor de risco.
- **ID determinístico:** `client_order_id = "tb-" + SHA-256(run, símbolo, lado, evento de origem, instante da decisão)[:32]`, no formato da Binance. Reenviar a mesma ordem devolve o registro existente; o mesmo ID com conteúdo diferente levanta `ClientOrderIdConflict` e não grava nada.
- **Estados** `NEW → FILLED | REJECTED | EXPIRED | CANCELED`. MARKET executa inteira na abertura da próxima vela com slippage adverso e taxa em USDT. LIMIT só IOC (sem livro): executa se a abertura com slippage alcança o limite, senão `EXPIRED`. Vela seguinte ausente ou atrasada (mais de 1 min) → `EXPIRED` com `NO_EXECUTABLE_BAR`: sem preço de execução, fica em caixa. Falta de caixa ou de saldo na hora do fill → `REJECTED`.
- **Ledger e log de ordens:** cada fill é um `FILL` no ledger com `order:<client_order_id>` no motivo e o stop da decisão de risco anexado. Cada mudança de estado é uma linha de um log append-only encadeado por SHA-256 (fsync com arquivo). `SimulatedSpotBroker.open` reconstrói as ordens relendo o log e reconcilia ordens `NEW` que o ledger já mostra executadas, então uma queda entre as duas escritas não executa de novo.
- **Injeção de falhas (testes):** vela ausente, resposta desconhecida no envio (ordem aceita, confirmação perdida) e rejeição forçada da corretora.

## Testes

`tests/test_paper_broker.py` (22): arquivo declarado e recusa de arquivo que se diz verificado; ID determinístico; fluxo entrada → fill → marcação → saída → fill com conservação do ledger; nenhum arredondamento para cima; recusa abaixo do mínimo (nocional e quantidade); conta de 200 USDT barrada pelo mínimo de ordem no motor de risco; máximo de `MARKET_LOT_SIZE`; nenhum caminho sem decisão aprovada; uma decisão por ordem; mesma ordem duas vezes executa uma; conflito de ID não grava; confirmação perdida e reenvio executam uma vez; status sem negociação e cancelamento em `CANCEL_ONLY`; símbolo desconhecido; `PRICE_FILTER` e LIMIT IOC; vela ausente, atrasada e fim dos dados; rejeição forçada e caixa insuficiente; reabrir reconstrói estado idêntico; queda entre ledger e log reconciliada; log adulterado recusado.

Núcleo: 431 testes OK; `ruff check src tests examples research` OK.

## Limites

`DECLARED_FILTERS_UNVERIFIED` (verificação oficial é da TB-008), `NO_PARTIAL_FILLS_NO_BOOK` (sem livro, spread ou impacto; slippage fixo), `QUOTE_ASSET_FEES_ONLY`, `LONG_ONLY_SPOT`, `LIMIT_IOC_ONLY`, `NO_LOOP_YET` (o loop vela a vela com kill switch é a TB-011-D), `NO_TRADING_AUTHORIZATION`.
