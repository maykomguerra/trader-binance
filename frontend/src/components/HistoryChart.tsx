import { useState } from "react";
import { formatSyntheticValue, formatUtc, type HistoryPointDto } from "../model";
import { strictUtcEpoch } from "../research/temporal-query";

interface HistoryChartExploration {
  readonly resetIdentity: string;
}

interface HistoryChartProps {
  readonly asset: string;
  readonly points: readonly HistoryPointDto[];
  readonly exploration?: HistoryChartExploration;
}

interface ViewportState {
  readonly resetIdentity: string;
  readonly total: number;
  readonly first: number;
  readonly last: number;
}

interface ValidatedPoint extends HistoryPointDto {
  readonly epoch: number;
}

const WIDTH = 720;
const HEIGHT = 260;
const PADDING = 28;
const LEFT = PADDING;
const RIGHT = WIDTH - PADDING;
const TOP = PADDING;
const BOTTOM = HEIGHT - PADDING;
const PLOT_WIDTH = RIGHT - LEFT;
const PLOT_HEIGHT = BOTTOM - TOP;

function DefaultHistoryChart({ asset, points }: Omit<HistoryChartProps, "exploration">) {
  if (points.length === 0) {
    return (
      <div className="chart-empty" role="status">
        <span aria-hidden="true">⌁</span>
        Histórico sintético não disponível para este cenário.
      </div>
    );
  }

  const prices = points.map((point) => point.price);
  const min = Math.min(...prices);
  const max = Math.max(...prices);
  const range = max - min || 1;
  const step = points.length === 1 ? 0 : (WIDTH - PADDING * 2) / (points.length - 1);
  const plotted = points.map((point, index) => ({
    ...point,
    x: PADDING + index * step,
    y: HEIGHT - PADDING - ((point.price - min) / range) * (HEIGHT - PADDING * 2),
  }));
  const polyline = plotted.map((point) => `${point.x},${point.y}`).join(" ");
  const titleId = `history-${asset.toLowerCase()}-title`;
  const descriptionId = `history-${asset.toLowerCase()}-description`;

  return (
    <figure className="history-figure">
      <div className="chart-heading">
        <div>
          <p className="eyebrow">Série demonstrativa</p>
          <h3>Histórico de {asset}</h3>
        </div>
        <div className="chart-range">
          <span>Mín. {formatSyntheticValue(min)}</span>
          <span>Máx. {formatSyntheticValue(max)}</span>
        </div>
      </div>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-labelledby={`${titleId} ${descriptionId}`}>
        <title id={titleId}>Histórico sintético de {asset}</title>
        <desc id={descriptionId}>
          Série local determinística com {points.length} observações, de {formatSyntheticValue(points[0]?.price ?? null)} a {formatSyntheticValue(points.at(-1)?.price ?? null)}.
        </desc>
        <g className="grid-lines" aria-hidden="true">
          {[0, 1, 2, 3].map((line) => {
            const y = PADDING + (line * (HEIGHT - PADDING * 2)) / 3;
            return <line x1={PADDING} x2={WIDTH - PADDING} y1={y} y2={y} key={line} />;
          })}
        </g>
        <polyline className="history-area-line" points={polyline} fill="none" />
        {plotted.map((point) => (
          <circle cx={point.x} cy={point.y} r="5" key={point.timestamp}>
            <title>{formatUtc(point.timestamp)} — {formatSyntheticValue(point.price)}</title>
          </circle>
        ))}
      </svg>
      <figcaption>
        Unidade: synthetic value · origem fixa e local · sem cotação de mercado
      </figcaption>
      <ol className="sr-only">
        {points.map((point) => (
          <li key={point.timestamp}>{formatUtc(point.timestamp)}: {formatSyntheticValue(point.price)}</li>
        ))}
      </ol>
    </figure>
  );
}

