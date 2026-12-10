# TB-RES-010 — Nova direção estratégica depois da S1

**Tipo:** pesquisa documental e proposta de direção. **Estado:** `DOCUMENTED` (proposta; nada implementado nem rodado).
**Data:** 2026-12-10. **Baseline:** `trader-binance/develop@1d38688`.
**Não muda:** D-001, D-034, D-053, o TB-016-A em curso nem o N (91). Nenhuma permissão financeira, credencial, conexão ou ordem.

## 1. Resposta curta

1. **Parar de procurar sinal no histórico por enquanto.** Doze famílias foram testadas e reprovadas (P1–P5, D1, D1b, D2, D4, H1, F1, F2), o carry C1 passou nos portões mas falhou no juiz, e a S1 morreu no portão de dado. Todas usam preço ou funding de BTC/ETH em 2020–2024, janela já muito gasta. Outra família agora teria expectativa baixa e aumentaria o N.
2. **Recomendação: TB-019, prontidão operacional sem capital.** Tratar o Trader Binance como **infraestrutura** que já existe offline (ledger, corretora simulada, motor de risco, kill switch, paper trading para frente) e levá-la ao ponto de operar com segurança e supervisão uma estratégia-base honesta. Primeiro só o que não exige permissão nova (observabilidade e desenho de credenciais); Testnet só com decisão do Owner.
3. **Sobre retorno com 100 USDT, a resposta honesta:** não há fonte de retorno ativa comprovada no projeto. O ponto de partida realista é **exposição simples a BTC (parado ou DCA)** com o risco controlado pela plataforma. Mesmo 20% a.a. acima do BTC em 100 USDT são 20 USDT por ano. O valor do projeto, nesta escala, está na infraestrutura e na disciplina, não no lucro.
4. **Livros e traders: não investir em novo estudo.** O material já foi catalogado, fichado e testado; o que era objetivo virou o motor de risco e as famílias P2/P3 (rejeitadas). O resto é discricionário, forex ou PDF escaneado.
5. **Momento da decisão financeira:** o TB-016-A termina em 2027-05-01. Esse é o ponto natural para o Owner decidir se e como usar os 100 USDT, com a plataforma já pronta para operar supervisionada.

---

## 2. Placar que esta proposta não repete

| Família / tema | Resultado | Decisão |
| --- | --- | --- |
| EMA/SMA, P1 tendência, P2/P2b reversão e livros, P3 rotação ETHBTC | rejeitadas | D-019 |
| P4, D1, D1b, D2 (momentum transversal, ML, regras geradas) | rejeitadas | D-022, D-028, D-030, D-032 |
| P5 confluência (Fibonacci, setups, regime) | rejeitada no portão 1 | D-026 |
| D4 filtro de tendência BTC/ETH | rejeitado nos portões; melhor evidência interna; papel de proteção só proposto | D-034, D-040 |
| H1 tendência multi-moeda | rejeitada | D-042 |
| C1 carry de funding | passou 2020–2024, juiz 2025–2026 negativo (1,8–2,3% a.a.) | D-048 |
| F1 mix constante, F2 freio por funding | rejeitadas | D-049, D-051 |
| S1 liquidez de stablecoins | reprovada no portão 0 (dado) | D-055 |
| Candidatas já descartadas no TB-RES-009 | funding negativo, sobrerreação, reversão transversal, sazonalidade, paridade de stablecoins, CPPI, ML novo, halving | TB-RES-009 §3 |

---

## 3. O que a plataforma já tem e o que falta (item a)

Ordem de evolução do projeto: dados → estratégias → simulação → **risco e estado financeiro** → **integração Binance** → **dashboard e operação supervisionada** → validação integral → capital real.

