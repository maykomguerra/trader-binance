## Tarefa

<!-- ID (ex.: TB-005-K) e objetivo em 1–2 frases. -->

## O que mudou

-

## Reuso

<!-- Origem (repo@SHA, arquivo) ou "nenhum". -->

## Estado após o merge

<!-- DOCUMENTED / IMPLEMENTED / RUNTIME_VALIDATED. Nunca OPERATIONALLY_AUTHORIZED sem decisão do Owner. -->

## Pronto (Definition of Done)

- [ ] Testes novos/ajustados; CI verde (Python + UI)
- [ ] `ruff check src tests examples` sem erros
- [ ] Nenhum SDK de corretora, credencial, rede, ordem ou arquivo de mercado (`*.zip`, CSV real) no diff
- [ ] `docs/STATUS.md` atualizado se o estado mudou; decisão nova registrada em `docs/DECISIONS.md`
- [ ] Limites e avisos de confiança explícitos (o que **não** foi provado)
