# TB-008-A — Binance somente leitura: dados públicos e filtros verificados (plano)

**Tipo:** plano de fatia (Definition of Ready). **Estado:** `DOCUMENTED`. Não `IMPLEMENTED`, não `OPERATIONALLY_AUTHORIZED`.
**Data:** 2026-12-07. **Baseline:** `trader-binance/develop@ab67fc0`.
**Mandato:** o Owner aprovou em 2026-12-07 preparar a TB-008 **somente leitura**: dados públicos e verificação real dos filtros (`exchangeInfo`) para a corretora simulada. Sem credenciais, ordens, endpoints privados ou ampliação de permissões além do que está escrito na D-044.

## 1. Objetivo

Trocar os filtros escritos à mão da corretora simulada (TB-011-C) por filtros lidos do `exchangeInfo` público da Binance Spot, com proveniência (URL, `serverTime`, SHA-256 da resposta), e emitir um relatório de diferenças declarado × real. É o primeiro pedaço do adaptador TB-008 e o pré-requisito do paper trading para frente.

## 2. Estado inicial verificável

| Item | Estado em `develop@ab67fc0` |
| --- | --- |
| Filtros da corretora simulada | [`config/binance_spot_filters_declared.json`](../../config/binance_spot_filters_declared.json), `verified_against_exchange: false`; `load_declared_filters` recusa `true` |
| Conferência manual | [TB-011-C public check](../validation/TB-011-C-DECLARED-FILTERS-PUBLIC-CHECK.md): snapshot de 2026-10-20, só `MARKET_LOT_SIZE.maxQty` diverge (declarado mais restritivo) |
| Rede | D-002: `src/` sem rede (CI proíbe `urllib`/`http.client`). D-012: única exceção é download anônimo de `data.binance.vision` pela CLI do coletor, com `--allow-public-download` |
| Requisitos Binance | [TB-008 requisitos](../research/TB-008-BINANCE-SPOT-API-REQUIREMENTS.md): universo e filtros sempre de `exchangeInfo`, nunca de lista fixa |
| Acesso desta nuvem | Proxy recusa `data-api.binance.vision`, `api.binance.com` e `data.binance.vision` (HTTP 403, testado em 2026-12-07). A coleta real roda na máquina do Owner |

## 3. O que será reaproveitado

- `paper_broker.py`: `SymbolFilters`, `PriceFilter`, `LotFilter`, `NotionalFilter`, `SymbolStatus` (já inclui `CANCEL_ONLY`, `BREAK`, `HALT`, `END_OF_DAY`) e `DeclaredFilters` com SHA-256 do arquivo.
- `examples/collect_binance_spot_history.py`: padrão de GET anônimo com host fixo, sem redirecionamento, sem cookies/cabeçalhos de autenticação, limite de bytes e opt-in explícito por flag.
- `public_archive_collector.py`: gravação sem sobrescrever e recibo com SHA-256.
- CODEX Trader: nada (não há componente Binance lá).

## 4. Mudanças

