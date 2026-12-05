/** TB-004: read committed Python-generated fixture; fail closed on malformed data.
 * No browser networking and absolutely no indicator calculation here.
 */
import generated from "../generated/tb004-indicators.json";

export type IndicatorScenario = "normal" | "empty" | "stale" | "error" | "unavailable";
export type IndicatorPanelStatus = "READY" | "EMPTY" | "STALE" | "ERROR" | "UNAVAILABLE";
export type IndicatorQuality = "GOOD" | "BAD" | "NOT_EVALUATED";

export interface OfflineIndicatorRecord {
  readonly kind: "SMA_CLOSE" | "EMA_CLOSE";
  readonly period: number;
  readonly decimal_value: string;
  readonly candle_close_utc: string;
  readonly input_event_ids: readonly string[];
}

export interface OfflineIndicatorSnapshot {
  readonly status: IndicatorPanelStatus;
  readonly symbol: string;
  readonly timeframe: string;
  readonly source: string;
  readonly as_of_utc: string | null;
  readonly quality: { readonly status: IndicatorQuality; readonly reason: string };
  readonly indicators: readonly OfflineIndicatorRecord[];
}

const EXPECTED_SCENARIOS: readonly IndicatorScenario[] = ["normal", "empty", "stale", "error", "unavailable"];
const STATUS_BY_SCENARIO: Readonly<Record<IndicatorScenario, IndicatorPanelStatus>> = {
  normal: "READY",
  empty: "EMPTY",
  stale: "STALE",
  error: "ERROR",
  unavailable: "UNAVAILABLE",
};
const NEGATIVE_REASONS: Readonly<Record<Exclude<IndicatorScenario, "normal">, string>> = {
  empty: "NO_CANDLES",
  stale: "STALE_CANDLE",
  error: "SYNTHETIC_EXPORT_ERROR",
  unavailable: "SOURCE_UNAVAILABLE",
};

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function utc(value: unknown): value is string {
  return typeof value === "string"
    && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(value)
    && !Number.isNaN(Date.parse(value));
}

function indicator(value: unknown, asOf: string): value is OfflineIndicatorRecord {
  if (!record(value)) return false;
  return (value.kind === "SMA_CLOSE" || value.kind === "EMA_CLOSE")
    && value.period === 3
    && typeof value.decimal_value === "string"
    && /^(0|[1-9]\d*)(\.\d+)?$/.test(value.decimal_value)
    && utc(value.candle_close_utc)
    && value.candle_close_utc === asOf
    && Array.isArray(value.input_event_ids)
    && value.input_event_ids.length >= value.period
    && value.input_event_ids.every((id: unknown) => typeof id === "string" && /^tb004-synthetic-\d+$/.test(id))
    && new Set(value.input_event_ids).size === value.input_event_ids.length;
}

function snapshot(value: unknown, scenario: IndicatorScenario): value is OfflineIndicatorSnapshot {
  if (!record(value) || !record(value.quality) || !Array.isArray(value.indicators)) return false;
  if (value.status !== STATUS_BY_SCENARIO[scenario]) return false;
  if (value.symbol !== "BTCUSDT" || value.timeframe !== "1m"
    || value.source !== "TB004_SYNTHETIC_OFFLINE_FIXTURE") return false;
  const q = value.quality;
  if (scenario === "normal") {
    if (!utc(value.as_of_utc) || q.status !== "GOOD" || q.reason !== "USABLE"
      || value.indicators.length !== 2) return false;
    return value.indicators.every((x: unknown) => indicator(x, value.as_of_utc as string))
      && value.indicators[0].kind === "SMA_CLOSE"
      && value.indicators[1].kind === "EMA_CLOSE";
  }
  if (value.indicators.length !== 0 || q.reason !== NEGATIVE_REASONS[scenario]) return false;
  if (scenario === "stale") {
    return utc(value.as_of_utc) && q.status === "BAD";
  }
  return value.as_of_utc === null && q.status === "NOT_EVALUATED";
}

export function isValidOfflineArtifact(value: unknown): boolean {
  if (!record(value)) return false;
  if (value.schema_version !== "TB004_OFFLINE_INDICATORS_V1"
    || value.dataset_id !== "TB004_SYNTHETIC_SAMPLE_V1"
    || value.generator !== "trader_binance.offline_export"
    || value.synthetic !== true
    || !record(value.scenarios)) return false;
  const scenarios = value.scenarios;
  return Object.keys(scenarios).length === EXPECTED_SCENARIOS.length
    && EXPECTED_SCENARIOS.every((key) => snapshot(scenarios[key], key));
}

function invalidArtifact(): OfflineIndicatorSnapshot {
  return {
    status: "ERROR",
    symbol: "BTCUSDT",
    timeframe: "1m",
    source: "TB004_SYNTHETIC_OFFLINE_FIXTURE",
    as_of_utc: null,
    quality: { status: "NOT_EVALUATED", reason: "INVALID_LOCAL_ARTIFACT" },
    indicators: [],
  };
}

/** Always validate *all* scenarios, never silently substitute normal values. */
export function readOfflineIndicators(scenario: string, artifact: unknown = generated): OfflineIndicatorSnapshot {
  if (!EXPECTED_SCENARIOS.some((x) => x === scenario) || !isValidOfflineArtifact(artifact)) {
    return invalidArtifact();
  }
  const scenarios = (artifact as { scenarios: Record<IndicatorScenario, OfflineIndicatorSnapshot> }).scenarios;
  return scenarios[scenario as IndicatorScenario];
}

export const OFFLINE_DATASET_ID = "TB004_SYNTHETIC_SAMPLE_V1";
