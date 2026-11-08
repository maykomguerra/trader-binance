import { AvailabilityBadge } from "./AvailabilityBadge";
import { formatPercent, formatSyntheticValue, type MarketObservationDto } from "../model";

interface AssetListProps {
  readonly observations: readonly MarketObservationDto[];
  readonly selectedAsset: string;
  readonly onSelect: (asset: string) => void;
}

export function AssetList({ observations, selectedAsset, onSelect }: AssetListProps) {
  return (
    <section className="asset-list-panel" aria-labelledby="asset-list-title">
      <div className="section-heading compact">
        <div>
          <p className="eyebrow">Universo local</p>
          <h2 id="asset-list-title">Ativos sintéticos</h2>
        </div>
        <span className="count-chip">{observations.length}</span>
      </div>
      <div className="asset-list" aria-label="Lista de ativos sintéticos">
        {observations.map((observation) => {
          const selected = observation.asset === selectedAsset;
          return (
            <button
              className={`asset-row${selected ? " selected" : ""}`}
              type="button"
              aria-pressed={selected}
              onClick={() => onSelect(observation.asset)}
              key={observation.asset}
            >
              <span>
                <strong>{observation.asset}</strong>
                <small>{observation.displayName}</small>
              </span>
              <span className="asset-row-values">
                <strong>{formatSyntheticValue(observation.price)}</strong>
                <small className={observation.changePercent !== null && observation.changePercent < 0 ? "negative" : "positive"}>
                  {formatPercent(observation.changePercent)}
                </small>
              </span>
              <AvailabilityBadge availability={observation.availability} />
            </button>
          );
        })}
      </div>
    </section>
  );
}
