import { useMemo, useState, type ChangeEvent } from "react";
import { loadFilterAbFixture, parseFilterAb, type AbTrade, type FilterAbReport } from "../data/filter-ab";
import { formatFraction, formatQuote } from "../data/paper-account";
import { StatePanel } from "../components/StatePanel";

/** TB-015-A: "A/B de filtro". Trade-by-trade comparison of the same rule
 * alone (arm A) and with a veto-only entry filter (arm B). Every value is
 * SIMULATED and computed in Python; the page gives no verdict on the filter. */

const IN_B_LABEL: Readonly<Record<string, string>> = {
  TAKEN: "Tomada pelo B", SKIPPED_BY_FILTER: "Pulada pelo filtro", NOT_TAKEN_PATH: "Não tomada (caminho)",
};

type Show = "SKIPPED" | "ALL";

function day(value: string | null): string {
  return value === null ? "—" : value.slice(0, 16).replace("T", " ");
}

function TradeDetail({ trade }: { readonly trade: AbTrade }) {
  return (
    <section className="data-panel paper-panel" aria-label={`Detalhe da operação ${trade.id}`}>
      <p className="eyebrow">Operação {trade.id} do braço A · {IN_B_LABEL[trade.in_b]}</p>
      <h3>{trade.symbol} · entrada decidida {day(trade.entry_decided_utc)} UTC</h3>
      <ul className="paper-counts">
        <li>P&L líquido no A <strong>{formatQuote(trade.net_pnl_quote)}</strong></li>
        <li>Contribuição (valor fixo) <strong>{formatQuote(trade.contribution_fixed_value_quote)}</strong></li>
        <li>Saída <strong>{trade.state === "OPEN_AT_END" ? "aberta no fim (marcada)" : `${trade.exit_reason} · ${day(trade.exit_decided_utc)}`}</strong></li>
        <li>Taxas estimadas <strong>{formatQuote(trade.fees_quote)}</strong></li>
        {trade.b_net_pnl_quote !== null ? <li>P&L no B (tamanho próprio) <strong>{formatQuote(trade.b_net_pnl_quote)}</strong></li> : null}
      </ul>
      {trade.filter_reason !== null ? (
        <p className="cell-secondary">
          Filtro: <code>{trade.filter_allow ? "PERMITIU" : "VETOU"}</code> · motivo <code>{trade.filter_reason}</code>
          {trade.filter_input_summary ? <> · entrada lida: {trade.filter_input_summary}</> : null}
          <br />SHA-256 da entrada do filtro: <code>{trade.filter_input_sha256 ?? "—"}</code>
        </p>
      ) : (
        <p className="cell-secondary">
          O filtro não foi consultado nesta data no braço B
          {trade.b_reasons_at_entry_tick.length ? <> (motivos do B: {trade.b_reasons_at_entry_tick.join(", ")})</> : null}.
        </p>
      )}
    </section>
  );
}

