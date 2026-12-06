/** TB-011-E: simulated paper-trading account report (Python-generated JSON).
 *
 * The page never computes financial values: it shows what
 * `trader_binance.paper_report` replayed from the ledger, and fails closed on
 * anything that does not look like that report. No networking: the default
 * data is the committed SYNTHETIC fixture; a local report file can be read in
 * the browser with FileReader (nothing is uploaded).
 */
import generated from "../generated/tb011-paper-account.json";

export const BUNDLE_SCHEMA = "TB-PAPER-ACCOUNT-BUNDLE/v1";
export const REPORT_SCHEMA = "TB-PAPER-ACCOUNT-REPORT/v1";

export type AlertLevel = "CRITICAL" | "WARNING" | "INFO";

export interface PaperAlert { readonly level: AlertLevel; readonly code: string; readonly message: string }

export interface PaperPosition {
  readonly symbol: string;
  readonly quantity: string;
  readonly average_price: string;
  readonly mark_price: string | null;
  readonly market_value_quote: string | null;
  readonly unrealized_pnl_quote: string | null;
  readonly stop_price: string | null;
  readonly below_exchange_minimum: boolean;
}

export interface PaperOrderRow {
  readonly client_order_id: string;
  readonly symbol: string;
  readonly side: "BUY" | "SELL";
  readonly intent: string;
  readonly quantity: string;
  readonly decided_at_utc: string;
  readonly status: string;
  readonly broker_reason: string;
  readonly fill_price: string | null;
  readonly fee_quote_estimated: string | null;
  readonly minimum_filter: boolean;
}

export interface PaperAccount {
  readonly deposit_virtual_quote: string;
  readonly equity_marked_quote: string;
  readonly cash_quote: string;
  readonly return_fraction: string;
  readonly max_drawdown_fraction_marked: string;
  readonly realized_pnl_quote: string;
  readonly unrealized_pnl_quote: string;
  readonly fees: {
    readonly estimated_quote: string;
    readonly observed_quote: null;
    readonly observed_source: string;
    readonly basis: string;
  };
  readonly ledger_events: number;
}

export interface FileCheck { readonly ok: boolean; readonly lines: number; readonly head_sha256: string | null; readonly error: string | null }

export interface PaperReport {
  readonly schema: typeof REPORT_SCHEMA;
  readonly simulated: true;
  readonly mode: "OFFLINE_SIMULATION";
  readonly notice: string;
  readonly run: {
    readonly run_id: string;
    readonly strategy: string;
    readonly strategy_status: string;
    readonly symbols: readonly string[];
    readonly start_utc: string;
    readonly end_utc_exclusive: string;
    readonly capital_virtual_quote: string;
    readonly fee_bps_declared: string;
    readonly slippage_bps_declared: string;
    readonly filters_verified_against_exchange: boolean;
    readonly dataset_sha256: string;
    readonly filters_sha256: string;
    readonly policy_sha256: string;
  };
  readonly status: string;
  readonly last_tick_utc: string | null;
  readonly integrity: {
    readonly chains_verified: boolean;
    readonly summary_heads_match: boolean;
    readonly files: Readonly<Record<string, FileCheck>>;
  };
  readonly kill_switch: {
    readonly engaged: boolean;
    readonly causes: readonly string[];
    readonly exits_only: boolean;
    readonly halted: boolean;
    readonly manual_file_present: boolean;
  };
  readonly account: PaperAccount | null;
  readonly positions: readonly PaperPosition[];
  readonly equity_curve: readonly { readonly at_utc: string; readonly equity_quote: string; readonly cash_quote: string }[];
  readonly reconciliation: {
    readonly matches: boolean;
    readonly checks: readonly { readonly field: string; readonly summary: string | number | null; readonly ledger: string | number; readonly match: boolean }[];
  };
  readonly benchmarks?: { readonly cash_return_fraction: string; readonly btc_price_return_fraction_no_costs: string | null } | null;
  readonly orders?: {
    readonly total: number;
    readonly by_status: Readonly<Record<string, number>>;
    readonly recent: readonly PaperOrderRow[];
    readonly rejections: readonly PaperOrderRow[];
    readonly rejections_by_reason: Readonly<Record<string, number>>;
  };
  readonly risk?: {
    readonly decisions: number;
    readonly by_action: Readonly<Record<string, number>>;
    readonly by_verdict: Readonly<Record<string, number>>;
    readonly rejections_by_reason: Readonly<Record<string, number>>;
    readonly reasons_all_decisions: Readonly<Record<string, number>>;
  };
  readonly minimum_order_refusals?: { readonly risk_below_exchange_minimum: number; readonly broker_minimum_filters: number; readonly total: number };
  readonly journal?: {
    readonly days: number;
    readonly by_outcome: Readonly<Record<string, number>>;
    readonly recent: readonly { readonly day_utc: string; readonly outcome: string; readonly entries: number; readonly exits: number; readonly reasons: readonly string[] }[];
  };
  readonly positions_below_exchange_minimum?: readonly string[];
  readonly alerts: readonly PaperAlert[];
  readonly limits: readonly string[];
}

