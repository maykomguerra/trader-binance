# TRADER BINANCE — Arquitetura inicial, reuso e validação sem capital real

**ID:** TB-ARCH-001  
**Status:** PROPOSTA TÉCNICA DOCUMENTADA — não ratificada como contrato congelado; implementação não iniciada  
**Data:** 2026-11-08  
**Repositório de destino:** `maykomguerra/trader-binance` (branch `develop`)  
**Fonte de reuso:** `maykomguerra/codex-trader`, `develop@a6809d9ad175c0f331bfe0658082c8230fe7881e`  
**Controle:** [Painel Mestre Trader Binance #1](https://github.com/maykomguerra/trader-binance/issues/1)  
**Prioridade ativa:** TB-001 — inventário/reuso (não iniciar importação ainda)

> Este documento organiza decisões de produto já expressas pelo Architecture Owner e propostas técnicas a serem verificadas. Não transporta ADR, contrato, attestation, freeze ou autorização do CODEX Trader. Não representa código implementado, certificação de teste ou autorização para paper/live trading.

## 1. Objetivo e responsabilidade

Construir plataforma própria para trading automatizado de criptoativos, inicialmente **Binance Spot**, sem margem, futuros ou alavancagem. Estratégias quantitativas, agentes de IA e ferramentas de pesquisa podem gerar sinais e recomendações; decisões financeiras dependem de validação independente de risco e das permissões de ambiente. Architecture Owner conserva autoridade final, ChatGPT coordena arquitetura, Codex implementa tarefas específicas autorizadas.

**Diretriz expressa do Owner (2026-11-08):** todos os testes devem ocorrer sem adicionar dinheiro; somente após resultados satisfatórios considerar depósito real e operação real, sujeitos a autorização operacional **separada e expressa**. Capital de referência eventual: aproximadamente USD 200, não orçamento executável.

## 2. Estado comprovado e limites

- Trader Binance possui GitHub privado, `main` e `develop`, ambas originadas do commit `ec6bd25a974b367607209ab11ad08b52849e89a4`; Painel Mestre #1 aberto.
- Nenhum backend, frontend, conector, teste de trading, estratégia ou risco do Trader Binance foi implementado por esta atividade.
- No CODEX Trader, foram verificados na fonte do SHA fixado: `src/codex/core/runtime.py`, `market_data.py`, `data_quality.py`, `sqlite_storage.py`, `feature_engine.py`, `frontend/src/pages/DashboardPage.tsx`, `frontend/src/pages/ScreenerPage.tsx`, `frontend/package.json` e `docs/PROJECT_CONTEXT.md`.
- Fonte de governança para **interpretar apenas o projeto de origem**: [Authority Registry](https://github.com/maykomguerra/codex-trader/blob/develop/docs/architecture/AUTHORITY_REGISTRY.md), [Governance Index](https://github.com/maykomguerra/codex-trader/blob/develop/docs/architecture/GOVERNANCE_INDEX.md), [Continuity Policy](https://github.com/maykomguerra/codex-trader/blob/develop/docs/architecture/AUTHORITY_PERSISTENCE_AND_CONTINUITY_POLICY.md) e [Issue #11](https://github.com/maykomguerra/codex-trader/issues/11).
- `PROJECT_CONTEXT.md` da origem distingue componentes implementados/congelados e funcionalidades financeiras ausentes. Especificamente, não autoriza Risk, OrderIntent, paper execution ou live trading. Não transformar esse histórico em autorização no destino.

## 3. Arquitetura alvo (design, não implementação)

```text
         Dashboard React/TypeScript (observação + controles administrativos futuros)
                                |
                        API de leitura futura
                                |
       Market Data / Provenance / Qualidade / Histórico (offline primeiro)
                                |
           Feature Engine / Indicators / Research / Strategy
                                |
                      Signal / Decision proposta
                                |
                 RISK INDEPENDENTE — veto obrigatório
                                |
                 Simulation Execution Boundary
                                |
         Ledger de simulação / eventos / auditoria / replay
                                |
     Adapters segregados por ambiente: OFFLINE -> TESTNET/DEMO -> LIVE [BLOQUEADO]
```

Separar plano de pesquisa, geração de sinais, risco, execução e estado contábil. Dados não confiáveis não promovem decisões. Toda estratégia deve operar com proveniência temporal e evitar look-ahead bias. A execução real não será instanciável por defaults de desenvolvimento; mais tarde exigirá autorização independente, configuração e credenciais segregadas. Nenhum agente pode alterar permissões, cancelar veto do risco ou movimentar valores.

### Módulos alvo

| Camada | Conteúdo futuro | Padrão inicial |
| --- | --- | --- |
| `core` | eventos, estado, contratos de domínio, relógio UTC, identidade e erros | Determinístico; sem broker I/O |
| `market` | dados de mercado, qualidade, identificador de par, histórico, adaptador | Fixtures locais primeiro |
| `features` / `strategies` | EMA/SMA, specs, indicadores, sinais, avaliação | Separados de execução |
| `backtest` | replay, custos, latência, slippage, fills simulados | Sem conexão/ordens |
| `risk` | limites e veto de ordens propostas | Independente de agentes de estratégia |
| `portfolio` | posição e caixa simulados, ledger, conciliação futura | Evidência != saldo confiável |
| `execution` | portas de execução segregadas; simulação somente até novo mandato | Sem implementação live |
| `persistence` | eventos duráveis, consultas, trilha de evidências | SQLite é candidato |
| `frontend` | dashboard, screener, pesquisa, transparência de dados e estados | React + TS, leitura inicial |
| `integrations` | conectores Binance Spot separados por ambiente | Nenhum adaptador autorizado agora |

## 4. Matriz preliminar de reuso — TB-001

Classificação restrita ao código amostrado no SHA de origem: **candidato**, não cópia aprovada.

| Origem | Evidência observada | Direção proposta | Verificação pendente |
| --- | --- | --- | --- |
| `core/runtime.py`, `core/events.py`, `core/event_bus.py` | Runtime event-driven, persistência antes de dispatch e falha explícita na documentação/código | Estudar adaptação seletiva | Grafo de dependências, testes, identidade de eventos |
| `core/market_data.py`, `core/data_quality.py` | Dados `float`, volume `int`; qualidade por tipo e temporalidade | Adaptar para Spot, não copiar inalterado | `Decimal`, quantidade fracionária, UTC e streams |
| `core/sqlite_storage.py` | Persistência SQLite de evento/estado com hash e contratos | Potencial reuso importante | Protocolo, codecs, transações e testes |
| `core/feature_engine.py` | Feature engine com `Decimal`, causalidade e proveniência | Forte candidato a adaptação | Kernels, interfaces e testes de causalidade |
| `core/ema_sma_close_alignment_strategy.py` | Path e testes existentes; leitura de conteúdo ainda pendente | Avaliar após inspeção | Semântica do sinal e viés de mercado |
| `frontend/src/pages/DashboardPage.tsx` | Página React exibindo estado sintético e ausência de rede | Reutilizar padrões de UI | Interfaces, componentes e aderência visual |
| `frontend/src/pages/ScreenerPage.tsx` | Filtros, projeção e diagnósticos explícitos | Forte candidato a adaptação | Contratos de DTO e tipos de ativos |
| `frontend/package.json` | React/TS/Vite/Vitest presentes | Reutilizar estrutura após avaliação | Licenças de dependências, lockfile, build |
| Módulos IBKR / F02 / OLR1 e contratos congelados | Escopo de domínio corretora e governança de origem | **Não importar diretamente** | Sem autorização de execução/acesso |
| Risco, execução, simulador e ledger confiável do Trader Binance | Não implementados no destino | Projetar como módulos novos e independentes | Revisão de domínio e validação futura |

Antes de qualquer cópia, estabelecer **lista exata de arquivos**, dependências transitivas, origem por SHA/blob, licença/propriedade, alterações necessárias, contrato de interfaces e critérios de aceite. Não duplicar automaticamente o repositório inteiro, nem usar ZIP antigo como fonte normativa. Reuso do mesmo proprietário não elimina cuidados com terceiros, licenças e atribuições.

## 5. Particularidades Binance Spot

- Avaliar `symbol` e `exchangeInfo`, filtros de quantidade/preço/nocional, precisão e arredondamento com `Decimal`; não usar `float` para saldos, quantidades ou cálculos de ordem.
- Cripto opera 24/7, com timestamp UTC; parametrizar qualidade temporal por tipo de stream, origem e cenário, sem defasagem global fixa.
- Avaliar limites/pesos de API, desconexão, reconexão, relógio, eventos duplicados e estado incerto de ordens.
- Conta demo e Testnet são ambientes distintos, não equivalentes a mercado real. Disponibilidade regional e interface de API precisam ser confirmadas antes de qualquer integração.
- O fato de uma ferramenta própria usar API não deve ser confundido com recursos de bots nativos da interface Binance.

Referências oficiais para próxima análise documental, sem conectar conta:
- [Documentação Binance](https://developers.binance.com/en/docs/introduction)
- [Testnet Spot — suporte Binance](https://www.binance.com/pt-BR/support/faq/detail/ab78f9a1b8824cf0a106b4229c76496d)
- [Demo Trading — suporte Binance](https://www.binance.com/pt/support/faq/detail/9be58f73e5e14338809e3b705b9687dd)

## 6. Etapas e limites de autorização

1. **TB-001 — inventário seletivo e elegibilidade de reuso:** inspecionar código relevante e testes no SHA exato; entregar matriz `copiar/adaptar/não usar` e prioridade. **Frente ativa.**
2. **Fundação offline:** somente após escopo de implementação aprovado, construir/portar componentes mínimos e painel com dados sintéticos; provas unitárias focais.
3. **Histórico e simulação:** replay causal, custos, taxa, slippage, limites e registros de desempenho reproduzíveis.
4. **Risco e estado financeiro simulados:** avaliação independente de permissões, saldo, posições, erro, falhas e kill switch.
5. **Testnet/Demo API (solicitando autorização específica):** conexão técnica segregada e ordens exclusivamente virtuais. Testar reinícios, dados divergentes, regras de símbolo, credenciais de teste e condições adversas; nunca usar chaves reais.
6. **Aceite prolongado:** métricas definidas previamente; sucessos de teste não demonstram rentabilidade futura.
7. **Produção real:** somente decisão explícita e separada do Owner após evidência completa; sem data prevista ou ativação automática.

**Proibições atuais:** source import/edit, instalar SDK, conexões Binance autenticadas, ordens (inclusive virtuais), movimentação financeira, alteração do repositório CODEX Trader, declarar freeze/ratificação técnica, implementar Risk ou live por inferência. Qualquer uma exige autorização de escopo apropriada.

## 7. Critério de conclusão da TB-001

- Comparação por arquivo de origem com SHA, dependências, interfaces, testes e situação exata de implementação;
- Relatório curto priorizado: reutilizar/adaptar/refazer/adiar e justificativas;
- Definição de primeiro recorte funcional offline incluindo frontend e core, sem binance network I/O;
- Sem código copiado durante TB-001;
- Atualização da Issue #1 com evidência; a documentação deste arquivo, isoladamente, **não conclui TB-001**.

## 8. Protocolo de continuidade

Antes de nova atividade: verificar `trader-binance/develop` remoto e Issue #1, depois consultar somente as dependências pertinentes no CODEX Trader. Uma tarefa principal por vez. Estados separados: `PROPOSED`, `DOCUMENTED`, `OWNER_RATIFIED`, `PUBLISHED`, `FROZEN`, `IMPLEMENTED`, `RUNTIME_VALIDATED`, `OPERATIONALLY_AUTHORIZED`. Toda entrega deve indicar links/SHAs reais e itens não realizados. Não reabrir verificações encerradas sem divergência material.

## Adendo de continuidade — pesquisa externa de reutilização (08/11/2026)

Este é um adendo **posterior** à proposta original TB-ARCH-001; não altera retroativamente seus estados ou alegações históricas. TB-002 e TB-003 já foram integradas à `develop`, segundo [Painel Mestre #1](../../issues/1). A prioridade vigente passa a ser TB-004, sem comunicação externa. Para módulos posteriores, consultar o [TB-REUSE-001](../research/TB-REUSE-001-EXTERNAL-CODE-AND-RESULTS.md), que seleciona reuso externo verificável em backtesting, validação, Risk, ledger, OMS, recuperação e UX.

**Direção proposta, não congelada ou implementada:** preservar contratos offline próprios e módulos já existentes; preferir o menor porte de arquivo/testes a substituir frameworks inteiros. Antes de qualquer integração, verificar licença, dependências transitivas, SHAs, incompatibilidades de preço/quantidade, condições de mercado e testes no destino. O sucesso de engenharia de um módulo não promove estratégias para operação real. As propostas TB-005 a TB-008 no TB-REUSE-001 são backlog e não substituem a frente única TB-004.
