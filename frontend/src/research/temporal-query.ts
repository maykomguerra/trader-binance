export const RESEARCH_INTERVALS = ["1m", "5m", "15m", "1h"] as const;
export const RESEARCH_PERIODS = ["1D", "5D", "1M", "3M", "6M", "1A"] as const;

export type ResearchInterval = (typeof RESEARCH_INTERVALS)[number];
export type ResearchPeriod = (typeof RESEARCH_PERIODS)[number];

export const SYNTHETIC_CALENDAR_ID = "CODEX-SYNTHETIC-UTC-WEEKDAY-R1";
export const SYNTHETIC_POINT_KIND = "SYNTHETIC_PRICE_OBSERVATION";

export const INTERVAL_PERIOD_SUPPORT: Readonly<Record<ResearchInterval, readonly ResearchPeriod[]>> =
  Object.freeze({
    "1m": Object.freeze(["1D", "5D"] as const),
    "5m": Object.freeze(["1D", "5D", "1M"] as const),
    "15m": Object.freeze(["1D", "5D", "1M", "3M"] as const),
    "1h": Object.freeze(["1D", "5D", "1M", "3M", "6M", "1A"] as const),
  });

const INTERVAL_MINUTES: Readonly<Record<ResearchInterval, number>> = Object.freeze({
  "1m": 1,
  "5m": 5,
  "15m": 15,
  "1h": 60,
});

export interface ResearchTemporalQuery {
  readonly asset: string;
  readonly interval: ResearchInterval;
  readonly period: ResearchPeriod;
  readonly asOf: string;
}

export interface ResearchSeriesIdentity {
  readonly datasetId: string;
  readonly fixtureVersion: string;
  readonly asset: string;
  readonly interval: ResearchInterval;
  readonly pointKind: typeof SYNTHETIC_POINT_KIND;
  readonly calendarId: typeof SYNTHETIC_CALENDAR_ID;
}

export interface ResearchSeriesPoint {
  readonly timestamp: string;
  readonly syntheticPrice: number;
  readonly sessionId: string;
  readonly evidenceRef: string;
}

export interface ResearchTemporalWindow {
  readonly startExclusive: string;
  readonly endInclusive: string;
}

export type SlotEvidenceStatus = "AVAILABLE" | "MISSING" | "CONFLICTING";

export interface ResearchExpectedSlotEvidence {
  readonly timestamp: string;
  readonly sessionId: string;
  readonly status: SlotEvidenceStatus;
  readonly evidenceRef: string;
}

export interface ResearchSeriesProvenance {
  readonly datasetId: string;
  readonly fixtureVersion: string;
  readonly source: string;
  readonly calendarId: typeof SYNTHETIC_CALENDAR_ID;
  readonly synthetic: true;
}

export interface ResearchSessionFact {
  readonly sessionId: string;
  readonly openInclusive: string;
  readonly closeExclusive: string;
  readonly calendarId: typeof SYNTHETIC_CALENDAR_ID;
}

export interface ResearchSeriesManifest {
  readonly identity: ResearchSeriesIdentity;
  readonly coverageWindow: ResearchTemporalWindow;
  readonly sessions: readonly ResearchSessionFact[];
  readonly slots: readonly ResearchExpectedSlotEvidence[];
  readonly points: readonly ResearchSeriesPoint[];
  readonly provenance: ResearchSeriesProvenance;
}

export type ResearchCoverage = "COMPLETE" | "INCOMPLETE" | "CONFLICTING" | "NOT_APPLICABLE";
export type ResearchSatisfaction =
  | "SATISFIED"
  | "INSUFFICIENT_COVERAGE"
  | "SERIES_ABSENT"
  | "UNSUPPORTED_COMBINATION"
  | "INVALID_QUERY";

export interface ResearchTemporalResult {
  readonly query: ResearchTemporalQuery;
  readonly seriesIdentity: ResearchSeriesIdentity | null;
  readonly window: ResearchTemporalWindow | null;
  readonly points: readonly ResearchSeriesPoint[];
  readonly expectedSlots: readonly string[];
  readonly coverage: ResearchCoverage;
  readonly satisfaction: ResearchSatisfaction;
  readonly provenance: ResearchSeriesProvenance | null;
  readonly message: string;
}

