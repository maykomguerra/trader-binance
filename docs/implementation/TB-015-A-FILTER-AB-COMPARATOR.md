# TB-015-A — Comparador A/B de filtro (offline, sem IA)

**Origem:** [TB-RES-008](../research/TB-RES-008-AI-TRADING-DESK-20-REPOS-STUDY.md), seções 4 e 6; início aprovado pelo Architecture Owner em 2026-12-10.
**Estado:** IMPLEMENTED (testes sintéticos no CI); RUNTIME_VALIDATED offline na [demonstração 2024](../validation/TB-015-A-FILTER-AB-2024-DEMO-RESULT.md). Não muda a frente atual (rodada única da F2).

## Objetivo

Comparar, operação por operação, a mesma regra sozinha (braço A) e com um filtro que só pode **vetar** entradas (braço B), com os mesmos candles, custos, filtros da corretora, capital e motor de risco, e mostrar o que o filtro pulou e quanto isso custou. Serve para qualquer filtro (IA ou não). Não dá veredito: quem julga um filtro é o pré-registro dele, e só para frente.

## Estado inicial

`develop@274e718`; paper loop (TB-011-D), ledger (TB-011-B), corretora simulada (TB-011-C) e relatório da conta (TB-011-E) RUNTIME_VALIDATED offline.

## Reuso

Nenhum código externo. Reaproveita `paper_loop.py` (o braço B é o mesmo loop com um gancho), `paper_report.py` (verificação das cadeias, reconciliação, patrimônio, queda e taxas de cada braço), os arquivos que o loop já grava (`orders.jsonl`, `ledger.jsonl`, `ticks.jsonl`) e a convenção de nulo com semente dos estudos (p = (1 + acertos) / (1 + sorteios)).

## O que mudou

| Arquivo | Mudança |
| --- | --- |
| `src/trader_binance/entry_filters.py` | Contrato `EntryFilter` → `FilterDecision(allow, reason, input_sha256, input_summary)`. Filtros embutidos: `PASS_ALL` (controle, nunca veta), `VETO_ALL` (controle, veta tudo) e `D4_SMA50` (fecho diário acima da média de 50 dias; **rejeitado pela D-034**, só demonstração de engenharia). |
| `src/trader_binance/paper_loop.py` | `PaperConfig.entry_filter` (opcional). O filtro é consultado só para uma entrada que a estratégia já quer (ativo sem posição, alvo > 0), depois do kill switch e antes do motor de risco. Decisão, motivo e SHA-256 da entrada lida vão para o tick log; veto vira `ENTRY_SKIPPED`/`FILTER_VETO`. Exceção ou resposta malformada = veto (`FILTER_ERROR`). Saídas e stops nunca passam pelo filtro. Sem filtro, `run.json`, `run_id` e `summary.json` são idênticos aos de antes. |
| `src/trader_binance/paper_report.py` | Bloco `run` mostra o filtro só quando existe (relatórios da TB-011 inalterados). |
| `src/trader_binance/filter_ab.py` | Comparador: verificação de manifesto, operações (ida e volta) a partir das ordens executadas, casamento A↔B por (par, decisão de entrada), custo das decisões em valor fixo e na carteira, nulo de pulo aleatório, 5 maiores puladas em cada direção, impressão digital econômica do ledger. |
| `examples/compare_filter_ab.py` | Roda (ou retoma) os dois braços sobre os dados coletados e grava o relatório; compara duas execuções existentes; gera e confere a fixture sintética da UI. |
| `frontend/` | Página "Conta simulada" ganha a aba **A/B de filtro**: braços lado a lado, custo das decisões, nulo, lista clicável das operações não tomadas com detalhe (motivo do filtro, hash e resumo da entrada, P&L e contribuição). Fixture `tb015-filter-ab.json`; abre relatório local sem rede. |
| CI | `compare_filter_ab.py --fixture --check`. |

## Como ler o relatório (`TB-FILTER-AB-REPORT/v1`)

