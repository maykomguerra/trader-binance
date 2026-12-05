import { AvailabilityBadge } from "./AvailabilityBadge";
import { HistoryChart } from "./HistoryChart";
import { formatPercent, formatSyntheticValue, formatUtc, type MarketDetailDto } from "../model";

interface MarketDetailProps {
  readonly detail: MarketDetailDto;
}

export function MarketDetail({ detail }: MarketDetailProps) {
  const { observation, history } = detail;

  return (
    <article className="market-detail" aria-labelledby="market-detail-title">
      <header className="market-detail-header">
        <div>
          <p className="eyebrow">Ativo selecionado</p>
          <h2 id="market-detail-title">{observation.asset}</h2>
          <p>{observation.displayName}</p>
        </div>
        <AvailabilityBadge availability={observation.availability} />
      </header>

      <div className="detail-metrics">
        <div>
          <span>Valor sintético</span>
          <strong>{formatSyntheticValue(observation.price)}</strong>
        </div>
        <div>
          <span>Variação</span>
          <strong className={observation.changePercent !== null && observation.changePercent < 0 ? "negative" : "positive"}>
            {formatPercent(observation.changePercent)}
          </strong>
        </div>
        <div>
          <span>Referência</span>
          <strong className="detail-date">{formatUtc(observation.asOf)}</strong>
        </div>
      </div>

      <HistoryChart asset={observation.asset} points={history} />

      <dl className="provenance-grid">
        <div><dt>Origem</dt><dd>{observation.source ?? "—"}</dd></div>
        <div><dt>Qualidade</dt><dd>{observation.quality ?? "—"}</dd></div>
        <div><dt>Natureza</dt><dd>Exclusivamente sintética</dd></div>
      </dl>
    </article>
  );
}
