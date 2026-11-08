import type { HistoryPointDto, MarketObservationDto, Scenario } from "../model";
import {
  calculateExpectedSlots,
  deriveTemporalWindow,
  RESEARCH_INTERVALS,
  SYNTHETIC_CALENDAR_ID,
  SYNTHETIC_POINT_KIND,
  type ResearchInterval,
  type ResearchPeriod,
  type ResearchSeriesManifest,
} from "../research/temporal-query";

export interface SyntheticScenarioFixture {
  readonly observations: readonly MarketObservationDto[];
  readonly historyByAsset: Readonly<Record<string, readonly HistoryPointDto[]>>;
  readonly asOfCatalogByAsset: Readonly<Record<string, readonly string[]>>;
  readonly researchSeriesByAsset: Readonly<
    Record<string, Readonly<Partial<Record<ResearchInterval, ResearchSeriesManifest>>>>
  >;
}

const source = "Fixture local G-02";
const researchSource = "Fixture local N-01B · observações sintéticas instantâneas";
const datasetId = "CODEX-N01B-OFFLINE-RESEARCH-R1";
const fixtureVersion = "N01B-IC1-v1";

const maximumPeriod: Readonly<Record<ResearchInterval, ResearchPeriod>> = Object.freeze({
  "1m": "5D",
  "5m": "1M",
  "15m": "3M",
  "1h": "1A",
});

const assetBasePrice: Readonly<Record<string, number>> = Object.freeze({
  "DEMO-A": 128.4,
  "DEMO-B": 84.15,
  "DEMO-C": 212.7,
});

function freezeObservation(observation: MarketObservationDto): MarketObservationDto {
  return Object.freeze({ ...observation });
}

function freezeHistory(points: readonly HistoryPointDto[]): readonly HistoryPointDto[] {
  return Object.freeze(points.map((point) => Object.freeze({ ...point })));
}

function buildResearchManifest(
  asset: string,
  interval: ResearchInterval,
  asOf: string,
): ResearchSeriesManifest {
  const earliestCatalogCutoff = `${asOf.slice(0, 10)}T09:30:00Z`;
  const maximumWindow = deriveTemporalWindow(maximumPeriod[interval], earliestCatalogCutoff);
  if (maximumWindow === null) {
    throw new Error("A fixture N-01B contém uma referência temporal inválida.");
  }
  const coverageWindow = Object.freeze({
    startExclusive: maximumWindow.startExclusive,
    endInclusive: asOf,
  });

  const calculatedSlots = calculateExpectedSlots(interval, coverageWindow);
  const lastIndex = calculatedSlots.length - 1;
  const intervalIndex = RESEARCH_INTERVALS.indexOf(interval);
  const cycleLength = 13 + intervalIndex * 2;
  const basePrice = assetBasePrice[asset];
  if (basePrice === undefined) {
    throw new Error("A fixture N-01B contém um ativo não autorizado.");
  }

  const slots = calculatedSlots.map((slot) => {
    const evidenceRef = `${datasetId}:${asset}:${interval}:${slot.timestamp}`;
    return Object.freeze({
      ...slot,
      status: "AVAILABLE" as const,
      evidenceRef,
    });
  });

  const points = calculatedSlots.map((slot, index) => {
    const cycleOffset = (index % cycleLength) - (lastIndex % cycleLength);
    return Object.freeze({
      timestamp: slot.timestamp,
      syntheticPrice: Number((basePrice + cycleOffset * 0.07).toFixed(2)),
      sessionId: slot.sessionId,
      evidenceRef: `${datasetId}:${asset}:${interval}:${slot.timestamp}`,
    });
  });
  const sessionIds = [...new Set(calculatedSlots.map((slot) => slot.sessionId))];
  const sessions = sessionIds.map((sessionId) => Object.freeze({
    sessionId,
    openInclusive: `${sessionId}T09:30:00Z`,
    closeExclusive: `${sessionId}T16:00:00Z`,
    calendarId: SYNTHETIC_CALENDAR_ID,
  }));

  return Object.freeze({
    identity: Object.freeze({
      datasetId,
      fixtureVersion,
      asset,
      interval,
      pointKind: SYNTHETIC_POINT_KIND,
      calendarId: SYNTHETIC_CALENDAR_ID,
    }),
    coverageWindow: Object.freeze({ ...coverageWindow }),
    sessions: Object.freeze(sessions),
    slots: Object.freeze(slots),
    points: Object.freeze(points),
    provenance: Object.freeze({
      datasetId,
      fixtureVersion,
      source: researchSource,
      calendarId: SYNTHETIC_CALENDAR_ID,
      synthetic: true as const,
    }),
  });
}

function buildResearchSeries(
  observations: readonly MarketObservationDto[],
): SyntheticScenarioFixture["researchSeriesByAsset"] {
  return Object.freeze(Object.fromEntries(observations.flatMap((observation) => {
    if (observation.asOf === null || observation.availability === "UNAVAILABLE") return [];
    const series = Object.fromEntries(RESEARCH_INTERVALS.map((interval) => [
      interval,
      buildResearchManifest(observation.asset, interval, observation.asOf as string),
    ]));
    return [[observation.asset, Object.freeze(series)]];
  })));
}

