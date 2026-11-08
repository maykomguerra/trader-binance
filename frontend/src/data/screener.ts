import type { MarketObservationDto } from "../model";
import { strictUtcEpoch } from "../research/temporal-query";

export const SCREENER_SCHEMA = "CODEX-OFFLINE-SCREENER/v1" as const;

export type ScreenerState =
  | "READY"
  | "EMPTY"
  | "NO_MATCH"
  | "STALE"
  | "UNAVAILABLE"
  | "ERROR";

export type ScreenerAvailabilityFilter =
  | "ALL"
  | "NORMAL"
  | "STALE"
  | "UNAVAILABLE";

export type ScreenerExactTextFilter =
  | Readonly<{ mode: "ALL" }>
  | Readonly<{ mode: "ABSENT" }>
  | Readonly<{ mode: "EXACT"; value: string }>;

export interface ScreenerFilters {
  readonly query: string;
  readonly availability: ScreenerAvailabilityFilter;
  readonly source: ScreenerExactTextFilter;
  readonly quality: ScreenerExactTextFilter;
}

export type ScreenerTextOption =
  | Readonly<{ mode: "ABSENT" }>
  | Readonly<{ mode: "EXACT"; value: string }>;

export type ScreenerDiagnosticCode =
  | "NO_OBSERVATIONS"
  | "FILTERS_NO_MATCH"
  | "DECLARED_STALE"
  | "VALUES_UNAVAILABLE"
  | "ADAPTER_FAILURE"
  | "INVALID_FILTER"
  | "INCONSISTENT_COLLECTION";

export interface ScreenerRow {
  readonly asset: string;
  readonly displayName: string;
  readonly synthetic: true;
  readonly price: number | null;
  readonly changePercent: number | null;
  readonly source: string | null;
  readonly quality: string | null;
  readonly asOf: string | null;
  readonly availability: "NORMAL" | "STALE" | "UNAVAILABLE";
  readonly valuePresence: "PRESENT" | "ABSENT";
}

export interface ScreenerProjection {
  readonly schemaVersion: typeof SCREENER_SCHEMA;
  readonly state: ScreenerState;
  readonly asOf: string | null;
  readonly admittedRecordCount: number;
  readonly matchedRecordCount: number;
  readonly rows: readonly ScreenerRow[];
  readonly sourceOptions: readonly ScreenerTextOption[];
  readonly qualityOptions: readonly ScreenerTextOption[];
  readonly diagnostics: readonly ScreenerDiagnosticCode[];
  readonly classification: Readonly<{
    dataClass: "SYNTHETIC";
    operatingMode: "OFFLINE_READ_ONLY";
    externalConnectivity: "NOT_MEASURED";
    ordering: "ADAPTER_ORDER";
  }>;
}

export const SCREENER_DEFAULT_FILTERS: ScreenerFilters = Object.freeze({
  query: "",
  availability: "ALL",
  source: Object.freeze({ mode: "ALL" }),
  quality: Object.freeze({ mode: "ALL" }),
});

export const SCREENER_ADAPTER_FAILURE = Object.freeze({
  kind: "ADAPTER_FAILURE" as const,
});

export type ScreenerInput =
  | readonly MarketObservationDto[]
  | typeof SCREENER_ADAPTER_FAILURE;

const CLASSIFICATION = Object.freeze({
  dataClass: "SYNTHETIC" as const,
  operatingMode: "OFFLINE_READ_ONLY" as const,
  externalConnectivity: "NOT_MEASURED" as const,
  ordering: "ADAPTER_ORDER" as const,
});

