/** TB-015-A: A/B comparison of an entry filter (Python-generated JSON).
 *
 * The page never computes financial values: it shows what
 * `trader_binance.filter_ab` derived from two offline paper runs, and fails
 * closed on anything that does not look like that report. No networking: the
 * default data is the committed SYNTHETIC fixture; a local file can be read in
 * the browser with FileReader (nothing is uploaded).
 */
import generated from "../generated/tb015-filter-ab.json";

export const FILTER_AB_SCHEMA = "TB-FILTER-AB-REPORT/v1";

export type InB = "TAKEN" | "SKIPPED_BY_FILTER" | "NOT_TAKEN_PATH";

export interface AbTrade {
  readonly id: string;
  readonly symbol: string;
  readonly state: "CLOSED" | "OPEN_AT_END";
  readonly entry_decided_utc: string;
  readonly exit_decided_utc: string | null;
  readonly exit_reason: string;
  readonly quantity: string;
  readonly entry_price: string;
  readonly exit_price: string;
  readonly fees_quote: string;
  readonly net_pnl_quote: string;
  readonly in_b: InB;
  readonly filter_allow: boolean | null;
  readonly filter_reason: string | null;
  readonly filter_input_sha256: string | null;
  readonly filter_input_summary: string | null;
  readonly b_reasons_at_entry_tick: readonly string[];
  readonly b_quantity: string | null;
  readonly b_net_pnl_quote: string | null;
  readonly contribution_fixed_value_quote: string;
}

export interface AbArm {
  readonly run_id: string;
  readonly entry_filter: string | null;
  readonly equity_marked_quote: string;
  readonly return_fraction: string;
  readonly max_drawdown_fraction_marked: string;
  readonly fees_estimated_quote: string;
  readonly trades: number;
  readonly trades_net_pnl_quote: string;
  readonly ledger_economic_sha256: string;
}

export interface FilterAbReport {
  readonly schema: typeof FILTER_AB_SCHEMA;
  readonly simulated: true;
  readonly mode: "OFFLINE_SIMULATION";
  readonly notice: string;
  readonly manifest: {
    readonly config: Readonly<Record<string, unknown>>;
    readonly dataset_sha256: string;
    readonly status: string;
    readonly last_tick_utc: string | null;
    readonly identical: true;
  };
  readonly filter: { readonly name: string; readonly status: string };
  readonly arms: { readonly a: AbArm; readonly b: AbArm; readonly ledger_identical: boolean };
  readonly counts: Readonly<Record<string, number>>;
  readonly decision_cost: {
    readonly fixed_value: {
      readonly pnl_a_quote: string; readonly pnl_b_quote: string; readonly difference_quote: string;
      readonly filter_skips_quote: string; readonly path_divergence_quote: string;
    };
    readonly portfolio: { readonly equity_a_quote: string; readonly equity_b_quote: string; readonly difference_quote: string };
  };
  readonly top_skipped: { readonly losses_avoided: readonly string[]; readonly gains_missed: readonly string[] };
  readonly null_random_skip: {
    readonly draws: number; readonly seed: number; readonly trades: number; readonly skipped: number;
    readonly observed_decision_value_quote: string; readonly p_value: string | null;
    readonly quantiles_quote: { readonly p05: string; readonly p50: string; readonly p95: string } | null;
    readonly note: string | null;
  };
  readonly min_skips_for_verdict: number;
  readonly trades_a: readonly AbTrade[];
  readonly trades_added_b: readonly { readonly id: string; readonly symbol: string; readonly entry_decided_utc: string; readonly net_pnl_quote: string }[];
  readonly alerts: readonly { readonly level: "CRITICAL" | "WARNING" | "INFO"; readonly code: string; readonly message: string }[];
  readonly limits: readonly string[];
}

export type AbParseResult = { readonly ok: true; readonly report: FilterAbReport } | { readonly ok: false; readonly reason: string };

