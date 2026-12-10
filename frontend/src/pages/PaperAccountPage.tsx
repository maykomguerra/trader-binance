import { useMemo, useState, type ChangeEvent } from "react";
import {
  formatFraction, formatQuote, loadFixtureBundle, parsePaperBundle, roundDecimal,
  type PaperBundle, type PaperOrderRow, type PaperReport,
} from "../data/paper-account";
import { StatePanel } from "../components/StatePanel";
import { FilterAbPanel } from "./FilterAbPanel";

/** TB-011-E: "Conta simulada". Shows the account report of an offline paper
 * run. Every value is SIMULATED (virtual capital); nothing here can send an
 * order, and the page makes no network request. */

const STATUS_LABEL: Readonly<Record<string, string>> = {
  COMPLETE: "Concluída", PAUSED: "Pausada", HALTED_INTEGRITY: "Parada por integridade",
  NO_SUMMARY: "Sem resumo",
};

function Sim() {
  return <span className="sim-seal" title="Valor de conta virtual simulada">SIMULADO</span>;
}

function Counts({ data, empty }: { readonly data: Readonly<Record<string, number>>; readonly empty: string }) {
  const entries = Object.entries(data);
  if (!entries.length) return <p className="cell-secondary">{empty}</p>;
  return (
    <ul className="paper-counts">
      {entries.map(([k, n]) => <li key={k}><code>{k}</code><strong>{n}</strong></li>)}
    </ul>
  );
}

function EquityCurve({ report }: { readonly report: PaperReport }) {
  const points = report.equity_curve;
  if (points.length < 2) return <p className="cell-secondary">Curva disponível após dois fechamentos diários.</p>;
  // Display-only scaling of the replayed values; no financial calculation.
  const values = points.map((p) => Number(p.equity_quote));
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const path = values.map((v, i) => `${i ? "L" : "M"}${(i / (values.length - 1)) * 600},${150 - ((v - min) / span) * 140 - 5}`).join(" ");
  return (
    <figure className="paper-curve">
      <svg viewBox="0 0 600 150" role="img" aria-label={`Patrimônio simulado diário de ${points[0].at_utc.slice(0, 10)} a ${points[points.length - 1].at_utc.slice(0, 10)}`}>
        <path d={path} className="history-area-line" fill="none" />
      </svg>
      <figcaption className="chart-range">
        <span>{points[0].at_utc.slice(0, 10)} · {formatQuote(points[0].equity_quote)}</span>
        <span>mín {formatQuote(String(min))} · máx {formatQuote(String(max))}</span>
        <span>{points[points.length - 1].at_utc.slice(0, 10)} · {formatQuote(points[points.length - 1].equity_quote)}</span>
      </figcaption>
    </figure>
  );
}