function freezeProjection(
  state: ScreenerState,
  asOf: string | null,
  admittedRecordCount: number,
  rows: readonly ScreenerRow[],
  sourceOptions: readonly ScreenerTextOption[],
  qualityOptions: readonly ScreenerTextOption[],
  diagnostics: readonly ScreenerDiagnosticCode[],
): ScreenerProjection {
  return Object.freeze({
    schemaVersion: SCREENER_SCHEMA,
    state,
    asOf,
    admittedRecordCount,
    matchedRecordCount: rows.length,
    rows: Object.freeze(rows.map((row) => Object.freeze({ ...row }))),
    sourceOptions: Object.freeze(
      sourceOptions.map((option) => Object.freeze({ ...option })),
    ),
    qualityOptions: Object.freeze(
      qualityOptions.map((option) => Object.freeze({ ...option })),
    ),
    diagnostics: Object.freeze([...diagnostics]),
    classification: CLASSIFICATION,
  });
}

function errorProjection(
  code: Extract<ScreenerDiagnosticCode, "ADAPTER_FAILURE" | "INVALID_FILTER" | "INCONSISTENT_COLLECTION">,
): ScreenerProjection {
  return freezeProjection(
    "ERROR",
    null,
    0,
    [],
    [],
    [],
    [code],
  );
}

function isExactTextFilter(value: unknown): value is ScreenerExactTextFilter {
  if (typeof value !== "object" || value === null) {
    return false;
  }

  const candidate = value as { mode?: unknown; value?: unknown };
  if (candidate.mode === "ALL" || candidate.mode === "ABSENT") {
    return candidate.value === undefined;
  }

  return (
    candidate.mode === "EXACT" &&
    typeof candidate.value === "string" &&
    candidate.value.length > 0
  );
}

