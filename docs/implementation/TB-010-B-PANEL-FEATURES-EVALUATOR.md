# TB-010-B — Painel 1h, indicadores causais e avaliador walk-forward

**Estado: IMPLEMENTED (testado só com painéis sintéticos).** Plano: [TB-010](../research/TB-010-AI-DISCOVERY-PROGRAM.md). Primeiro uso: [pré-registro D1](../research/TB-010-C-D1-PREREGISTRATION.md).

Fica em `research/` (fora de `src/`), com numpy fixado em `research/requirements.txt` (D-025). O CI instala numpy e roda `research/tests`.

- `research/tb010/panel.py`: lê os arquivos coletados pelo TB-010-A com os leitores estritos, monta a grade horária global (NaN = hora ausente) e guarda um cache `.npz` por moeda, com a chave no SHA-256 dos ZIPs.
- `research/tb010/features.py`: indicadores no ponto do tempo (só linhas ≤ t; funding com `available_ms` ≤ fim da hora t); universo elegível por cobertura e liquidez; alvo da abertura de t+1 à abertura de t+1+h, com regra de saída sem preço.
- `research/tb010/evaluate.py`: walk-forward com purga e embargo; ridge; carteira top-K com deriva de pesos e custo sobre o giro; benchmarks BTC e pesos iguais; nulo aleatório comparado antes dos custos.
- `research/run_tb010_d1.py`: roda a grade D1, calcula DSR com o N do ledger, PBO semanal e os 7 portões, grava o relatório e registra cada variante no ledger.

Testes (`research/tests`): indicadores não mudam quando o futuro muda; alvo e saída forçada corretos; elegibilidade; purga do walk-forward; um sinal plantado vence o nulo e o ruído não; custos reduzem o retorno; leitura do layout coletado e cache.

## Limites

- O nulo compara a seleção antes dos custos: assim o portão 5 mede habilidade de escolha, e o custo fica para os portões 1 e 2.
- O mínimo por ordem da corretora ainda não é aplicado; precisa ser conferido antes de qualquer finalista.