| Capacidade | Já existe (estado) | Falta para operar supervisionado | Precisa de decisão do Owner? |
| --- | --- | --- | --- |
| Motor de risco independente | TB-007-A + TB-009-A no loop (IMPLEMENTED; RUNTIME_VALIDATED offline e no TB-016-A) | limites em USDT para a conta de 100 (perda diária/mensal absoluta), checagem de saldo real antes da ordem | Não para desenhar; sim para valores de perda aceitos |
| Estado financeiro | ledger `Decimal` encadeado (TB-011-B) | reconciliação com saldo verdadeiro da corretora | Sim (chave só leitura) |
| Kill switch | manual (arquivo), por dado velho e por integridade (TB-011-D) | kill switch do lado da corretora (cancelar tudo, revogar chave) e procedimento escrito de emergência | Não para documentar |
| Observabilidade | relatório e página "Conta simulada" (TB-011-E), A/B (TB-015-A) | **saber se a rodada diária rodou**: batimento diário, idade do último dado, estado do kill switch, divergência de cadeia, alerta local quando falhar; página do TB-016-A | Não |
| Integração Binance | `exchangeInfo`/`time` públicos (TB-008-A) | adaptador do `ExecutionPort` para Spot Testnet (assinatura Ed25519, `newClientOrderId`, rate limit, reconexão, ordens incertas) | **Sim** (conexão autenticada em Testnet) |
| Segurança de credenciais | regra "sem segredo no Git" (AGENTS.md); requisitos em TB-008 §3 | desenho: Ed25519, permissões mínimas, saque nunca, cofre do sistema operacional, rotação, IP | Não para desenhar; sim para criar chave |
| Dashboard / operação supervisionada | UI offline (TB-002, TB-004, TB-011-E) | tela "Operação" com o que roda, quando, último erro e botão de parada documentado | Não |
| Infraestrutura | roda na máquina do Owner (tarefa agendada 21:30) | nada pago agora: um servidor com IP fixo (estimativa não verificada de alguns USD por mês) custaria mais que o retorno esperado de 100 USDT | Sim, se um dia for contratado |

**Conclusão do item (a):** as lacunas reais estão em observabilidade, credenciais, kill switch do lado da corretora e adaptador Testnet. As duas primeiras não exigem nenhuma permissão nova.

---

## 4. Fontes de retorno realistas para 100 USDT em Spot (item b)

