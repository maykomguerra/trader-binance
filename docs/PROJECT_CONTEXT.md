# Trader Binance — contexto persistente e continuidade

**Estado em 2026-11-08:** repositório privado `maykomguerra/trader-binance`; `main` e `develop`; Issue Mestre [#1](https://github.com/maykomguerra/trader-binance/issues/1). O HEAD em cada sessão deve ser consultado ao vivo, não copiado daqui.

## Produto

Plataforma própria e auditável para análise e trading automatizado de criptomoedas, inicialmente Binance **Spot**, sem futuros/margem/alavancagem. Inteligência e estratégias geram sinais; motor independente de risco determina veto; execução simulada e financeira somente após gates distintos. Dashboard deve diferenciar dados sintéticos, atrasados, observados e autorizados.

### Princípio financeiro do Architecture Owner

**Não adicionar dinheiro durante o desenvolvimento.** Após validação offline e autorização específica, testar robôs com saldo virtual em ambiente Demo/Spot Testnet compatível. Validar comportamento, desconexões, limites, perdas, taxas e estabilidade; lucro hipotético não é garantia de lucro real. Somente depois de aprovação técnica e **autorização financeira separada** considerar aporte real de aproximadamente USD 100 (D-053; antes USD 200).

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
5. [STATUS.md](STATUS.md) — estado atual e frente única; [DECISIONS.md](DECISIONS.md) — decisões vigentes.
6. Arquivos de código/teste e eventual contrato novo apenas conforme delta efetivamente necessário.

## Estado separado

O estado de cada entrega (documentação × código × runtime × autorização financeira) fica em **[STATUS.md](STATUS.md)**, a única página de estado. Resumo invariável: **nenhuma autorização financeira ou operacional foi concedida**; adaptador Binance, Risk independente, ledger e live não estão implementados.

## Critérios de arquitetura

- Python 3.13 e React/TS são **candidatos de reutilização**, não obrigação irrevogável; priorizar compatibilidade de contratos e testes.
- Adaptar simbolização e `Decimal`, quantidade fracionária, UTC, negociação 24/7, regras `tickSize`/`stepSize`/`minNotional` consultadas oficialmente somente em fase própria.
- Não misturar ambiente sintético com dados de exchange, nem confundir `Testnet` e `Demo Trading`.
- Dados históricos precisam de proveniência, causalidade e avaliação fora da amostra.
- Copiar seletivamente requer lista de arquivos, proveniência SHA, dependências, licenças e teste focal. O código do CODEX Trader tem partes documentadas e implementadas, mas **não** um bot pronto para executar ordens.

## Diretriz de reaproveitamento externo — TB-REUSE-001 (08/11/2026)

O Owner determinou que a plataforma deve **aproveitar implementações e lições documentadas de outros projetos**, evitando repetir esforços malsucedidos ou programar do zero componentes já resolvidos. Materializá-la no desenvolvimento é prioridade, mas não se deve confundir estudo publicado com fonte integrada ou estratégia financeiramente validada.

**Documento obrigatório quando o incremento envolver componentes existentes, estratégia, Risk, ledger, backtest ou conector:** [TB-REUSE-001 — matriz de fontes, provas e backlog](research/TB-REUSE-001-EXTERNAL-CODE-AND-RESULTS.md). Consultar antes de propor implementação, junto da [TB-001](architecture/TB-001-REUSE-INVENTORY.md) e da versão real de cada repositório no momento do trabalho.

**Política:** comparar reuso direto, adaptação e reimplementação; listar código/commit, testes, licenças/dependências e falhas conhecidas; preservar casos de teste úteis; documentar evidência de origem e validação no destino. Projetos com sucesso **técnico** podem fornecer código de simulação/risco ainda que suas estratégias não sejam rentáveis. Estratégias só serão candidatas a operação após custos, validação fora da amostra, forward e gates autorizados; nenhuma das pesquisadas foi aprovada para operação.

Histórico de checkpoints anteriores a 2026-12-05: [history/CHECKPOINTS.md](history/CHECKPOINTS.md).