function ReportView({ report }: { readonly report: FilterAbReport }) {
  const [show, setShow] = useState<Show>("SKIPPED");
  const [selected, setSelected] = useState<string | null>(null);
  const { a, b } = report.arms;
  const fixed = report.decision_cost.fixed_value;
  const nul = report.null_random_skip;
  const rows = show === "ALL" ? report.trades_a : report.trades_a.filter((t) => t.in_b !== "TAKEN");
  const current = report.trades_a.find((t) => t.id === selected) ?? null;
  const pick = (id: string) => setSelected(id);
  return (
    <>
      <section className="paper-alerts" aria-label="Alertas da comparação">
        {report.alerts.map((alert) => (
          <div key={alert.code} className={`notice paper-alert paper-alert-${alert.level.toLowerCase()}`} role="status">
            <strong>{alert.level}</strong> <code>{alert.code}</code> · {alert.message}
          </div>
        ))}
      </section>

      <section className="data-panel paper-panel" aria-labelledby="ab-title">
        <p className="eyebrow">Filtro {report.filter.status}</p>
        <h2 id="ab-title">{String(report.manifest.config.strategy)} sozinha × com {report.filter.name}</h2>
        <p className="cell-secondary">
          Janela {String(report.manifest.config.start_utc).slice(0, 10)} a {String(report.manifest.config.end_utc_exclusive).slice(0, 10)} (exclusivo) ·
          mesmos candles, custos, filtros da corretora, capital e motor de risco nos dois braços (manifestos idênticos) ·
          sem veredito: só um pré-registro julga um filtro, e só para frente.
        </p>
        <div className="table-wrap">
          <table>
            <caption className="sr-only">Braços lado a lado</caption>
            <thead><tr><th>Braço</th><th>Patrimônio</th><th>Retorno</th><th>Maior queda</th><th>Taxas estimadas</th><th>Operações</th></tr></thead>
            <tbody>
              {([["A · regra sozinha", a], [`B · com ${report.filter.name}`, b]] as const).map(([label, arm]) => (
                <tr key={label}>
                  <td>{label}</td>
                  <td className="numeric-value">{formatQuote(arm.equity_marked_quote)}</td>
                  <td className="numeric-value">{formatFraction(arm.return_fraction)}</td>
                  <td className="numeric-value">{formatFraction(arm.max_drawdown_fraction_marked)}</td>
                  <td className="numeric-value">{formatQuote(arm.fees_estimated_quote)}</td>
                  <td className="numeric-value">{arm.trades}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="cell-secondary">Ledger do B {report.arms.ledger_identical ? "idêntico ao do A (o filtro não mudou nada)" : "diferente do A"}.</p>
      </section>

      <section className="metrics-grid paper-metrics" aria-label="Custo das decisões do filtro">
        <article className="metric-card">
          <span>Custo das decisões · valor fixo</span>
          <strong>{formatQuote(fixed.difference_quote)}</strong>
          <small>pulos do filtro {formatQuote(fixed.filter_skips_quote)} · caminho {formatQuote(fixed.path_divergence_quote)} (tamanhos do A)</small>
        </article>
        <article className="metric-card">
          <span>Diferença na carteira</span>
          <strong>{formatQuote(report.decision_cost.portfolio.difference_quote)}</strong>
          <small>patrimônio final B − A, cada braço com seus tamanhos</small>
        </article>
        <article className="metric-card">
          <span>Nulo de pular ao acaso</span>
          <strong>{nul.p_value === null ? "sem alternativa" : `p = ${nul.p_value}`}</strong>
          <small>
            {nul.skipped} de {nul.trades} puladas · {nul.draws} sorteios, semente {nul.seed}
            {nul.quantiles_quote ? ` · nulo p5/p50/p95 ${formatQuote(nul.quantiles_quote.p05)} / ${formatQuote(nul.quantiles_quote.p50)} / ${formatQuote(nul.quantiles_quote.p95)}` : ""}
          </small>
        </article>
      </section>

      <section className="data-panel paper-panel" aria-label="Operações do braço A">
        <ul className="paper-counts">
          {Object.entries(report.counts).map(([k, n]) => <li key={k}><code>{k}</code><strong>{n}</strong></li>)}
        </ul>
        <p className="cell-secondary">
          Maiores perdas evitadas: {report.top_skipped.losses_avoided.map((id) => <button key={id} type="button" className="paper-tab" onClick={() => pick(id)}>{id}</button>)}
          {report.top_skipped.losses_avoided.length ? null : "nenhuma"} ·
          maiores ganhos perdidos: {report.top_skipped.gains_missed.map((id) => <button key={id} type="button" className="paper-tab" onClick={() => pick(id)}>{id}</button>)}
          {report.top_skipped.gains_missed.length ? null : "nenhum"}
        </p>
        <div className="paper-tabs">
          <button type="button" className={show === "SKIPPED" ? "paper-tab paper-tab-active" : "paper-tab"} aria-pressed={show === "SKIPPED"} onClick={() => setShow("SKIPPED")}>Só as não tomadas</button>
          <button type="button" className={show === "ALL" ? "paper-tab paper-tab-active" : "paper-tab"} aria-pressed={show === "ALL"} onClick={() => setShow("ALL")}>Todas do braço A</button>
        </div>
        {rows.length ? (
          <div className="table-wrap">
            <table>
              <caption className="sr-only">Operações do braço A e o que o braço B fez</caption>
              <thead><tr><th>Id</th><th>Par</th><th>Entrada (UTC)</th><th>No B</th><th>Motivo do filtro</th><th>P&L no A</th><th>Contribuição</th></tr></thead>
              <tbody>
                {rows.map((t) => (
                  <tr key={t.id} aria-selected={t.id === selected}>
                    <td><button type="button" className="paper-tab" onClick={() => pick(t.id)} aria-label={`Ver operação ${t.id}`}>{t.id}</button></td>
                    <td>{t.symbol}</td>
                    <td>{day(t.entry_decided_utc)}</td>
                    <td>{IN_B_LABEL[t.in_b]}</td>
                    <td><code>{t.filter_reason ?? "—"}</code></td>
                    <td className="numeric-value">{formatQuote(t.net_pnl_quote)}</td>
                    <td className="numeric-value">{formatQuote(t.contribution_fixed_value_quote)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="cell-secondary">Nenhuma operação do braço A deixou de ser tomada.</p>}
      </section>
      {current ? <TradeDetail trade={current} /> : null}
      {report.trades_added_b.length ? (
        <section className="data-panel paper-panel" aria-label="Operações adicionadas pelo braço B">
          <p className="eyebrow">Adicionadas pelo B (divergência de caminho)</p>
          <ul className="paper-counts">
            {report.trades_added_b.map((t) => <li key={t.id}><code>{t.id}</code> {t.symbol} {day(t.entry_decided_utc)} <strong>{formatQuote(t.net_pnl_quote)}</strong></li>)}
          </ul>
        </section>
      ) : null}
      <p className="cell-secondary">Limites: {report.limits.join(" · ")}</p>
    </>
  );
}

export function FilterAbPanel() {
  const fixture = useMemo(loadFilterAbFixture, []);
  const [loaded, setLoaded] = useState<{ name: string; report: FilterAbReport } | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const report = loaded?.report ?? (fixture.ok ? fixture.report : null);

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
      const result = parseFilterAb(parsed);
      if (!result.ok) {
        setFileError(result.reason);
        return;
      }
      setFileError(null);
      setLoaded({ name: file.name, report: result.report });
    });
  };

  return (
    <>
      <section className="data-panel paper-panel paper-source" aria-label="Origem da comparação">
        <div>
          <p className="eyebrow">Origem</p>
          <strong>{loaded ? `Arquivo local: ${loaded.name}` : "Fixture sintética (dados gerados, não são de mercado)"}</strong>
        </div>
        <label className="button-secondary paper-file">
          Abrir comparação local
          <input type="file" accept="application/json,.json" className="sr-only" aria-label="Abrir comparação local" onChange={onFile} />
        </label>
        {loaded ? <button type="button" className="button-secondary" onClick={() => setLoaded(null)}>Voltar à fixture</button> : null}
      </section>
      {fileError ? (
        <div className="notice paper-alert paper-alert-critical" role="alert">
          <strong>Arquivo recusado:</strong> {fileError}. Nada foi exibido a partir dele.
        </div>
      ) : null}
      {report ? <ReportView key={loaded?.name ?? "fixture"} report={report} /> : (
        <StatePanel state="ERROR" title="Comparação inválida"
          description={`A fixture não passou na validação (${fixture.ok ? "?" : fixture.reason}). Nenhum valor foi inventado.`} />
      )}
    </>
  );
}