function filtersAreValid(value: unknown): value is ScreenerFilters {
  if (typeof value !== "object" || value === null) {
    return false;
  }

  const candidate = value as Partial<ScreenerFilters>;
  return (
    typeof candidate.query === "string" &&
    (candidate.availability === "ALL" ||
      candidate.availability === "NORMAL" ||
      candidate.availability === "STALE" ||
      candidate.availability === "UNAVAILABLE") &&
    isExactTextFilter(candidate.source) &&
    isExactTextFilter(candidate.quality)
  );
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function observationIsStructurallyValid(
  observation: MarketObservationDto,
): boolean {
  if (
    observation.synthetic !== true ||
    typeof observation.asset !== "string" ||
    !observation.asset.startsWith("DEMO-") ||
    typeof observation.displayName !== "string" ||
    (observation.price !== null &&
      (!isFiniteNumber(observation.price) || observation.price <= 0)) ||
    (observation.changePercent !== null &&
      !isFiniteNumber(observation.changePercent)) ||
    (observation.source !== null && typeof observation.source !== "string") ||
    (observation.quality !== null && typeof observation.quality !== "string") ||
    (observation.asOf !== null && strictUtcEpoch(observation.asOf) === null)
  ) {
    return false;
  }

  if (observation.availability === "NORMAL" || observation.availability === "STALE") {
    return (
      observation.price !== null &&
      observation.changePercent !== null &&
      observation.source !== null &&
      observation.quality !== null &&
      observation.asOf !== null
    );
  }

  if (observation.availability === "UNAVAILABLE") {
    return (
      observation.price === null &&
      observation.changePercent === null &&
      observation.asOf === null
    );
  }

  return false;
}

function scenarioMatchesCollection(
  scenario: string,
  observations: readonly MarketObservationDto[],
): boolean {
  if (observations.length === 0) {
    return scenario === "empty";
  }

  const expectedAvailability =
    scenario === "normal"
      ? "NORMAL"
      : scenario === "stale"
        ? "STALE"
        : scenario === "unavailable"
          ? "UNAVAILABLE"
          : null;

  return (
    expectedAvailability !== null &&
    observations.every(
      (observation) => observation.availability === expectedAvailability,
    )
  );
}

function deriveTextOptions(
  observations: readonly MarketObservationDto[],
  selector: (observation: MarketObservationDto) => string | null,
): readonly ScreenerTextOption[] {
  const options: ScreenerTextOption[] = [];
  const seen = new Set<string>();
  let absentSeen = false;

  for (const observation of observations) {
    const value = selector(observation);
    if (value === null) {
      if (!absentSeen) {
        absentSeen = true;
        options.push({ mode: "ABSENT" });
      }
      continue;
    }

    if (!seen.has(value)) {
      seen.add(value);
      options.push({ mode: "EXACT", value });
    }
  }

  return options;
}

function textFilterMatches(
  filter: ScreenerExactTextFilter,
  value: string | null,
): boolean {
  if (filter.mode === "ALL") {
    return true;
  }
  if (filter.mode === "ABSENT") {
    return value === null;
  }
  return value === filter.value;
}

function observationMatches(
  observation: MarketObservationDto,
  filters: ScreenerFilters,
): boolean {
  const normalizedQuery = filters.query.trim().toLowerCase();
  const searchableIdentity = `${observation.asset} ${observation.displayName}`.toLowerCase();

  return (
    (normalizedQuery.length === 0 || searchableIdentity.includes(normalizedQuery)) &&
    (filters.availability === "ALL" ||
      observation.availability === filters.availability) &&
    textFilterMatches(filters.source, observation.source) &&
    textFilterMatches(filters.quality, observation.quality)
  );
}

function toRow(observation: MarketObservationDto): ScreenerRow {
  return {
    asset: observation.asset,
    displayName: observation.displayName,
    synthetic: true,
    price: observation.price,
    changePercent: observation.changePercent,
    source: observation.source,
    quality: observation.quality,
    asOf: observation.asOf,
    availability: observation.availability as "NORMAL" | "STALE" | "UNAVAILABLE",
    valuePresence: observation.availability === "UNAVAILABLE" ? "ABSENT" : "PRESENT",
  };
}

export function projectScreener(
  scenario: string,
  input: ScreenerInput,
  filters: ScreenerFilters,
): ScreenerProjection {
  if (input === SCREENER_ADAPTER_FAILURE) {
    return errorProjection("ADAPTER_FAILURE");
  }

  if (!filtersAreValid(filters)) {
    return errorProjection("INVALID_FILTER");
  }

  if (!Array.isArray(input)) {
    return errorProjection("INCONSISTENT_COLLECTION");
  }

  if (!input.every(observationIsStructurallyValid)) {
    return errorProjection("INCONSISTENT_COLLECTION");
  }

  const assetIdentities = new Set(input.map((observation) => observation.asset));
  if (assetIdentities.size !== input.length) {
    return errorProjection("INCONSISTENT_COLLECTION");
  }

  if (!scenarioMatchesCollection(scenario, input)) {
    return errorProjection("INCONSISTENT_COLLECTION");
  }

  if (input.length === 0) {
    return freezeProjection("EMPTY", null, 0, [], [], [], ["NO_OBSERVATIONS"]);
  }

  const availability = input[0].availability;
  const asOf = availability === "UNAVAILABLE" ? null : input[0].asOf;
  if (
    availability !== "UNAVAILABLE" &&
    input.some((observation) => observation.asOf !== asOf)
  ) {
    return errorProjection("INCONSISTENT_COLLECTION");
  }

  const sourceOptions = deriveTextOptions(input, (observation) => observation.source);
  const qualityOptions = deriveTextOptions(input, (observation) => observation.quality);
  const matchedRows = input
    .filter((observation) => observationMatches(observation, filters))
    .map(toRow);

  if (matchedRows.length === 0) {
    return freezeProjection(
      "NO_MATCH",
      asOf,
      input.length,
      [],
      sourceOptions,
      qualityOptions,
      ["FILTERS_NO_MATCH"],
    );
  }

  if (availability === "STALE") {
    return freezeProjection(
      "STALE",
      asOf,
      input.length,
      matchedRows,
      sourceOptions,
      qualityOptions,
      ["DECLARED_STALE"],
    );
  }

  if (availability === "UNAVAILABLE") {
    return freezeProjection(
      "UNAVAILABLE",
      null,
      input.length,
      matchedRows,
      sourceOptions,
      qualityOptions,
      ["VALUES_UNAVAILABLE"],
    );
  }

  return freezeProjection(
    "READY",
    asOf,
    input.length,
    matchedRows,
    sourceOptions,
    qualityOptions,
    [],
  );
}
