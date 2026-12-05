# Trader Binance — TB-002 MVP offline (candidato)

**Atenção:** aplicação somente demonstrativa, dados inteiramente sintéticos e locais. Nenhuma conexão Binance, conta, SDK, ordem ou saldo real.

## Pré-requisitos

Node.js >= 22.12 (o CI usa 24.15.0), npm.

```bash
cd frontend
npm ci
npm run dev
```

Abra o endereço de loopback mostrado pelo Vite (configurado para 127.0.0.1). Navegue por Dashboard, Mercados e Screener. O seletor de cenário oferece **normal, empty, stale, error e unavailable**.

## Verificações

```bash
npm run typecheck
npm run test:ci
npm run build
```

O pacote de UI utiliza React, TypeScript, Vite e Vitest. Os arquivos de origem e as alterações de adaptação estão detalhados no [manifesto TB-002](../docs/implementation/TB-002-PORT-MANIFEST.md). Nenhuma garantia de desempenho de estratégia ou capacidade financeira decorre desta interface.

## Limites

- Nenhum adaptador HTTP/WebSocket é importado.
- Não há credenciais nem importação de SDK Binance.
- Os rótulos `DEMO-*` são sintéticos, nunca par negociável real.
- Build aprovado é prova de frontend apenas, não validação financeira.