1. **`src/trader_binance/exchange_info.py`** (sem rede, só stdlib): valida o formato da resposta `exchangeInfo`, extrai por símbolo `status`, `PRICE_FILTER`, `LOT_SIZE`, `MARKET_LOT_SIZE`, `NOTIONAL` (e `MIN_NOTIONAL` legado, se aparecer) para os mesmos tipos da corretora simulada; compara com o arquivo declarado e classifica cada campo como `EQUAL`, `DECLARED_STRICTER`, `DECLARED_LOOSER` ou `MISSING`; filtros desconhecidos são listados, nunca ignorados em silêncio.
2. **Snapshot verificado** `TB-VERIFIED-SPOT-FILTERS/v1`: mesmos campos do declarado, mais `verified_against_exchange: true`, URL, `serverTime`, horário de recebimento e SHA-256 da resposta bruta. Novo `load_verified_filters` (o loader declarado continua recusando `true`). O arquivo declarado **não muda**, para preservar o SHA `cea297…` e a retomada das execuções de 2024.
3. **`paper_loop.py`/`paper_report.py`**: `filters_verified_against_exchange` passa a vir do arquivo carregado, em vez da constante `false`. O snapshot usa os valores da corretora; um `DECLARED_LOOSER` ou símbolo ausente marca o relatório como falho (saída 2), porque simulações feitas com o arquivo declarado podem ter aceitado ordens que a corretora recusaria. Status desconhecido falha fechado.
4. **CLI `examples/fetch_binance_exchange_info.py`**: exige `--allow-public-market-data`; GET anônimo somente em `https://data-api.binance.vision` (host só de dados de mercado, sem endpoints de conta), somente nos caminhos `/api/v3/exchangeInfo` e `/api/v3/time`; sem redirecionamento, sem chave, sem assinatura, sem WebSocket; grava resposta bruta, snapshot e relatório de diferenças em pasta nova, sem sobrescrever; mede a diferença de relógio local × `serverTime`.
5. **CI**: a fronteira de `src/` continua igual; novo teste garante que a CLI não contém `X-MBX-APIKEY`, `signature`, `/sapi`, `/api/v3/order`, `/api/v3/account`, `userDataStream` nem outro host.

Fora desta fatia: velas por REST (`/api/v3/klines`), WebSocket, Testnet/Demo, chaves e qualquer ordem. Velas para paper trading para frente continuam vindo dos arquivos públicos (D-012); REST de velas fica para uma TB-008-B, se fizer falta.

## 5. Critérios de aceite

1. Com uma resposta-fixture no formato oficial, o relatório reproduz a conferência manual de 2026-10-20: tudo igual, menos `MARKET_LOT_SIZE.maxQty` como `DECLARED_STRICTER`.
2. Símbolo `CANCEL_ONLY`, `BREAK` ou ausente no snapshot faz a corretora simulada recusar a ordem com motivo.
3. A CLI recusa host ou caminho fora da lista, redirecionamento, HTTP ≠ 200, resposta maior que o limite e JSON fora do formato, sem gravar nada parcial.
4. O arquivo declarado e seu SHA-256 não mudam; as execuções de 2024 retomam byte a byte.
5. Rodada real na máquina do Owner: snapshot de BTCUSDT e ETHUSDT gravado com SHA-256 e `serverTime`, relatório registrado em `docs/validation/` (aí o estado vira `RUNTIME_VALIDATED`, só leitura).

## 6. Testes

Unitários com `unittest` e fetch injetado (sem rede): parsing, comparação campo a campo, falha fechada em `DECLARED_LOOSER`, status não `TRADING`, recusas da CLI (host, caminho, redirect, tamanho, formato), não sobrescrever, `filters_verified_against_exchange` refletido no resumo e no relatório. Suíte completa e `ruff` como no `AGENTS.md`.

## 7. Permissões e restrições

- **D-044 (proposta neste PR):** amplia a D-012 só para GET anônimo de `/api/v3/exchangeInfo` e `/api/v3/time` em `data-api.binance.vision`, pela CLI com opt-in. Vale com o merge deste PR pelo Owner.
- Continua proibido: SDK da Binance, chaves (inclusive só leitura), endpoints privados ou `/sapi`, Testnet/Demo, WebSocket, ordens, saldo real, rede dentro de `src/`. Mudar qualquer item exige decisão expressa do Owner.
- Verificar filtros não autoriza operar; não muda o veredito de nenhuma estratégia.

## 8. Execução local depois do merge

A nuvem não alcança a Binance. Depois do merge do PR de implementação, no PowerShell, na raiz do repositório:

```powershell
$env:PYTHONPATH = "src"
python examples/fetch_binance_exchange_info.py --allow-public-market-data `
  --symbols BTCUSDT ETHUSDT --out C:\TraderBinanceData\exchange-info\2026-12-07
```

A saída e os três arquivos gerados (resposta bruta, snapshot e relatório) viram a evidência da TB-008-A.

## 9. Resultado esperado

Corretora simulada com filtros reais e rastreáveis, relatório de divergências repetível a cada dia e a primeira peça do adaptador TB-008 pronta, sem nenhuma credencial ou ordem.