export interface PaperBundle {
  readonly schema: typeof BUNDLE_SCHEMA;
  readonly simulated: true;
  readonly source: "SYNTHETIC_FIXTURE" | "LOCAL_PAPER_RUN";
  readonly accounts: readonly PaperReport[];
}

export type ParseResult = { readonly ok: true; readonly bundle: PaperBundle } | { readonly ok: false; readonly reason: string };

const DECIMAL = /^-?(0|[1-9]\d*)(\.\d+)?(E[+-]?\d+)?$/;
const UTC_SECOND = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;
const LEVELS: readonly AlertLevel[] = ["CRITICAL", "WARNING", "INFO"];

function obj(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}
function dec(value: unknown): value is string {
  return typeof value === "string" && DECIMAL.test(value);
}
function decOrNull(value: unknown): boolean {
  return value === null || dec(value);
}
function counts(value: unknown): boolean {
  return obj(value) && Object.values(value).every((n) => Number.isInteger(n) && (n as number) >= 0);
}

function account(value: unknown): boolean {
  if (value === null) return true;
  if (!obj(value) || !obj(value.fees)) return false;
  const fields = ["deposit_virtual_quote", "equity_marked_quote", "cash_quote", "return_fraction",
    "max_drawdown_fraction_marked", "realized_pnl_quote", "unrealized_pnl_quote"];
  // An observed fee would mean a real execution: refuse it.
  return fields.every((f) => dec(value[f])) && dec(value.fees.estimated_quote)
    && value.fees.observed_quote === null;
}

function orderRow(value: unknown): boolean {
  return obj(value) && typeof value.client_order_id === "string" && typeof value.symbol === "string"
    && (value.side === "BUY" || value.side === "SELL") && dec(value.quantity)
    && typeof value.decided_at_utc === "string" && UTC_SECOND.test(value.decided_at_utc)
    && typeof value.status === "string" && typeof value.broker_reason === "string"
    && decOrNull(value.fill_price) && decOrNull(value.fee_quote_estimated)
    && typeof value.minimum_filter === "boolean";
}

