import { useCallback, useEffect, useState } from "react";
import type { MarketReadPort } from "../data/market-read-port";
import type { MarketObservationDto } from "../model";
import { formatUtc } from "../model";
import { AvailabilityBadge } from "../components/AvailabilityBadge";
import { ObservationTable } from "../components/ObservationTable";
import { StatePanel } from "../components/StatePanel";
import { OfflineIndicatorsPanel } from "../components/OfflineIndicatorsPanel";

interface DashboardPageProps {
  readonly adapter: MarketReadPort;
  readonly scenario: string;
}

export function DashboardPage({ adapter, scenario }: DashboardPageProps) {
  const [observations, setObservations] = useState<readonly MarketObservationDto[]>([]);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);

  const load = useCallback(() => setAttempt((current) => current + 1), []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(false);

    void adapter.listObservations()
      .then((result) => {
        if (active) setObservations(result);
      })
      .catch(() => {
        if (active) {
          setObservations([]);
          setError(true);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => { active = false; };
  }, [adapter, attempt]);

  const latestAsOf = observations.find((observation) => observation.asOf)?.asOf ?? null;
  const availableCount = observations.filter((observation) => observation.availability === "NORMAL").length;

  return (
    <div className="page-stack">
      <section className="hero-panel">
        <div>
          <p className="eyebrow">Dashboard · cenário {scenario.toUpperCase()}</p>
          <h1>Clareza primeiro.<br />Ação nenhuma.</h1>
          <p className="hero-copy">
            Uma leitura local e determinística do ambiente demonstrativo, com origem,
            qualidade e disponibilidade sempre visíveis.
          </p>
        </div>
        <div className="hero-seal" aria-label="Ambiente seguro e offline">
          <span>100%</span>
          <strong>sintético</strong>
          <small>zero conexão externa</small>
        </div>
      </section>

      {loading ? <div className="loading-line" role="status">Carregando cenário local…</div> : null}
      {!loading && error ? (
        <StatePanel
          state="ERROR"
          title="Falha explícita no adaptador local"
          description="Nenhum dado alternativo foi inventado. Tente novamente para reproduzir o comportamento seguro."
          actionLabel="Tentar novamente"
          onAction={load}
        />
      ) : null}
      {!loading && !error && observations.length === 0 ? (
        <StatePanel
          state="EMPTY"
          title="Nenhum ativo sintético neste cenário"
          description="A consulta local foi concluída com sucesso e retornou uma coleção vazia."
        />
      ) : null}

      {!loading && !error && observations.length > 0 ? (
        <>
          <section className="metrics-grid" aria-label="Resumo do cenário">
            <article className="metric-card accent-card">
              <span>Ativos acompanhados</span>
              <strong>{observations.length}</strong>
              <small>universo declarado</small>
            </article>
            <article className="metric-card">
              <span>Disponíveis no cenário</span>
              <strong>{availableCount}</strong>
              <small>sem inferir ausências</small>
            </article>
            <article className="metric-card wide-metric">
              <span>Referência do cenário</span>
              <strong className="metric-date">{formatUtc(latestAsOf)}</strong>
              <small>timestamp fixo da fixture</small>
            </article>
            <article className="metric-card status-metric">
              <span>Estado do primeiro ativo</span>
              <AvailabilityBadge availability={observations[0]?.availability ?? "UNAVAILABLE"} />
              <small>sem promoção silenciosa</small>
            </article>
          </section>

          {observations.some((observation) => observation.availability === "STALE") ? (
            <div className="notice notice-stale" role="status">
              <strong>Dados defasados.</strong> Os últimos valores sintéticos conhecidos foram preservados com seu timestamp original.
            </div>
          ) : null}

          {observations.every((observation) => observation.availability === "UNAVAILABLE") ? (
            <div className="notice notice-unavailable" role="status">
              <strong>Valores indisponíveis.</strong> Ausências permanecem nulas e nunca são apresentadas como zero.
            </div>
          ) : null}

          <section className="data-panel" aria-labelledby="latest-title">
            <div className="section-heading">
              <div>
                <p className="eyebrow">Leitura local</p>
                <h2 id="latest-title">Observações do cenário</h2>
              </div>
              <span className="metadata-chip">Fixture determinística</span>
            </div>
            <ObservationTable observations={observations} />
          </section>
        </>
      ) : null}

      <OfflineIndicatorsPanel scenario={scenario} />
    </div>
  );
}