- **Manifesto:** a comparação é recusada (`ManifestMismatch`) se estratégia, janela, capital, pares, política de risco, filtros declarados, custos, hash dos dados, status ou último tick diferem, se alguma cadeia SHA-256 não confere, se algum ledger não reconcilia, se o A tem filtro ou se o B não tem.
- **Cada operação do A** fica `TAKEN` (o B entrou na mesma decisão), `SKIPPED_BY_FILTER` (o filtro do B vetou naquele tick; motivo e hash da entrada) ou `NOT_TAKEN_PATH` (o B não entrou por outro motivo, por exemplo ainda segurava uma posição aberta depois de um veto anterior; os motivos do B no tick são mostrados).
- **Adicionadas pelo B:** operação do B sem par no A. Um filtro que só veta não adiciona nada sozinho; quando aparece é divergência de caminho e gera alerta `TRADES_ADDED_BY_ARM_B`.
- **Custo em valor fixo** (tamanhos do A): contribuição = −(P&L líquido do A) se o B não tomou, senão 0. A soma das contribuições é exatamente `P&L_B fixo − P&L_A`, separada em pulos do filtro e divergência de caminho.
- **Custo na carteira:** patrimônio final marcado B − A, cada braço com seus próprios tamanhos (pular muda o patrimônio e os tamanhos seguintes).
- **Nulo:** pular ao acaso o mesmo número de operações do A, 10.000 sorteios com semente fixa; p unilateral. Sem alternativa (0 ou todas puladas) → p ausente.
- **Ledger idêntico:** SHA-256 do ledger sem o elo da cadeia e sem o id da ordem (os dois derivam do `run_id`). Mesmo valor = mesmos eventos financeiros.

## Critérios de aceite (TB-RES-008 §6) e testes

| Critério | Teste (`tests/test_filter_ab.py`) |
| --- | --- |
| Recusa manifestos diferentes | `test_different_manifests_are_refused` (capital, dados, A com filtro, B sem filtro), `test_tampered_arm_is_refused` |
| Filtro que pula tudo reproduz o caixa | `test_veto_all_reproduces_cash`: ledger do B byte a byte igual ao da estratégia `CASH`; patrimônio 10.000 |
| Filtro que não pula nada reproduz o A | `test_pass_all_reproduces_arm_a`: ledger economicamente idêntico, todas `TAKEN`, diferenças 0. Byte a byte literal não é possível porque o id da ordem contém o `run_id`, que inclui o filtro |
| Soma das contribuições = diferença em valor fixo | `test_contributions_add_up_to_the_fixed_value_difference` (e checagem interna que lança erro) |
| Nulo determinístico com semente | `test_random_skip_null_is_seeded_and_counts_correctly` (p ≈ 1/15 num caso calculável) |
| Operação adicionada é sinalizada | `test_added_trades_are_flagged` |
| Filtro só veta entradas e é auditado | `test_filter_is_only_asked_for_entries_and_every_answer_is_logged`, `test_filter_failure_is_a_veto` |
| Retomada do braço B idêntica | `test_arm_b_stop_and_resume_is_byte_identical` |

UI: `FilterAbPanel.test.tsx` (sem rede, lista e detalhe das puladas, recusa de arquivo inválido ou A filtrado).

## Demonstração em 2024 ([resultado](../validation/TB-015-A-FILTER-AB-2024-DEMO-RESULT.md))

```powershell
$env:PYTHONPATH = "src"
python examples/compare_filter_ab.py --data-dir C:\TraderBinanceData\tb010 `
  --run-root C:\TraderBinanceData\paper\ab-2024 --strategy BUY_HOLD_BTC `
  --entry-filter D4_SMA50 --out C:\TraderBinanceData\paper\ab-2024-report.json
```

Só prova de engenharia: dados já usados, filtro já rejeitado (D-034), nenhum veredito novo, N inalterado (89).

## Limites

- Offline, capital virtual, custos e filtros da corretora declarados; um nível de custo por rodada (o loop usa o custo do arquivo declarado; os três níveis da D-014 exigem três rodadas).
- O filtro só veta; "reduzir" a entrada (TB-RES-008 §4) não foi implementado.
- Nenhum modelo de IA, rede ou credencial. Kronos e FinBERT continuam só candidatos, com licença dos pesos não conferida, e só podem ser julgados para frente com pré-registro próprio.
- O relatório é descritivo. Portões (Sharpe, queda, White's Reality Check, DSR) ficam no pré-registro de cada filtro.