function report(value: unknown): string | null {
  if (!obj(value)) return "relatório não é um objeto";
  if (value.schema !== REPORT_SCHEMA) return "esquema de relatório desconhecido";
  if (value.simulated !== true || value.mode !== "OFFLINE_SIMULATION") return "relatório não declara simulação offline";
  const run = value.run;
  if (!obj(run) || typeof run.run_id !== "string" || typeof run.strategy !== "string"
    || typeof run.strategy_status !== "string" || !dec(run.capital_virtual_quote)
    || !Array.isArray(run.symbols) || typeof run.filters_verified_against_exchange !== "boolean") return "bloco run inválido";
  if (typeof value.status !== "string") return "status ausente";
  if (value.last_tick_utc !== null && !(typeof value.last_tick_utc === "string" && UTC_SECOND.test(value.last_tick_utc))) return "último tick inválido";
  const integ = value.integrity;
  if (!obj(integ) || typeof integ.chains_verified !== "boolean" || typeof integ.summary_heads_match !== "boolean" || !obj(integ.files)) return "bloco de integridade inválido";
  const kill = value.kill_switch;
  if (!obj(kill) || typeof kill.engaged !== "boolean" || !Array.isArray(kill.causes)) return "kill switch inválido";
  if (!account(value.account)) return "valores da conta inválidos";
  if (!Array.isArray(value.positions) || !value.positions.every((p: unknown) => obj(p) && typeof p.symbol === "string"
    && dec(p.quantity) && dec(p.average_price) && decOrNull(p.mark_price) && decOrNull(p.market_value_quote)
    && decOrNull(p.unrealized_pnl_quote) && decOrNull(p.stop_price) && typeof p.below_exchange_minimum === "boolean")) return "posições inválidas";
  if (!Array.isArray(value.equity_curve) || !value.equity_curve.every((p: unknown) => obj(p)
    && typeof p.at_utc === "string" && UTC_SECOND.test(p.at_utc) && dec(p.equity_quote) && dec(p.cash_quote))) return "curva de patrimônio inválida";
  if (!obj(value.reconciliation) || typeof value.reconciliation.matches !== "boolean" || !Array.isArray(value.reconciliation.checks)) return "reconciliação inválida";
  if (!Array.isArray(value.alerts) || !value.alerts.every((a: unknown) => obj(a) && LEVELS.includes(a.level as AlertLevel)
    && typeof a.code === "string" && typeof a.message === "string")) return "alertas inválidos";
  if (!Array.isArray(value.limits) || !value.limits.includes("OFFLINE_SIMULATION_ONLY")) return "limites ausentes";
  if (value.account !== null) {
    const o = value.orders;
    if (!obj(o) || !counts(o.by_status) || !counts(o.rejections_by_reason) || !Array.isArray(o.recent)
      || !Array.isArray(o.rejections) || !o.recent.every(orderRow) || !o.rejections.every(orderRow)) return "ordens inválidas";
    const r = value.risk;
    if (!obj(r) || !counts(r.by_action) || !counts(r.by_verdict) || !counts(r.rejections_by_reason)) return "decisões de risco inválidas";
    const m = value.minimum_order_refusals;
    if (!obj(m) || !Number.isInteger(m.total)) return "recusas por mínimo inválidas";
    const j = value.journal;
    if (!obj(j) || !counts(j.by_outcome) || !Array.isArray(j.recent)) return "diário inválido";
  }
  return null;
}

export function parsePaperBundle(value: unknown): ParseResult {
  if (!obj(value)) return { ok: false, reason: "arquivo não é um objeto JSON" };
  if (value.schema !== BUNDLE_SCHEMA) return { ok: false, reason: `esquema esperado ${BUNDLE_SCHEMA}` };
  if (value.simulated !== true) return { ok: false, reason: "arquivo não declara simulação" };
  if (value.source !== "SYNTHETIC_FIXTURE" && value.source !== "LOCAL_PAPER_RUN") return { ok: false, reason: "origem desconhecida" };
  if (!Array.isArray(value.accounts) || value.accounts.length === 0) return { ok: false, reason: "nenhuma conta no arquivo" };
  for (const item of value.accounts) {
    const problem = report(item);
    if (problem) return { ok: false, reason: problem };
  }
  return { ok: true, bundle: value as unknown as PaperBundle };
}

export function loadFixtureBundle(): ParseResult {
  return parsePaperBundle(generated as unknown);
}

/** Round a decimal string for display without binary floating point. */
export function roundDecimal(value: string, places: number): string {
  let text = value;
  if (/E/i.test(text)) text = Number(text).toFixed(places + 4); // only tiny exponents reach here
  const negative = text.startsWith("-");
  const [intPart, frac = ""] = (negative ? text.slice(1) : text).split(".");
  const padded = (frac + "0".repeat(places + 1)).slice(0, places + 1);
  let scaled = BigInt(intPart + padded.slice(0, places));
  if (Number(padded[places]) >= 5) scaled += 1n;
  const digits = scaled.toString().padStart(places + 1, "0");
  const whole = places ? digits.slice(0, -places) : digits;
  const fraction = places ? digits.slice(-places) : "";
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const isZero = /^0*$/.test(digits);
  return `${negative && !isZero ? "−" : ""}${grouped}${places ? `,${fraction}` : ""}`;
}

export function formatQuote(value: string | null): string {
  return value === null ? "—" : `${roundDecimal(value, 2)} USDT`;
}

export function formatFraction(input: string | null): string {
  let value = input;
  if (value === null) return "—";
  if (/E/i.test(value)) value = Number(value).toFixed(12);
  const negative = value.startsWith("-");
  const abs = negative ? value.slice(1) : value;
  const [i, f = ""] = abs.split(".");
  const shifted = `${(i + (f + "00").slice(0, 2)).replace(/^0+(?=\d)/, "")}.${f.slice(2) || "0"}`;
  return `${roundDecimal((negative ? "-" : "") + shifted, 2)}%`;
}
