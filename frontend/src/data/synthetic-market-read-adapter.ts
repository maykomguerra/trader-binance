import type { MarketReadPort } from "./market-read-port";
import { getSyntheticFixture } from "./synthetic-fixtures";
import type { HistoryPointDto, MarketDetailDto, MarketObservationDto } from "../model";
import {
  evaluateResearchTemporalQuery,
  strictUtcEpoch,
  type ResearchTemporalQuery,
  type ResearchTemporalResult,
} from "../research/temporal-query";

export class SyntheticMarketReadError extends Error {
  constructor(message = "Não foi possível carregar o cenário sintético.") {
    super(message);
    this.name = "SyntheticMarketReadError";
  }
}

function isUtcTimestamp(value: string): boolean {
  return strictUtcEpoch(value) !== null;
}

function validateObservation(observation: MarketObservationDto): void {
  if (!observation.asset.startsWith("DEMO-") || observation.synthetic !== true) {
    throw new SyntheticMarketReadError("Identidade sintética inválida.");
  }

  if (observation.price !== null && (!Number.isFinite(observation.price) || observation.price <= 0)) {
    throw new SyntheticMarketReadError("Valor sintético inválido.");
  }

  if (observation.changePercent !== null && !Number.isFinite(observation.changePercent)) {
    throw new SyntheticMarketReadError("Variação sintética inválida.");
  }

  if (observation.asOf !== null && !isUtcTimestamp(observation.asOf)) {
    throw new SyntheticMarketReadError("Timestamp sintético inválido.");
  }

  if (observation.availability === "NORMAL" || observation.availability === "STALE") {
    if (
      observation.price === null ||
      observation.changePercent === null ||
      observation.source === null ||
      observation.quality === null ||
      observation.asOf === null
    ) {
      throw new SyntheticMarketReadError("Estado disponível sem metadados completos.");
    }
  }

  if (
    observation.availability === "UNAVAILABLE" &&
    (observation.price !== null || observation.changePercent !== null || observation.asOf !== null)
  ) {
    throw new SyntheticMarketReadError("Estado indisponível com valor contraditório.");
  }
}

function validateHistory(points: readonly HistoryPointDto[]): void {
  for (const point of points) {
    if (!isUtcTimestamp(point.timestamp) || !Number.isFinite(point.price) || point.price <= 0) {
      throw new SyntheticMarketReadError("Histórico sintético inválido.");
    }
  }
}

function validateAsOfCatalog(
  catalog: readonly string[],
  history: readonly HistoryPointDto[],
): void {
  let previousEpoch: number | null = null;
  for (const timestamp of catalog) {
    const epoch = strictUtcEpoch(timestamp);
    if (epoch === null || (previousEpoch !== null && epoch <= previousEpoch)) {
      throw new SyntheticMarketReadError("Catálogo as_of sintético inválido.");
    }
    previousEpoch = epoch;
  }

  if (
    catalog.length !== history.length ||
    catalog.some((timestamp, index) => timestamp !== history[index]?.timestamp)
  ) {
    throw new SyntheticMarketReadError("Catálogo as_of não corresponde à evidência do ativo.");
  }
}

function cloneObservation(observation: MarketObservationDto): MarketObservationDto {
  return Object.freeze({ ...observation });
}

export class SyntheticMarketReadAdapter implements MarketReadPort {
  constructor(private readonly scenario: string) {}

  async listObservations(): Promise<readonly MarketObservationDto[]> {
    if (this.scenario === "error") {
      throw new SyntheticMarketReadError();
    }

    const fixture = getSyntheticFixture(this.scenario);
    if (!fixture) {
      throw new SyntheticMarketReadError("Cenário sintético desconhecido.");
    }

    fixture.observations.forEach(validateObservation);
    return Object.freeze(fixture.observations.map(cloneObservation));
  }

  async getMarketDetail(asset: string): Promise<MarketDetailDto | null> {
    if (this.scenario === "error") {
      throw new SyntheticMarketReadError();
    }

    const fixture = getSyntheticFixture(this.scenario);
    if (!fixture) {
      throw new SyntheticMarketReadError("Cenário sintético desconhecido.");
    }

    const observation = fixture.observations.find((candidate) => candidate.asset === asset);
    if (!observation) {
      return null;
    }

    validateObservation(observation);
    const sourceHistory = fixture.historyByAsset[asset] ?? [];
    const asOfCatalog = fixture.asOfCatalogByAsset[asset] ?? [];
    validateHistory(sourceHistory);
    validateAsOfCatalog(asOfCatalog, sourceHistory);

    return Object.freeze({
      observation: cloneObservation(observation),
      history: Object.freeze(sourceHistory.map((point) => Object.freeze({ ...point }))),
    });
  }

  async queryResearchHistory(query: ResearchTemporalQuery): Promise<ResearchTemporalResult> {
    if (this.scenario === "error") {
      throw new SyntheticMarketReadError();
    }

    const fixture = getSyntheticFixture(this.scenario);
    if (!fixture) {
      throw new SyntheticMarketReadError("Cenário sintético desconhecido.");
    }

    const manifest = fixture.researchSeriesByAsset[query.asset]?.[query.interval] ?? null;
    const asOfCatalog = fixture.asOfCatalogByAsset[query.asset] ?? [];
    return evaluateResearchTemporalQuery(Object.freeze({ ...query }), manifest, asOfCatalog);
  }
}
