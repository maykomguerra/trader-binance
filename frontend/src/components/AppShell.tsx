import type { ReactNode } from "react";
import { isScenario, scenarioOptions } from "../model";

export type OfflineRoute = "/dashboard" | "/markets" | "/screener" | "/paper";

interface AppShellProps {
  readonly route: OfflineRoute;
  readonly scenario: string;
  readonly onScenarioChange: (scenario: string) => void;
  readonly children: ReactNode;
}

const navItems: readonly { route: OfflineRoute; name: string; icon: string }[] = [
  { route: "/dashboard", name: "Dashboard", icon: "⌂" },
  { route: "/markets", name: "Mercados", icon: "⌁" },
  { route: "/screener", name: "Screener", icon: "S" },
  { route: "/paper", name: "Conta simulada", icon: "$" },
];

export function AppShell({ route, scenario, onScenarioChange, children }: AppShellProps) {
  const safeScenario = isScenario(scenario) ? scenario : "";
  const pageTitle = route === "/dashboard" ? "Visão geral"
    : route === "/markets" ? "Mercados sintéticos"
    : route === "/paper" ? "Conta simulada · paper trading offline"
    : "Screener local";
  const paper = route === "/paper";

  return (
    <div className="app-frame">
      <div className="demo-banner" role="note">
        <span aria-hidden="true" className="demo-pulse" />
        {paper
          ? "SIMULAÇÃO OFFLINE · CONTA VIRTUAL · SEM CONEXÃO BINANCE · SEM ORDENS REAIS"
          : "DEMO OFFLINE · 100% SINTÉTICO · SEM CONEXÃO BINANCE · SEM ORDENS"}
      </div>

      <aside className="sidebar">
        <a className="brand" href={`#/dashboard?scenario=${encodeURIComponent(scenario)}`} aria-label="Trader Binance — início">
          <span className="brand-mark" aria-hidden="true">B</span>
          <span><strong>TRADER</strong><small>BINANCE</small></span>
        </a>
        <nav aria-label="Navegação principal">
          {navItems.map((item) => (
            <a
              key={item.route}
              href={`#${item.route}?scenario=${encodeURIComponent(scenario)}`}
              aria-current={route === item.route ? "page" : undefined}
            >
              <span aria-hidden="true">{item.icon}</span>
              {item.name}
            </a>
          ))}
        </nav>
        <div className="sidebar-foot">
          <span>Ambiente</span>
          <strong>Local · Somente leitura</strong>
          <small>Sem conta, SDK, servidor ou ordem</small>
        </div>
      </aside>

      <header className="topbar">
        <div><p className="eyebrow">Trader Binance · MVP offline</p><strong>{pageTitle}</strong></div>
        {paper ? <span className="sim-seal sim-seal-large">SIMULADO · sem ordens reais</span> : (
        <label className="scenario-control">
          <span>Cenário demonstrativo</span>
          <select
            aria-label="Selecionar cenário demonstrativo"
            value={safeScenario}
            onChange={(event) => onScenarioChange(event.target.value)}
          >
            {!safeScenario ? <option value="">Cenário inválido</option> : null}
            {scenarioOptions.map((option) => (
              <option value={option.value} key={option.value}>{option.label}</option>
            ))}
          </select>
        </label>
        )}
      </header>
      <main id="main-content" className="main-content">{children}</main>
    </div>
  );
}
