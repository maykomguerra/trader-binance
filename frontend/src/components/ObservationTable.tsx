import { AvailabilityBadge } from "./AvailabilityBadge";
import { formatPercent, formatSyntheticValue, formatUtc, type MarketObservationDto } from "../model";

interface ObservationTableProps {
  readonly observations: readonly MarketObservationDto[];
}

export function ObservationTable({ observations }: ObservationTableProps) {
  return (
    <div className="table-wrap">
      <table>
        <caption className="sr-only">Últimas observações dos ativos sintéticos</caption>
        <thead>
          <tr>
            <th scope="col">Ativo</th>
            <th scope="col">Valor sintético</th>
            <th scope="col">Variação</th>
            <th scope="col">Origem e qualidade</th>
            <th scope="col">Referência UTC</th>
            <th scope="col">Disponibilidade</th>
          </tr>
        </thead>
        <tbody>
          {observations.map((observation) => (
            <tr key={observation.asset}>
              <td>
                <strong>{observation.asset}</strong>
                <span className="cell-secondary">{observation.displayName}</span>
              </td>
              <td>
                <span className="numeric-value">{formatSyntheticValue(observation.price)}</span>
                <span className="cell-secondary">synthetic value</span>
              </td>
              <td className={observation.changePercent !== null && observation.changePercent < 0 ? "negative" : "positive"}>
                {formatPercent(observation.changePercent)}
              </td>
              <td>
                {observation.source ?? "—"}
                <span className="cell-secondary">{observation.quality ?? "—"}</span>
              </td>
              <td>{formatUtc(observation.asOf)}</td>
              <td><AvailabilityBadge availability={observation.availability} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