function freezeFixture(fixture: SyntheticScenarioFixture): SyntheticScenarioFixture {
  const observations = Object.freeze(fixture.observations.map(freezeObservation));
  const historyByAsset = Object.freeze(Object.fromEntries(
    Object.entries(fixture.historyByAsset).map(([asset, points]) => [asset, freezeHistory(points)]),
  ));
  const asOfCatalogByAsset = Object.freeze(Object.fromEntries(
    Object.entries(fixture.asOfCatalogByAsset).map(([asset, timestamps]) => [
      asset,
      Object.freeze([...timestamps]),
    ]),
  ));

  return Object.freeze({
    observations,
    historyByAsset,
    asOfCatalogByAsset,
    researchSeriesByAsset: fixture.researchSeriesByAsset,
  });
}

const normalObservations: readonly MarketObservationDto[] = [
  {
    asset: "DEMO-A",
    displayName: "Aurora Synthetic",
    synthetic: true,
    price: 128.4,
    changePercent: 1.24,
    source,
    quality: "SYNTHETIC_VERIFIED",
    asOf: "2026-10-14T14:30:00Z",
    availability: "NORMAL",
  },
  {
    asset: "DEMO-B",
    displayName: "Boreal Synthetic",
    synthetic: true,
    price: 84.15,
    changePercent: -0.42,
    source,
    quality: "SYNTHETIC_VERIFIED",
    asOf: "2026-10-14T14:30:00Z",
    availability: "NORMAL",
  },
  {
    asset: "DEMO-C",
    displayName: "Cobalt Synthetic",
    synthetic: true,
    price: 212.7,
    changePercent: 0.88,
    source,
    quality: "SYNTHETIC_VERIFIED",
    asOf: "2026-10-14T14:30:00Z",
    availability: "NORMAL",
  },
];

const normalHistory: Readonly<Record<string, readonly HistoryPointDto[]>> = {
  "DEMO-A": [
    { timestamp: "2026-10-14T09:30:00Z", price: 124.8 },
    { timestamp: "2026-10-14T10:30:00Z", price: 125.6 },
    { timestamp: "2026-10-14T11:30:00Z", price: 126.1 },
    { timestamp: "2026-10-14T12:30:00Z", price: 125.7 },
    { timestamp: "2026-10-14T13:30:00Z", price: 127.2 },
    { timestamp: "2026-10-14T14:30:00Z", price: 128.4 },
  ],
  "DEMO-B": [
    { timestamp: "2026-10-14T09:30:00Z", price: 86.2 },
    { timestamp: "2026-10-14T10:30:00Z", price: 85.8 },
    { timestamp: "2026-10-14T11:30:00Z", price: 85.15 },
    { timestamp: "2026-10-14T12:30:00Z", price: 84.9 },
    { timestamp: "2026-10-14T13:30:00Z", price: 84.6 },
    { timestamp: "2026-10-14T14:30:00Z", price: 84.15 },
  ],
  "DEMO-C": [
    { timestamp: "2026-10-14T09:30:00Z", price: 207.4 },
    { timestamp: "2026-10-14T10:30:00Z", price: 208.9 },
    { timestamp: "2026-10-14T11:30:00Z", price: 208.2 },
    { timestamp: "2026-10-14T12:30:00Z", price: 210.6 },
    { timestamp: "2026-10-14T13:30:00Z", price: 211.1 },
    { timestamp: "2026-10-14T14:30:00Z", price: 212.7 },
  ],
};

const normal = freezeFixture({
  observations: normalObservations,
  historyByAsset: normalHistory,
  asOfCatalogByAsset: Object.fromEntries(Object.entries(normalHistory).map(([asset, points]) => [
    asset,
    points.map((point) => point.timestamp),
  ])),
  researchSeriesByAsset: buildResearchSeries(normalObservations),
});

const staleObservations: readonly MarketObservationDto[] = normal.observations.map((observation) => ({
  ...observation,
  quality: "SYNTHETIC_STALE",
  asOf: "2026-10-12T14:30:00Z",
  availability: "STALE" as const,
}));

const staleHistory: Readonly<Record<string, readonly HistoryPointDto[]>> = Object.fromEntries(
  Object.entries(normal.historyByAsset).map(([asset, points]) => [
    asset,
    points.map((point) => ({
      ...point,
      timestamp: point.timestamp.replace("2026-10-14", "2026-10-12"),
    })),
  ]),
);

const stale = freezeFixture({
  observations: staleObservations,
  historyByAsset: staleHistory,
  asOfCatalogByAsset: Object.fromEntries(Object.entries(staleHistory).map(([asset, points]) => [
    asset,
    points.map((point) => point.timestamp),
  ])),
  researchSeriesByAsset: buildResearchSeries(staleObservations),
});

const unavailable = freezeFixture({
  observations: normal.observations.map((observation) => ({
    ...observation,
    price: null,
    changePercent: null,
    quality: "NOT_AVAILABLE",
    asOf: null,
    availability: "UNAVAILABLE" as const,
  })),
  historyByAsset: {
    "DEMO-A": [],
    "DEMO-B": [],
    "DEMO-C": [],
  },
  asOfCatalogByAsset: {
    "DEMO-A": [],
    "DEMO-B": [],
    "DEMO-C": [],
  },
  researchSeriesByAsset: {},
});

const fixtures: Readonly<Partial<Record<Scenario, SyntheticScenarioFixture>>> = Object.freeze({
  normal,
  empty: freezeFixture({
    observations: [], historyByAsset: {}, asOfCatalogByAsset: {}, researchSeriesByAsset: {},
  }),
  stale,
  unavailable,
});

export function getSyntheticFixture(scenario: string): SyntheticScenarioFixture | undefined {
  return fixtures[scenario as Scenario];
}