const DECIMAL = /^-?(0|[1-9]\d*)(\.\d+)?(E[+-]?\d+)?$/;
const UTC_SECOND = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;
const IN_B: readonly string[] = ["TAKEN", "SKIPPED_BY_FILTER", "NOT_TAKEN_PATH"];

function obj(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}
function dec(value: unknown): value is string {
  return typeof value === "string" && DECIMAL.test(value);
}
function decOrNull(value: unknown): boolean {
  return value === null || dec(value);
}

function arm(value: unknown): boolean {
  return obj(value) && typeof value.run_id === "string" && dec(value.equity_marked_quote)
    && dec(value.return_fraction) && dec(value.max_drawdown_fraction_marked)
    && dec(value.fees_estimated_quote) && Number.isInteger(value.trades) && dec(value.trades_net_pnl_quote);
}

function trade(value: unknown): boolean {
  return obj(value) && typeof value.id === "string" && typeof value.symbol === "string"
    && (value.state === "CLOSED" || value.state === "OPEN_AT_END")
    && typeof value.entry_decided_utc === "string" && UTC_SECOND.test(value.entry_decided_utc)
    && dec(value.quantity) && dec(value.entry_price) && dec(value.exit_price) && dec(value.fees_quote)
    && dec(value.net_pnl_quote) && IN_B.includes(value.in_b as string)
    && (value.filter_allow === null || typeof value.filter_allow === "boolean")
    && decOrNull(value.b_net_pnl_quote) && dec(value.contribution_fixed_value_quote)
    && Array.isArray(value.b_reasons_at_entry_tick);
}

export function parseFilterAb(value: unknown): AbParseResult {
  const no = (reason: string): AbParseResult => ({ ok: false, reason });
  if (!obj(value)) return no("arquivo não é um objeto JSON");
  if (value.schema !== FILTER_AB_SCHEMA) return no(`esquema esperado ${FILTER_AB_SCHEMA}`);
  if (value.simulated !== true || value.mode !== "OFFLINE_SIMULATION") return no("arquivo não declara simulação offline");
  if (!obj(value.manifest) || value.manifest.identical !== true) return no("manifestos dos braços não são idênticos");
  if (!obj(value.filter) || typeof value.filter.name !== "string") return no("filtro ausente");
  const arms = value.arms;
  if (!obj(arms) || !arm(arms.a) || !arm(arms.b) || typeof arms.ledger_identical !== "boolean") return no("braços inválidos");
  if (!obj(arms.a) || arms.a.entry_filter !== null) return no("braço A não pode ter filtro");
  const cost = value.decision_cost;
  if (!obj(cost) || !obj(cost.fixed_value) || !obj(cost.portfolio)) return no("custo das decisões inválido");
  const fixed = cost.fixed_value;
  if (!["pnl_a_quote", "pnl_b_quote", "difference_quote", "filter_skips_quote", "path_divergence_quote"].every((k) => dec(fixed[k]))) return no("custo em valor fixo inválido");
  if (!["equity_a_quote", "equity_b_quote", "difference_quote"].every((k) => dec((cost.portfolio as Record<string, unknown>)[k]))) return no("custo na carteira inválido");
  if (!Array.isArray(value.trades_a) || !value.trades_a.every(trade)) return no("operações do braço A inválidas");
  if (!Array.isArray(value.trades_added_b)) return no("operações adicionadas inválidas");
  const nul = value.null_random_skip;
  if (!obj(nul) || !Number.isInteger(nul.draws) || !(nul.p_value === null || dec(nul.p_value))) return no("nulo inválido");
  if (!obj(value.top_skipped) || !Array.isArray(value.top_skipped.losses_avoided) || !Array.isArray(value.top_skipped.gains_missed)) return no("maiores puladas inválidas");
  if (!Array.isArray(value.alerts) || !Array.isArray(value.limits) || !value.limits.includes("OFFLINE_SIMULATION_ONLY")) return no("limites ausentes");
  return { ok: true, report: value as unknown as FilterAbReport };
}

export function loadFilterAbFixture(): AbParseResult {
  return parseFilterAb(generated as unknown);
}
