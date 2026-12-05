import type { MarketDetailDto, MarketObservationDto } from "../model";
import type { ResearchTemporalQuery, ResearchTemporalResult } from "../research/temporal-query";

export interface MarketReadPort {
  listObservations(): Promise<readonly MarketObservationDto[]>;
  getMarketDetail(asset: string): Promise<MarketDetailDto | null>;
  queryResearchHistory(query: ResearchTemporalQuery): Promise<ResearchTemporalResult>;
}