| Fonte | Realista em 100 USDT? | Leitura honesta |
| --- | --- | --- |
| **BTC parado (buy-and-hold)** | Sim | Não é vantagem, é exposição ao ativo. Variação enorme nos dois sentidos: 2024 foi forte; de 2025-01 a 2026-10 caiu 17,1% (juiz do C1). Uma compra manual no app faz o mesmo sem robô. |
| **DCA (aportes regulares em BTC)** | Sim | Reduz risco de entrar no pior momento; útil se o Owner for aportar aos poucos. Cada compra deve ficar acima do mínimo de 5 USDT (TB-017-A). |
| D4 como camada de proteção | Talvez | Reduziu queda em todas as configurações, mas está reprovado (D-034). O TB-016-A mede o veto para frente; seis meses não dão veredito. Papel de proteção continua proposta (D-040). |
| Rendimento do caixa (Simple Earn em USDT) | Talvez, depois | Não aparece entre os 8 serviços encerrados no Brasil em 2026-10-27 ([crypto.news](https://crypto.news/binance-to-cut-8-services-and-22-tokens-in-brazil/)), mas disponibilidade e taxa **não verificadas**. A 5% a.a. seriam 5 USDT por ano; traz risco de contraparte e exige mandato próprio. |
| Carry de funding | Não | Juiz negativo (D-048) e derivativos não são oferecidos no Brasil (TB-008 §1). |
| Day trade, scalping, grid, market making | Não | Custos de 0,1% por lado contra movimentos pequenos; reprovado pela evidência do TB-RES-002. |
| Robôs, sinais ou copy de terceiros | Não | Sem histórico auditável (TB-RES-002 §5). |
| Memecoins | Não | Mais risco de cauda que vantagem; nenhuma hipótese testável nova (D-045 permite só estudo). |

**Conclusão do item (b):** a estratégia-base honesta para um eventual início com 100 USDT é **BTC parado ou DCA, protegido pelos limites do motor de risco e pelo kill switch**, com o veto D4 só como dado observado. Se a meta for apenas ter BTC, operar manualmente é mais barato e seguro que qualquer robô; a plataforma se justifica como infraestrutura para crescer o capital ou testar fontes novas com segurança no futuro.

---

## 5. Livros e traders já catalogados (item c)

Já feito: catálogo de ~110 obras, 12 fichas de estratégia, conceitos para a plataforma e análise de 57 perfis de traders (pasta `livros/` do projeto). O que era objetivo virou código: o motor de risco (Elder 2%/6%, Tharp, Tartarugas) e as famílias P2b/P3 (Carter, Singh, Elder, Didi), todas rejeitadas (D-019). O restante é discricionário, forex de 5 minutos, psicologia ou PDF escaneado.

**Recomendação:** não abrir novo estudo dos livros. Consultar pontualmente só ao desenhar regras de operação e disciplina (diário, pausa depois de perda), sem custo de pesquisa.

---

## 6. Recomendação: TB-019, prontidão operacional sem capital

**Objetivo:** deixar a plataforma pronta para, se o Owner decidir em 2027-05, operar 100 USDT com estratégia-base honesta, risco independente, kill switch e supervisão, sem ter conectado nada até lá sem autorização.

| Fatia | O que entrega | Permissão |
| --- | --- | --- |
| **TB-019-A — Saúde da operação para frente** (próximo passo único) | batimento diário do TB-016-A (rodou, dado mais novo, kill switch, cadeias e reconciliação), alerta local quando a rodada falhar ou o dado envelhecer, página "Operação" na UI; reaproveita `paper_report.py` e a Conta simulada | nenhuma nova (offline) |
| TB-019-B — Credenciais e emergência | documento e esqueleto de configuração: Ed25519, permissões mínimas, saque nunca, cofre do SO, rotação, IP; procedimento de emergência (kill switch local + revogar chave + cancelar ordens) | nenhuma nova (sem chave real) |
| TB-019-C — Adaptador Spot Testnet | `ExecutionPort` em Testnet com ordens virtuais, rodando o mesmo loop do TB-016-A | **decisão do Owner** (conexão autenticada em Testnet) |
| TB-019-D — Leitura de saldo real | reconciliação ledger × saldo da conta, chave só leitura | **decisão do Owner** |

**Custos:** TB-019-A e B são trabalho de agente sem custo de infraestrutura; nada de servidor pago, nenhum dado pago, nenhum N gasto.
**Riscos:** (1) construir infraestrutura para uma estratégia sem vantagem; mitigado porque a estratégia-base é declarada como exposição, não como vantagem; (2) ampliar a superfície de ataque quando houver chave; mitigado por TB-019-B antes de qualquer chave; (3) falsa sensação de segurança com o rótulo "validado"; o vocabulário de estados da D-008 continua valendo.
**Consequências:** a pesquisa de sinal fica pausada (não arquivada). Reabre só com dado novo, hipótese com mecanismo e expectativa acima dos custos, ou depois de 2027-05 com dados para frente. O TB-016-A continua sem mudança.

### Alternativas descartadas (uma linha cada)

- **Nova família de sinal sobre 2020–2024:** janela gasta, N = 91, doze famílias reprovadas; expectativa baixa.
- **Testnet já como próximo passo:** exige decisão do Owner e hoje nem a rodada diária tem alerta de falha; fica como TB-019-C, e o Owner pode antecipar.
- **Rendimento do caixa (Simple Earn) como frente:** poucos USDT por ano, risco de contraparte, disponibilidade no Brasil não verificada; vira item da camada de caixa quando houver mandato.
- **Capital real agora com BTC parado:** exige autorização financeira, e sem a plataforma pronta seria só uma compra manual.
- **Estudo aprofundado dos livros e traders:** material já esgotado no que é testável.
- **Encerrar o projeto:** possível, mas a infraestrutura já construída tem valor e o custo de mantê-la é baixo.

---

## 7. Decisões pedidas ao Owner

1. Aceitar a direção TB-019 e a pausa da pesquisa de sinal (D-056, proposta).
2. Mais tarde, em decisão separada: autorizar ou não o TB-019-C (Testnet). Nada muda até lá.

## Limites

- Documento de direção, sem dado novo, sem código e sem rede além de uma busca de notícia sobre os serviços restritos no Brasil.
- Disponibilidade e taxa do Simple Earn e custo de servidor **não verificados**.
- Números de BTC 2025–2026 vêm do resultado já publicado do juiz do C1 e não são usados para escolher parâmetro.
- Nada aqui é recomendação de investimento nem autorização para operar.
