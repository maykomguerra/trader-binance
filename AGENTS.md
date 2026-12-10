# Trader Binance — instruções de continuidade para agentes

**Papel:** roteador operacional leve. Não é contrato financeiro, freeze arquitetural ou autorização de implementação/negociação.

## Entrada em toda nova sessão

1. Consulte [Painel Mestre #1](https://github.com/maykomguerra/trader-binance/issues/1) e confira os HEADs remotos atuais de `trader-binance/develop` e, se houver reuso, de `codex-trader/develop`.
2. Leia [Project Context](docs/PROJECT_CONTEXT.md) e apenas os documentos necessários à tarefa: [Arquitetura TB-ARCH-001](docs/architecture/TB-ARCH-001-INITIAL-ARCHITECTURE-AND-REUSE.md) e [Inventário TB-001](docs/architecture/TB-001-REUSE-INVENTORY.md).
3. Identifique a **única frente READY** e diferencie entregas `DOCUMENTED`, `RATIFIED`, `PUBLISHED`, `FROZEN`, `IMPLEMENTED`, `RUNTIME_VALIDATED`, `OPERATIONALLY_AUTHORIZED`.
4. Consulte a [Issue #11 do CODEX Trader](https://github.com/maykomguerra/codex-trader/issues/11), [Authority Registry](https://github.com/maykomguerra/codex-trader/blob/develop/docs/architecture/AUTHORITY_REGISTRY.md) e [Governance Index](https://github.com/maykomguerra/codex-trader/blob/develop/docs/architecture/GOVERNANCE_INDEX.md) **somente para interpretar o componente de origem**. São autoridade do CODEX Trader, **não** do Trader Binance.
5. Reaproveite evidências e testes existentes quando relevantes; não refaça gates passados sem divergência material. Não use ZIP, chat ou README como autoridade normativa.

**Estado atual e frente única:** [docs/STATUS.md](docs/STATUS.md). **Decisões vigentes:** [docs/DECISIONS.md](docs/DECISIONS.md). Histórico antigo de checkpoints: [docs/history/CHECKPOINTS.md](docs/history/CHECKPOINTS.md) (só consultar se necessário).

## Hierarquia e execução

- Architecture Owner: decisões arquiteturais e financeiras finais, ampliação de permissões e autorizações operacionais.
- Agentes de IA (ChatGPT, Codex, Claude): análise, planejamento, documentação e execução de código **somente em escopo aprovado**; não decidem políticas de Risk nem autoridade de corretora, e não concedem permissões a si mesmos.
- Git/CI: preservam e reproduzem evidências; não autorizam negociação.

**Delegação registrada em 2026-11-08:** planejamento e documentação do **Trader Binance** estão autorizados. Não estender automaticamente a permissão a conexão de corretora, SDK de negociação, envio/cancelamento de ordens, portfólio financeiro real, Risk operacional, paper/demo trading conectado ou live. Nenhuma alteração no CODEX Trader é autorizada por este mandato.

**Delegação ampliada em 2026-12-06 (D-024):** o agente decide sozinho a pesquisa offline (estudos, dados públicos, pré-registros, merge de PRs de pesquisa com CI verde). Conexão autenticada, Testnet/Demo, ordens, capital real e abertura do juiz 2025–2026 continuam exclusivos do Owner.

## Segurança: não negociável

1. **Zero depósito real durante desenvolvimento/testes.** Offline primeiro; Binance Demo/Spot Testnet apenas se disponível e após autorização específica de integração e ordens exclusivamente virtuais.
2. Não instalar/importar SDK da Binance nem usar chaves, contas, endpoints privados ou negociar por inferência. Nenhuma conexão a serviço externo por default.
3. Estratégia e agentes de IA não substituem risco independente ou autorização do Owner.
4. Evidência de corretora != saldo verdadeiro; sinal != ordem; teste ≠ validação runtime; validação demo ≠ autorização live.
5. Segredos jamais são incluídos em Git, relatórios, logs ou anexos. Verifique dependências e licenças antes de copiar código.

## Reuso e entregas

- Origem exata: `codex-trader` em SHA verificado; registre path, blob, testes, dependências e modificações. Nunca importar contratos congelados/atestação/infraestrutura IBKR em bloco.
- Destino: branch candidata do `trader-binance`, PR de revisão para `develop` conforme escopo; preservar `main`. Não presumir merge nem proteção já configurada.
- Relatar: `TAREFA / BASELINE / O QUE FOI REUTILIZADO / DELTA / COMMITS-TESTES-CI / STATUS / LIMITES / PRÓXIMO PASSO ÚNICO`.
- Marcar [x] na Issue #1 apenas quando a entrega correspondente estiver verificável; conclusão documental não significa implementação.
- Economize tokens e verificações. A próxima atividade deve avançar o produto.


## Reutilização externa obrigatória — TB-REUSE-001

**Diretriz documental do Owner, 2026-11-08:** antes de criar novo algoritmo, simulador, Risk, ledger, monitoramento ou conector, consultar [TB-REUSE-001](docs/research/TB-REUSE-001-EXTERNAL-CODE-AND-RESULTS.md), [TB-001](docs/architecture/TB-001-REUSE-INVENTORY.md) e código existente no Trader Binance/CODEX Trader no HEAD atual. Escolher o **menor delta seguro**: reuso direto, adaptação, referência ou reimplementação somente quando justificada. Registrar SHA de origem, arquivo, licença, dependências, defeitos conhecidos, testes a portar e aceite no destino. Não repetir estratégia rejeitada sem hipótese nova e documentada.

Não tomar estrelas, CI ou lucro histórico alegado como prova de rentabilidade. Rejeitar look-ahead/repaint, backtest sem custos e parâmetros incompatíveis com Spot ~USD 100 (D-053). Componentes externos no estudo são **candidatos**, não licença para copiar código sem escopo de implementação e nem autoridade operacional.

## Ciclo de uma tarefa

**Pronta para começar (Definition of Ready):** objetivo, estado inicial verificável, reuso previsto, critérios de aceite, testes e permissões/restrições escritos (no PR ou no documento da fatia). Uma frente por vez.

1. Explorar o código e documentos relevantes sem alterar nada.
2. Propor o plano quando a mudança não for trivial; aguardar o Owner se tocar arquitetura, permissões ou dinheiro.
3. Implementar em fatia pequena, com testes.
4. Verificar localmente (comandos abaixo) e abrir PR para `develop` usando o template.
5. Após o merge: atualizar [docs/STATUS.md](docs/STATUS.md), marcar o item no Painel #1 e, se houve decisão nova, [docs/DECISIONS.md](docs/DECISIONS.md).

**Pronta (Definition of Done):** CI verde, critérios de aceite atendidos, limites declarados, STATUS atualizado. "Pronto" nunca significa autorizado para operar.

## Comandos

```bash
# Núcleo Python (raiz; PowerShell: $env:PYTHONPATH = "src")
PYTHONPATH=src python -m unittest discover -s tests -p "test_*.py"
ruff check src tests examples

# UI
cd frontend && npm ci && npm run typecheck && npm run test:ci && npm run build
```

Arquivos de mercado reais (`*.zip`, `*.CHECKSUM`, CSVs consolidados) ficam fora do Git; nunca usar `git add .` com eles na pasta.
