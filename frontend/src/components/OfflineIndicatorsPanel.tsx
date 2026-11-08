import { formatUtc } from "../model";
import { readOfflineIndicators, OFFLINE_DATASET_ID } from "../data/offline-indicators";
import { StatePanel } from "./StatePanel";
import "./OfflineIndicatorsPanel.css";

interface OfflineIndicatorsPanelProps {
  readonly scenario: string;
}

const negativeContent = {
  EMPTY: {
    title: "Sem candles para calcular indicadores",
    description: "O cenário local não oferece uma sequência de candles. Nenhum valor é inventado.",
  },
  STALE: {
    title: "Indicadores bloqueados: dados defasados",
    description: "O verificador Python retornou STALE_CANDLE. Valores antigos não são promovidos como válidos.",
  },
  ERROR: {
    title: "Falha na evidência offline dos indicadores",
    description: "Falha simulada ou artefato incompatível. Nenhum cálculo alternativo é realizado no navegador.",
  },
  UNAVAILABLE: {
    title: "Indicadores indisponíveis",
    description: "Sem evidência admitida. A ausência não é representada por zero.",
  },
} as const;

export function OfflineIndicatorsPanel({ scenario }: OfflineIndicatorsPanelProps) {
  const data = readOfflineIndicators(scenario);
  return (
    <section className="data-panel tb004-panel" aria-labelledby="tb004-indicators-title">
      <div className="section-heading">
        <div>
          <p className="eyebrow">TB-004 · Núcleo quantitativo Python</p>
          <h2 id="tb004-indicators-title">Indicadores offline · EMA e SMA</h2>
        </div>
        <span className="metadata-chip">Exportação JSON local · sem API</span>
      </div>
      <div className="tb004-body">
        <div className="tb004-facts">
          <div><span>Par de referência</span><strong>{data.symbol} · 1m</strong></div>
          <div><span>Origem</span><strong>Fixture sintética Python</strong></div>
          <div><span>Corte UTC</span><strong>{formatUtc(data.as_of_utc)}</strong></div>
          <div><span>Qualidade no corte</span><strong>{data.quality.status} · {data.quality.reason}</strong></div>
        </div>
        <p className="tb004-note">
          Este par é apenas um rótulo demonstrativo. Os preços não vieram da Binance.
          A qualidade descreve o corte histórico sintético, não uma cotação atual nem um sinal de compra.
        </p>
        {data.status === "READY" ? (
          <div className="tb004-cards" aria-label="Valores dos indicadores calculados em Python">
            {data.indicators.map((indicator) => (
              <article className="tb004-indicator" key={indicator.kind}>
                <div className="tb004-indicator-top">
                  <strong>{indicator.kind === "EMA_CLOSE" ? "EMA" : "SMA"} {indicator.period}</strong>
                  <span>Fechamento de candle · sintético</span>
                </div>
                <div className="tb004-decimal">{indicator.decimal_value.replace(".", ",")}</div>
                <p>Valor decimal original: <code>{indicator.decimal_value}</code></p>
                <p>Referência: {formatUtc(indicator.candle_close_utc)}</p>
                <details>
                  <summary>Proveniência: {indicator.input_event_ids.length} candles</summary>
                  <code>{indicator.input_event_ids.join(" · ")}</code>
                </details>
              </article>
            ))}
          </div>
        ) : (
          <StatePanel
            state={data.status}
            title={negativeContent[data.status].title}
            description={negativeContent[data.status].description}
          />
        )}
        <div className="tb004-foot">
          <span>Dataset {OFFLINE_DATASET_ID}</span>
          <span>Somente leitura · sem ordens · nenhum cálculo em JavaScript</span>
        </div>
      </div>
    </section>
  );
}