function OrdersTable({ rows, caption }: { readonly rows: readonly PaperOrderRow[]; readonly caption: string }) {
  if (!rows.length) return <p className="cell-secondary">Nenhuma.</p>;
  return (
    <div className="table-wrap">
      <table>
        <caption className="sr-only">{caption}</caption>
        <thead><tr><th>Decidida (UTC)</th><th>Par</th><th>Lado</th><th>Motivo</th><th>Qtd.</th><th>Estado</th><th>Corretora simulada</th><th>Preço</th><th>Taxa estimada</th></tr></thead>
        <tbody>
          {rows.map((o) => (
            <tr key={o.client_order_id}>
              <td>{o.decided_at_utc.replace("T", " ").replace("Z", "")}</td>
              <td>{o.symbol}</td>
              <td>{o.side}</td>
              <td>{o.intent}</td>
              <td className="numeric-value">{o.quantity}</td>
              <td>{o.status}</td>
              <td>{o.broker_reason}{o.minimum_filter ? <span className="cell-secondary">mínimo da corretora</span> : null}</td>
              <td className="numeric-value">{o.fill_price === null ? "—" : roundDecimal(o.fill_price, 2)}</td>
              <td className="numeric-value">{formatQuote(o.fee_quote_estimated)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AccountView({ report }: { readonly report: PaperReport }) {
  const a = report.account;
  const kill = report.kill_switch;
  return (
    <>
      <section className="paper-alerts" aria-label="Alertas da conta simulada">
        {report.alerts.map((alert) => (
          <div key={alert.code} className={`notice paper-alert paper-alert-${alert.level.toLowerCase()}`}
            role={alert.level === "CRITICAL" ? "alert" : "status"}>
            <strong>{alert.level}</strong> <code>{alert.code}</code> · {alert.message}
          </div>
        ))}
      </section>

      <section className="data-panel paper-panel" aria-labelledby="paper-run-title">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Execução {report.run.run_id}</p>
            <h2 id="paper-run-title">{report.run.strategy} · {report.run.symbols.join(" + ")}</h2>
          </div>
          <span className="metadata-chip">{STATUS_LABEL[report.status] ?? report.status}</span>
        </div>
        <p className="cell-secondary">
          Janela {report.run.start_utc.slice(0, 10)} a {report.run.end_utc_exclusive.slice(0, 10)} (exclusivo) ·
          último tick {report.last_tick_utc ?? "—"} · estratégia <code>{report.run.strategy_status}</code> ·
          taxa declarada {report.run.fee_bps_declared} bps, slippage {report.run.slippage_bps_declared} bps ·
          filtros {report.run.filters_verified_against_exchange ? "verificados" : "declarados, não verificados"}
        </p>
      </section>

      {a === null ? (
        <StatePanel state="ERROR" title="Ledger não verificado"
          description="A cadeia SHA-256 do ledger não confere. Nenhum valor financeiro é exibido." />
      ) : (
        <>
          <section className="metrics-grid paper-metrics" aria-label="Resumo da conta simulada">
            <article className="metric-card accent-card">
              <span>Patrimônio marcado <Sim /></span>
              <strong>{formatQuote(a.equity_marked_quote)}</strong>
              <small>capital virtual {formatQuote(a.deposit_virtual_quote)}</small>
            </article>
            <article className="metric-card">
              <span>Caixa USDT <Sim /></span>
              <strong>{formatQuote(a.cash_quote)}</strong>
              <small>{report.positions.length} posição(ões) aberta(s)</small>
            </article>
            <article className="metric-card">
              <span>Retorno <Sim /></span>
              <strong className={a.return_fraction.startsWith("-") ? "negative" : "positive"}>{formatFraction(a.return_fraction)}</strong>
              <small>caixa {formatFraction(report.benchmarks?.cash_return_fraction ?? null)} · BTC sem custos {formatFraction(report.benchmarks?.btc_price_return_fraction_no_costs ?? null)}</small>
            </article>
            <article className="metric-card">
              <span>Queda máxima marcada <Sim /></span>
              <strong>{formatFraction(a.max_drawdown_fraction_marked)}</strong>
              <small>PnL realizado {formatQuote(a.realized_pnl_quote)}</small>
            </article>
            <article className="metric-card">
              <span>Taxas <Sim /></span>
              <strong>{formatQuote(a.fees.estimated_quote)}</strong>
              <small>estimada (taxa declarada sobre execução simulada) · observada: nenhuma, sem execução real</small>
            </article>
          </section>

          <section className="data-panel paper-panel" aria-labelledby="paper-curve-title">
            <div className="section-heading"><div><p className="eyebrow">Ledger · fechamento diário</p><h2 id="paper-curve-title">Patrimônio simulado</h2></div><Sim /></div>
            <EquityCurve report={report} />
          </section>

          <section className="data-panel paper-panel" aria-labelledby="paper-positions-title">
            <div className="section-heading"><div><p className="eyebrow">Ledger</p><h2 id="paper-positions-title">Posições</h2></div><Sim /></div>
            {report.positions.length === 0 ? <p className="cell-secondary">Sem posição: 100% em caixa USDT.</p> : (
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Par</th><th>Quantidade</th><th>Preço médio</th><th>Última marcação</th><th>Valor</th><th>PnL não realizado</th><th>Stop</th><th>Situação</th></tr></thead>
                  <tbody>
                    {report.positions.map((p) => (
                      <tr key={p.symbol}>
                        <td>{p.symbol}</td>
                        <td className="numeric-value">{p.quantity}</td>
                        <td className="numeric-value">{roundDecimal(p.average_price, 2)}</td>
                        <td className="numeric-value">{p.mark_price === null ? "—" : roundDecimal(p.mark_price, 2)}</td>
                        <td className="numeric-value">{formatQuote(p.market_value_quote)}</td>
                        <td className="numeric-value">{formatQuote(p.unrealized_pnl_quote)}</td>
                        <td className="numeric-value">{p.stop_price === null ? "—" : roundDecimal(p.stop_price, 2)}</td>
                        <td>{p.below_exchange_minimum ? <span className="paper-dust">Presa abaixo do mínimo (poeira)</span> : "Normal"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      <section className="data-panel paper-panel" aria-labelledby="paper-kill-title">
        <div className="section-heading"><div><p className="eyebrow">Proteção</p><h2 id="paper-kill-title">Kill switch</h2></div>
          <span className={`metadata-chip ${kill.engaged ? "negative" : "positive"}`}>{kill.engaged ? "ATIVO" : "Inativo"}</span></div>
        <p>
          {kill.engaged
            ? `Causas: ${kill.causes.join(", ")}. ${kill.halted ? "Loop parado." : "Só saídas permitidas até o operador limpar."}`
            : "Nenhuma causa ativa; entradas seguem o motor de risco."}
          {kill.manual_file_present ? " Arquivo KILL_SWITCH presente na pasta da execução." : ""}
        </p>
      </section>

      {report.orders && report.risk && report.minimum_order_refusals && report.journal ? (
        <>
          <section className="paper-grid">
            <article className="data-panel paper-panel" aria-labelledby="paper-risk-title">
              <div className="section-heading"><div><p className="eyebrow">Auditoria do motor de risco</p><h2 id="paper-risk-title">Decisões de risco</h2></div><span className="count-chip">{report.risk.decisions}</span></div>
              <h3>Por ação</h3><Counts data={report.risk.by_action} empty="Nenhuma decisão." />
              <h3>Por veredito</h3><Counts data={report.risk.by_verdict} empty="Nenhuma decisão." />
              <h3>Recusas por motivo</h3><Counts data={report.risk.rejections_by_reason} empty="Nenhuma recusa do risco." />
            </article>
            <article className="data-panel paper-panel" aria-labelledby="paper-broker-title">
              <div className="section-heading"><div><p className="eyebrow">Corretora simulada</p><h2 id="paper-broker-title">Ordens simuladas</h2></div><span className="count-chip">{report.orders.total}</span></div>
              <h3>Por estado</h3><Counts data={report.orders.by_status} empty="Nenhuma ordem simulada." />
              <h3>Recusas da corretora por motivo</h3><Counts data={report.orders.rejections_by_reason} empty="Nenhuma recusa da corretora." />
              <h3>Recusas por mínimo de ordem</h3>
              <p>Total <strong>{report.minimum_order_refusals.total}</strong> · risco {report.minimum_order_refusals.risk_below_exchange_minimum} · corretora {report.minimum_order_refusals.broker_minimum_filters}</p>
            </article>
          </section>

          <section className="data-panel paper-panel" aria-labelledby="paper-rejections-title">
            <div className="section-heading"><div><p className="eyebrow">Corretora simulada</p><h2 id="paper-rejections-title">Ordens recusadas</h2></div><Sim /></div>
            <OrdersTable rows={report.orders.rejections} caption="Ordens recusadas pela corretora simulada" />
          </section>

          <section className="data-panel paper-panel" aria-labelledby="paper-orders-title">
            <div className="section-heading"><div><p className="eyebrow">Corretora simulada · mais recentes</p><h2 id="paper-orders-title">Últimas ordens simuladas</h2></div><Sim /></div>
            <OrdersTable rows={report.orders.recent} caption="Últimas ordens simuladas" />
          </section>

          <section className="data-panel paper-panel" aria-labelledby="paper-journal-title">
            <div className="section-heading"><div><p className="eyebrow">Diário encadeado</p><h2 id="paper-journal-title">Diário</h2></div><span className="count-chip">{report.journal.days}</span></div>
            <Counts data={report.journal.by_outcome} empty="Sem dias registrados." />
            <div className="table-wrap">
              <table>
                <thead><tr><th>Dia (UTC)</th><th>Resultado</th><th>Entradas</th><th>Saídas</th><th>Motivos</th></tr></thead>
                <tbody>
                  {report.journal.recent.map((d) => (
                    <tr key={d.day_utc}><td>{d.day_utc}</td><td>{d.outcome}</td><td>{d.entries}</td><td>{d.exits}</td><td>{d.reasons.join(", ") || "—"}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : null}

      <section className="data-panel paper-panel" aria-labelledby="paper-integrity-title">
        <div className="section-heading"><div><p className="eyebrow">Releitura dos arquivos</p><h2 id="paper-integrity-title">Integridade e reconciliação</h2></div>
          <span className={`metadata-chip ${report.integrity.chains_verified && report.reconciliation.matches ? "positive" : "negative"}`}>
            {report.integrity.chains_verified && report.integrity.summary_heads_match && report.reconciliation.matches ? "Confere com o ledger" : "Divergência"}
          </span></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Arquivo</th><th>Cadeia</th><th>Linhas</th><th>Cabeça SHA-256</th></tr></thead>
            <tbody>
              {Object.entries(report.integrity.files).map(([k, f]) => (
                <tr key={k}><td>{k}</td><td>{f.ok ? "OK" : `FALHA: ${f.error ?? ""}`}</td><td>{f.lines}</td><td><code>{f.head_sha256 ? `${f.head_sha256.slice(0, 16)}…` : "—"}</code></td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <ul className="paper-counts">
          {report.reconciliation.checks.map((c) => (
            <li key={c.field}><code>{c.field}</code><strong>{c.match ? "confere" : "DIFERE"}</strong></li>
          ))}
        </ul>
        <p className="cell-secondary">Limites: {report.limits.join(" · ")}</p>
      </section>
    </>
  );
}

export function PaperAccountPage() {
  const fixture = useMemo(loadFixtureBundle, []);
  const [loaded, setLoaded] = useState<{ name: string; bundle: PaperBundle } | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [index, setIndex] = useState(0);
  const [view, setView] = useState<"ACCOUNT" | "AB">("ACCOUNT");

  const bundle = loaded?.bundle ?? (fixture.ok ? fixture.bundle : null);
  const report = bundle?.accounts[Math.min(index, bundle.accounts.length - 1)] ?? null;

  const onFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    // Local read only (FileReader); nothing leaves the browser.
    void file.text().then((text) => {
      let parsed: unknown;
      try {
        parsed = JSON.parse(text);
      } catch {
        setFileError("JSON inválido");
        return;
      }
      const result = parsePaperBundle(parsed);
      if (!result.ok) {
        setFileError(result.reason);
        return;
      }
      setFileError(null);
      setIndex(0);
      setLoaded({ name: file.name, bundle: result.bundle });
    });
  };

  return (
    <div className="page-stack">
      <section className="hero-panel paper-hero">
        <div>
          <p className="eyebrow">Paper trading offline · TB-011</p>
          <h1>Conta simulada</h1>
          <p className="hero-copy">
            Conta virtual relida do ledger e dos arquivos gerados pelo loop de paper trading.
            Todos os valores são <strong>simulados</strong>: nenhum é saldo real e nenhuma ordem foi enviada a uma corretora.
          </p>
        </div>
        <div className="hero-seal paper-seal" aria-label="Conta simulada, sem ordens reais">
          <span>SIMULADO</span>
          <strong>capital virtual</strong>
          <small>sem ordens reais · sem credenciais</small>
        </div>
      </section>

      <div className="paper-tabs" role="tablist" aria-label="Vistas da conta simulada">
        <button type="button" role="tab" aria-selected={view === "ACCOUNT"} className={view === "ACCOUNT" ? "paper-tab paper-tab-active" : "paper-tab"} onClick={() => setView("ACCOUNT")}>Conta</button>
        <button type="button" role="tab" aria-selected={view === "AB"} className={view === "AB" ? "paper-tab paper-tab-active" : "paper-tab"} onClick={() => setView("AB")}>A/B de filtro</button>
      </div>

      {view === "AB" ? <FilterAbPanel /> : (<>
      <section className="data-panel paper-panel paper-source" aria-label="Origem do relatório">
        <div>
          <p className="eyebrow">Origem</p>
          <strong>
            {loaded ? `Arquivo local: ${loaded.name}` : "Fixture sintética (dados gerados, não são de mercado)"}
          </strong>
          {bundle ? <span className="cell-secondary">{bundle.source}</span> : null}
        </div>
        <label className="button-secondary paper-file">
          Abrir relatório local
          <input type="file" accept="application/json,.json" className="sr-only" aria-label="Abrir relatório local" onChange={onFile} />
        </label>
        {loaded ? <button type="button" className="button-secondary" onClick={() => { setLoaded(null); setIndex(0); }}>Voltar à fixture</button> : null}
      </section>
      {fileError ? (
        <div className="notice paper-alert paper-alert-critical" role="alert">
          <strong>Arquivo recusado:</strong> {fileError}. Nada foi exibido a partir dele.
        </div>
      ) : null}

      {!bundle || !report ? (
        <StatePanel state="ERROR" title="Relatório inválido"
          description={`A fixture não passou na validação (${fixture.ok ? "?" : fixture.reason}). Nenhum valor foi inventado.`} />
      ) : (
        <>
          {bundle.accounts.length > 1 ? (
            <div className="paper-tabs" role="tablist" aria-label="Contas simuladas">
              {bundle.accounts.map((acc, i) => (
                <button key={acc.run.run_id} type="button" role="tab" aria-selected={i === index}
                  className={i === index ? "paper-tab paper-tab-active" : "paper-tab"} onClick={() => setIndex(i)}>
                  {acc.run.strategy} · {roundDecimal(acc.run.capital_virtual_quote, 0)} USDT virtuais
                  {acc.kill_switch.engaged ? " · kill switch" : ""}
                </button>
              ))}
            </div>
          ) : null}
          <AccountView report={report} />
        </>
      )}
      </>)}
    </div>
  );
}