export interface CalculatedSlot {
  readonly timestamp: string;
  readonly sessionId: string;
}

const UTC_PATTERN = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d+))?Z$/;

function isLeapYear(year: number): boolean {
  return year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
}

function daysInMonth(year: number, month: number): number {
  return [31, isLeapYear(year) ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1] ?? 0;
}

export function strictUtcEpoch(value: string): number | null {
  const match = UTC_PATTERN.exec(value);
  if (!match) return null;

  const [, yearText, monthText, dayText, hourText, minuteText, secondText] = match;
  const year = Number(yearText);
  const month = Number(monthText);
  const day = Number(dayText);
  const hour = Number(hourText);
  const minute = Number(minuteText);
  const second = Number(secondText);

  if (
    month < 1 || month > 12 ||
    day < 1 || day > daysInMonth(year, month) ||
    hour > 23 || minute > 59 || second > 59
  ) {
    return null;
  }

  const epoch = Date.parse(value);
  return Number.isNaN(epoch) ? null : epoch;
}

function formatUtcEpoch(epoch: number, exactFraction?: string): string {
  const seconds = new Date(epoch).toISOString().slice(0, 19);
  return exactFraction === undefined ? `${seconds}Z` : `${seconds}.${exactFraction}Z`;
}

function subtractCalendarMonths(asOfEpoch: number, months: number): number {
  const asOf = new Date(asOfEpoch);
  const absoluteMonth = asOf.getUTCFullYear() * 12 + asOf.getUTCMonth() - months;
  const targetYear = Math.floor(absoluteMonth / 12);
  const targetMonth = ((absoluteMonth % 12) + 12) % 12;
  const targetDay = Math.min(asOf.getUTCDate(), daysInMonth(targetYear, targetMonth + 1));

  return Date.UTC(
    targetYear,
    targetMonth,
    targetDay,
    asOf.getUTCHours(),
    asOf.getUTCMinutes(),
    asOf.getUTCSeconds(),
    asOf.getUTCMilliseconds(),
  );
}

function subtractCalendarYear(asOfEpoch: number): number {
  const asOf = new Date(asOfEpoch);
  const targetYear = asOf.getUTCFullYear() - 1;
  const targetMonth = asOf.getUTCMonth();
  const targetDay = Math.min(asOf.getUTCDate(), daysInMonth(targetYear, targetMonth + 1));

  return Date.UTC(
    targetYear,
    targetMonth,
    targetDay,
    asOf.getUTCHours(),
    asOf.getUTCMinutes(),
    asOf.getUTCSeconds(),
    asOf.getUTCMilliseconds(),
  );
}

export function deriveTemporalWindow(period: ResearchPeriod, asOf: string): ResearchTemporalWindow | null {
  const asOfEpoch = strictUtcEpoch(asOf);
  if (asOfEpoch === null || !RESEARCH_PERIODS.includes(period)) return null;
  const exactFraction = UTC_PATTERN.exec(asOf)?.[7];

  const startEpoch = period === "1D"
    ? asOfEpoch - 24 * 60 * 60 * 1000
    : period === "5D"
      ? asOfEpoch - 5 * 24 * 60 * 60 * 1000
      : period === "1M"
        ? subtractCalendarMonths(asOfEpoch, 1)
        : period === "3M"
          ? subtractCalendarMonths(asOfEpoch, 3)
          : period === "6M"
            ? subtractCalendarMonths(asOfEpoch, 6)
            : subtractCalendarYear(asOfEpoch);

  return Object.freeze({
    startExclusive: formatUtcEpoch(startEpoch, exactFraction),
    endInclusive: asOf,
  });
}

export function isSupportedCombination(interval: ResearchInterval, period: ResearchPeriod): boolean {
  return INTERVAL_PERIOD_SUPPORT[interval]?.includes(period) ?? false;
}

function isoDate(epoch: number): string {
  return new Date(epoch).toISOString().slice(0, 10);
}