function validateExplorationPoints(points: readonly HistoryPointDto[]): readonly ValidatedPoint[] | null {
  const validated: ValidatedPoint[] = [];
  let previousEpoch: number | null = null;

  for (const point of points) {
    const epoch = strictUtcEpoch(point.timestamp);
    if (
      epoch === null ||
      !Number.isFinite(point.price) ||
      point.price <= 0 ||
      (previousEpoch !== null && epoch <= previousEpoch)
    ) {
      return null;
    }
    validated.push({ ...point, epoch });
    previousEpoch = epoch;
  }

  return validated;
}

function clamp(value: number, minimum: number, maximum: number): number {
  return Math.min(maximum, Math.max(minimum, value));
}

function centeredViewport(first: number, last: number, total: number, newLength: number) {
  const center = (first + last) / 2;
  const newFirst = clamp(Math.floor(center - (newLength - 1) / 2), 0, total - newLength);
  return { first: newFirst, last: newFirst + newLength - 1 };
}

function ExplorationHistoryChart({ asset, points, exploration }: Required<HistoryChartProps>) {
  const total = points.length;
  const [storedViewport, setStoredViewport] = useState<ViewportState>(() => ({
    resetIdentity: exploration.resetIdentity,
    total,
    first: 0,
    last: Math.max(0, total - 1),
  }));

  if (total === 0) {
    return (
      <div className="chart-empty" role="status">
        <span aria-hidden="true">⌁</span>
        Histórico sintético não disponível para este cenário.
      </div>
    );
  }

  const validated = validateExplorationPoints(points);
  if (validated === null) {
    return (
      <div className="chart-empty chart-exploration-error" role="alert">
        Evidência histórica inválida ou contraditória. O gráfico foi ocultado com segurança.
      </div>
    );
  }

  const fullViewport = { first: 0, last: total - 1 };
  const viewport = storedViewport.resetIdentity === exploration.resetIdentity && storedViewport.total === total
    ? { first: storedViewport.first, last: storedViewport.last }
    : fullViewport;
  const length = viewport.last - viewport.first + 1;
  const minimumLength = Math.min(3, total);
  const visible = validated.slice(viewport.first, viewport.last + 1);
  const prices = visible.map((point) => point.price);
  const min = Math.min(...prices);
  const max = Math.max(...prices);
  const start = visible[0].epoch;
  const end = visible.at(-1)!.epoch;
  const plotted = visible.map((point) => ({
    ...point,
    x: visible.length === 1 ? LEFT + PLOT_WIDTH / 2 : LEFT + ((point.epoch - start) / (end - start)) * PLOT_WIDTH,
    y: min === max ? TOP + PLOT_HEIGHT / 2 : BOTTOM - ((point.price - min) / (max - min)) * PLOT_HEIGHT,
  }));
  const polyline = plotted.map((point) => `${point.x},${point.y}`).join(" ");
  const titleId = `history-${asset.toLowerCase()}-exploration-title`;
  const descriptionId = `history-${asset.toLowerCase()}-exploration-description`;
  const isFull = viewport.first === 0 && viewport.last === total - 1;
  const firstVisible = visible[0];
  const lastVisible = visible.at(-1)!;

  const commitViewport = (next: { readonly first: number; readonly last: number }) => {
    setStoredViewport({
      resetIdentity: exploration.resetIdentity,
      total,
      first: next.first,
      last: next.last,
    });
  };

  const zoomIn = () => {
    if (length <= minimumLength) return;
    const newLength = Math.max(minimumLength, Math.ceil(length / 2));
    commitViewport(centeredViewport(viewport.first, viewport.last, total, newLength));
  };

  const zoomOut = () => {
    if (isFull) return;
    const newLength = Math.min(total, Math.max(length + 1, Math.ceil(length * 2)));
    commitViewport(centeredViewport(viewport.first, viewport.last, total, newLength));
  };

  const previous = () => {
    if (viewport.first === 0) return;
    const stride = Math.max(1, Math.floor(length / 2));
    const first = Math.max(0, viewport.first - stride);
    commitViewport({ first, last: first + length - 1 });
  };

  const next = () => {
    if (viewport.last === total - 1) return;
    const stride = Math.max(1, Math.floor(length / 2));
    const first = Math.min(total - length, viewport.first + stride);
    commitViewport({ first, last: first + length - 1 });
  };

  return (
    <figure className="history-figure history-figure-exploration">
      <div className="chart-heading">
        <div>
          <p className="eyebrow">Série demonstrativa · exploração local</p>
          <h3>Histórico de {asset}</h3>
        </div>
        <div className="chart-range" aria-label="Extremos da viewport">
          <span>Mín. da viewport {formatSyntheticValue(min)}</span>
          <span>Máx. da viewport {formatSyntheticValue(max)}</span>
        </div>
      </div>

      <div className="chart-exploration-counts" aria-label="Contagens do gráfico">
        <span>Viewport: {length}</span>
        <span>Total elegível: {total}</span>
      </div>

      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-labelledby={titleId}
        aria-describedby={descriptionId}
      >
        <title id={titleId}>Histórico sintético de {asset}</title>
        <desc id={descriptionId}>
          Série local determinística com {total} observações elegíveis. Viewport UTC de {formatUtc(firstVisible.timestamp)} até {formatUtc(lastVisible.timestamp)}, com {length} pontos de {total}. Valor inicial {formatSyntheticValue(firstVisible.price)} e valor final {formatSyntheticValue(lastVisible.price)}.
        </desc>
        <g className="grid-lines" aria-hidden="true">
          {[0, 1, 2, 3].map((line) => {
            const y = PADDING + (line * (HEIGHT - PADDING * 2)) / 3;
            return <line x1={PADDING} x2={WIDTH - PADDING} y1={y} y2={y} key={line} />;
          })}
        </g>
        <polyline className="history-area-line" points={polyline} fill="none" />
        {plotted.map((point) => {
          const label = `${formatUtc(point.timestamp)} — ${formatSyntheticValue(point.price)}`;
          return (
            <circle
              aria-label={label}
              cx={point.x}
              cy={point.y}
              key={point.timestamp}
              r="5"
              role="img"
            >
              <title>{label}</title>
            </circle>
          );
        })}
      </svg>

      <div className="chart-boundary-labels" aria-hidden="true">
        <span>{formatUtc(firstVisible.timestamp)}</span>
        <span>{formatUtc(lastVisible.timestamp)}</span>
      </div>

      <div className="chart-exploration-controls" aria-label="Exploração do gráfico histórico" role="group">
        <button type="button" onClick={zoomIn} disabled={length <= minimumLength}>Aproximar</button>
        <button type="button" onClick={zoomOut} disabled={isFull}>Afastar</button>
        <button type="button" onClick={previous} disabled={viewport.first === 0}>Anterior</button>
        <button type="button" onClick={next} disabled={viewport.last === total - 1}>Próximo</button>
        <button type="button" onClick={() => commitViewport(fullViewport)} disabled={isFull}>Restaurar visão completa</button>
      </div>

      <p className="chart-viewport-status" aria-live="polite" aria-atomic="true">
        Viewport de {formatUtc(firstVisible.timestamp)} até {formatUtc(lastVisible.timestamp)}. {length} de {total} pontos elegíveis.
      </p>
      <figcaption>
        Unidade: synthetic value · origem fixa e local · sem cotação de mercado
      </figcaption>
      <ol className="sr-only">
        {visible.map((point) => (
          <li key={point.timestamp}>{formatUtc(point.timestamp)}: {formatSyntheticValue(point.price)}</li>
        ))}
      </ol>
    </figure>
  );
}

export function HistoryChart(props: HistoryChartProps) {
  if (props.exploration === undefined) {
    return <DefaultHistoryChart asset={props.asset} points={props.points} />;
  }
  return <ExplorationHistoryChart {...props} exploration={props.exploration} />;
}