export function calculateExpectedSlots(
  interval: ResearchInterval,
  window: ResearchTemporalWindow,
): readonly CalculatedSlot[] {
  const startEpoch = strictUtcEpoch(window.startExclusive);
  const endEpoch = strictUtcEpoch(window.endInclusive);
  const minutes = INTERVAL_MINUTES[interval];
  if (startEpoch === null || endEpoch === null || startEpoch > endEpoch || minutes === undefined) {
    return Object.freeze([]);
  }

  const firstDay = new Date(startEpoch);
  firstDay.setUTCHours(0, 0, 0, 0);
  const lastDay = new Date(endEpoch);
  lastDay.setUTCHours(0, 0, 0, 0);
  const slots: CalculatedSlot[] = [];

  for (let dayEpoch = firstDay.getTime(); dayEpoch <= lastDay.getTime(); dayEpoch += 24 * 60 * 60 * 1000) {
    const day = new Date(dayEpoch).getUTCDay();
    if (day === 0 || day === 6) continue;

    const sessionOpen = dayEpoch + (9 * 60 + 30) * 60 * 1000;
    const sessionClose = dayEpoch + 16 * 60 * 60 * 1000;
    for (let slotEpoch = sessionOpen; slotEpoch < sessionClose; slotEpoch += minutes * 60 * 1000) {
      if (slotEpoch > startEpoch && slotEpoch <= endEpoch) {
        slots.push(Object.freeze({
          timestamp: formatUtcEpoch(slotEpoch),
          sessionId: isoDate(slotEpoch),
        }));
      }
    }
  }

  return Object.freeze(slots);
}

function freezeQuery(query: ResearchTemporalQuery): ResearchTemporalQuery {
  return Object.freeze({ ...query });
}

function result(
  query: ResearchTemporalQuery,
  satisfaction: ResearchSatisfaction,
  coverage: ResearchCoverage,
  message: string,
  window: ResearchTemporalWindow | null = null,
  seriesIdentity: ResearchSeriesIdentity | null = null,
  provenance: ResearchSeriesProvenance | null = null,
  points: readonly ResearchSeriesPoint[] = [],
  expectedSlots: readonly string[] = [],
): ResearchTemporalResult {
  return Object.freeze({
    query: freezeQuery(query),
    seriesIdentity: seriesIdentity ? Object.freeze({ ...seriesIdentity }) : null,
    window: window ? Object.freeze({ ...window }) : null,
    points: Object.freeze(points.map((point) => Object.freeze({ ...point }))),
    expectedSlots: Object.freeze([...expectedSlots]),
    coverage,
    satisfaction,
    provenance: provenance ? Object.freeze({ ...provenance }) : null,
    message,
  });
}

function isResearchInterval(value: string): value is ResearchInterval {
  return RESEARCH_INTERVALS.includes(value as ResearchInterval);
}

function isResearchPeriod(value: string): value is ResearchPeriod {
  return RESEARCH_PERIODS.includes(value as ResearchPeriod);
}

function hasValidQuery(query: ResearchTemporalQuery): boolean {
  return query.asset.startsWith("DEMO-") &&
    isResearchInterval(query.interval) &&
    isResearchPeriod(query.period) &&
    strictUtcEpoch(query.asOf) !== null;
}

export function evaluateResearchTemporalQuery(
  query: ResearchTemporalQuery,
  manifest: ResearchSeriesManifest | null,
  asOfCatalog: readonly string[],
): ResearchTemporalResult {
  const immutableQuery = freezeQuery(query);
  if (!hasValidQuery(immutableQuery)) {
    return result(immutableQuery, "INVALID_QUERY", "NOT_APPLICABLE", "Consulta temporal inválida.");
  }

  const window = deriveTemporalWindow(immutableQuery.period, immutableQuery.asOf);
  if (window === null) {
    return result(immutableQuery, "INVALID_QUERY", "NOT_APPLICABLE", "Janela temporal inválida.");
  }

  if (!isSupportedCombination(immutableQuery.interval, immutableQuery.period)) {
    return result(
      immutableQuery,
      "UNSUPPORTED_COMBINATION",
      "NOT_APPLICABLE",
      "A combinação de intervalo e período não é suportada.",
      window,
    );
  }

  if (manifest === null) {
    return result(
      immutableQuery,
      "SERIES_ABSENT",
      "NOT_APPLICABLE",
      "A série independente solicitada não existe na fixture.",
      window,
    );
  }

  if (
    asOfCatalog.length === 0 ||
    asOfCatalog.some((timestamp) => strictUtcEpoch(timestamp) === null) ||
    new Set(asOfCatalog).size !== asOfCatalog.length ||
    asOfCatalog.some((timestamp, index) => (
      index > 0 &&
      (strictUtcEpoch(timestamp) ?? Number.NEGATIVE_INFINITY) <=
        (strictUtcEpoch(asOfCatalog[index - 1]) ?? Number.POSITIVE_INFINITY)
    )) ||
    !asOfCatalog.includes(immutableQuery.asOf)
  ) {
    return result(
      immutableQuery,
      "INVALID_QUERY",
      "NOT_APPLICABLE",
      "O corte as_of não pertence ao catálogo imutável e válido do ativo.",
      window,
      manifest.identity,
      manifest.provenance,
    );
  }

  const { identity, provenance } = manifest;
  const identityMatches =
    identity.asset === immutableQuery.asset &&
    identity.interval === immutableQuery.interval &&
    identity.pointKind === SYNTHETIC_POINT_KIND &&
    identity.calendarId === SYNTHETIC_CALENDAR_ID &&
    identity.datasetId === provenance.datasetId &&
    identity.fixtureVersion === provenance.fixtureVersion &&
    provenance.calendarId === SYNTHETIC_CALENDAR_ID &&
    provenance.synthetic === true &&
    provenance.source.trim().length > 0;

  if (!identityMatches) {
    return result(
      immutableQuery,
      "INVALID_QUERY",
      "CONFLICTING",
      "Identidade ou proveniência da série é contraditória.",
      window,
      identity,
      provenance,
    );
  }

  const coverageStart = strictUtcEpoch(manifest.coverageWindow.startExclusive);
  const coverageEnd = strictUtcEpoch(manifest.coverageWindow.endInclusive);
  const queryStart = strictUtcEpoch(window.startExclusive);
  const queryEnd = strictUtcEpoch(window.endInclusive);
  if (
    coverageStart === null || coverageEnd === null || queryStart === null || queryEnd === null ||
    coverageStart > coverageEnd
  ) {
    return result(
      immutableQuery,
      "INVALID_QUERY",
      "CONFLICTING",
      "Limites de cobertura inválidos.",
      window,
      identity,
      provenance,
    );
  }

  const declaredGrid = calculateExpectedSlots(identity.interval, manifest.coverageWindow);
  const expectedSessionIds = new Set(declaredGrid.map((slot) => slot.sessionId));
  const sessionById = new Map<string, ResearchSessionFact>();
  let sessionConflict = false;
  let previousSessionId: string | null = null;
  for (const session of manifest.sessions) {
    const expectedOpen = `${session.sessionId}T09:30:00Z`;
    const expectedClose = `${session.sessionId}T16:00:00Z`;
    if (
      sessionById.has(session.sessionId) ||
      (previousSessionId !== null && session.sessionId <= previousSessionId) ||
      !expectedSessionIds.has(session.sessionId) ||
      session.openInclusive !== expectedOpen ||
      session.closeExclusive !== expectedClose ||
      session.calendarId !== SYNTHETIC_CALENDAR_ID ||
      strictUtcEpoch(session.openInclusive) === null ||
      strictUtcEpoch(session.closeExclusive) === null
    ) {
      sessionConflict = true;
    }
    sessionById.set(session.sessionId, session);
    previousSessionId = session.sessionId;
  }
  for (const sessionId of expectedSessionIds) {
    if (!sessionById.has(sessionId)) sessionConflict = true;
  }

  const expectedDeclaredByTimestamp = new Map(declaredGrid.map((slot) => [slot.timestamp, slot]));
  const declaredByTimestamp = new Map<string, ResearchExpectedSlotEvidence>();
  const missingEvidence = new Set<string>();
  let conflicting = sessionConflict || manifest.slots.length > declaredGrid.length;
  let incomplete = false;
  let previousSlotEpoch: number | null = null;

  for (const slot of manifest.slots) {
    const expected = expectedDeclaredByTimestamp.get(slot.timestamp);
    const slotEpoch = strictUtcEpoch(slot.timestamp);
    if (
      declaredByTimestamp.has(slot.timestamp) ||
      expected?.sessionId !== slot.sessionId ||
      !sessionById.has(slot.sessionId) ||
      slotEpoch === null ||
      (previousSlotEpoch !== null && slotEpoch <= previousSlotEpoch) ||
      slot.evidenceRef.trim().length === 0
    ) {
      conflicting = true;
    }
    if (slot.status === "CONFLICTING") conflicting = true;
    if (slot.status === "MISSING") missingEvidence.add(slot.timestamp);
    declaredByTimestamp.set(slot.timestamp, slot);
    if (slotEpoch !== null) previousSlotEpoch = slotEpoch;
  }

  for (const expected of declaredGrid) {
    if (!declaredByTimestamp.has(expected.timestamp)) missingEvidence.add(expected.timestamp);
  }

  const pointByTimestamp = new Map<string, ResearchSeriesPoint>();
  let previousPointEpoch: number | null = null;
  for (const point of manifest.points) {
    const slot = declaredByTimestamp.get(point.timestamp);
    const pointEpoch = strictUtcEpoch(point.timestamp);
    if (
      pointByTimestamp.has(point.timestamp) ||
      pointEpoch === null ||
      (previousPointEpoch !== null && pointEpoch <= previousPointEpoch) ||
      !Number.isFinite(point.syntheticPrice) ||
      point.syntheticPrice <= 0 ||
      slot === undefined ||
      slot.status !== "AVAILABLE" ||
      point.sessionId !== slot.sessionId ||
      !sessionById.has(point.sessionId) ||
      point.evidenceRef !== slot.evidenceRef
    ) {
      conflicting = true;
    }
    pointByTimestamp.set(point.timestamp, point);
    if (pointEpoch !== null) previousPointEpoch = pointEpoch;
  }

  for (const slot of manifest.slots) {
    if (slot.status === "AVAILABLE" && !pointByTimestamp.has(slot.timestamp)) {
      missingEvidence.add(slot.timestamp);
    }
    if (slot.status !== "AVAILABLE" && pointByTimestamp.has(slot.timestamp)) conflicting = true;
  }

  const requestedGrid = calculateExpectedSlots(immutableQuery.interval, window);
  const requestedTimestamps = requestedGrid.map((slot) => slot.timestamp);
  const requestedPoints: ResearchSeriesPoint[] = [];

  if (queryStart < coverageStart || queryEnd > coverageEnd) incomplete = true;

  for (const expected of requestedGrid) {
    const slot = declaredByTimestamp.get(expected.timestamp);
    const point = pointByTimestamp.get(expected.timestamp);
    if (missingEvidence.has(expected.timestamp) || !slot || slot.status === "MISSING" || !point) {
      incomplete = true;
      continue;
    }
    if (
      slot.status === "CONFLICTING" ||
      slot.sessionId !== expected.sessionId ||
      (strictUtcEpoch(point.timestamp) ?? Number.NEGATIVE_INFINITY) <= queryStart ||
      (strictUtcEpoch(point.timestamp) ?? Number.POSITIVE_INFINITY) > queryEnd
    ) {
      conflicting = true;
      continue;
    }
    requestedPoints.push(point);
  }

  if (conflicting) {
    return result(
      immutableQuery,
      "INVALID_QUERY",
      "CONFLICTING",
      "Manifesto, slots, pontos ou proveniência são contraditórios.",
      window,
      identity,
      provenance,
      [],
      requestedTimestamps,
    );
  }

  if (incomplete) {
    return result(
      immutableQuery,
      "INSUFFICIENT_COVERAGE",
      "INCOMPLETE",
      "A cobertura não comprova todos os slots esperados da janela.",
      window,
      identity,
      provenance,
      [],
      requestedTimestamps,
    );
  }

  return result(
    immutableQuery,
    "SATISFIED",
    "COMPLETE",
    requestedPoints.length === 0
      ? "A janela é comprovadamente vazia pelo calendário sintético."
      : "Todos os slots esperados foram reconciliados com evidência sintética.",
    window,
    identity,
    provenance,
    requestedPoints,
    requestedTimestamps,
  );
}
