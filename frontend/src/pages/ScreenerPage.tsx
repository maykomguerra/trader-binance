import { useCallback, useEffect, useMemo, useState } from "react";
import { AvailabilityBadge } from "../components/AvailabilityBadge";
import { StatePanel } from "../components/StatePanel";
import type { MarketReadPort } from "../data/market-read-port";
import {
  SCREENER_ADAPTER_FAILURE,
  SCREENER_DEFAULT_FILTERS,
  projectScreener,
  type ScreenerExactTextFilter,
  type ScreenerFilters,
  type ScreenerInput,
  type ScreenerDiagnosticCode,
  type ScreenerProjection,
  type ScreenerTextOption,
} from "../data/screener";
import {
  formatPercent,
  formatSyntheticValue,
  formatUtc,
} from "../model";

interface ScreenerPageProps {
  readonly adapter: MarketReadPort;
  readonly scenario: string;
}

const diagnosticLabels: Readonly<Record<ScreenerDiagnosticCode, string>> = {
  NO_OBSERVATIONS: "Consulta local concluída sem observações.",
  FILTERS_NO_MATCH: "A coleção admitida não contém correspondências para os filtros.",
  DECLARED_STALE: "A fixture declara os dados como defasados; nenhum relógio foi consultado.",
  VALUES_UNAVAILABLE: "Valores e referência UTC estão ausentes na evidência local.",
  ADAPTER_FAILURE: "O adaptador local rejeitou a leitura.",
  INCONSISTENT_COLLECTION: "A coleção contradiz o cenário ou suas próprias evidências.",
  INVALID_FILTER: "O conjunto de filtros é inválido.",
};

function explicitText(value: string | null): string {
  return value ?? "Ausente";
}

function optionValue(option: ScreenerTextOption): string {
  return option.mode === "ABSENT" ? "ABSENT" : `EXACT:${option.value}`;
}

function decodeTextFilter(
  value: string,
  options: readonly ScreenerTextOption[],
): ScreenerExactTextFilter {
  if (value === "ALL") {
    return { mode: "ALL" };
  }
  if (value === "ABSENT") {
    return { mode: "ABSENT" };
  }

  const option = options.find(
    (candidate) => candidate.mode === "EXACT" && optionValue(candidate) === value,
  );
  return option?.mode === "EXACT"
    ? { mode: "EXACT", value: option.value }
    : { mode: "ALL" };
}

function selectedTextFilterValue(filter: ScreenerExactTextFilter): string {
  return filter.mode === "ALL"
    ? "ALL"
    : filter.mode === "ABSENT"
      ? "ABSENT"
      : `EXACT:${filter.value}`;
}

function FilterSelect({
  id,
  label,
  value,
  options,
  onChange,
}: {
  readonly id: string;
  readonly label: string;
  readonly value: ScreenerExactTextFilter;
  readonly options: readonly ScreenerTextOption[];
  readonly onChange: (value: ScreenerExactTextFilter) => void;
}) {
  return (
    <label className="screener-filter" htmlFor={id}>
      <span>{label}</span>
      <select
        id={id}
        value={selectedTextFilterValue(value)}
        onChange={(event) => onChange(decodeTextFilter(event.target.value, options))}
      >
        <option value="ALL">Todas</option>
        {options.map((option) => (
          <option key={optionValue(option)} value={optionValue(option)}>
            {option.mode === "ABSENT" ? "Ausente" : option.value}
          </option>
        ))}
      </select>
    </label>
  );
}

export function ScreenerPage({ adapter, scenario }: ScreenerPageProps) {
  const [input, setInput] = useState<ScreenerInput | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [filters, setFilters] = useState<ScreenerFilters>(SCREENER_DEFAULT_FILTERS);
  const retry = useCallback(() => setAttempt((current) => current + 1), []);

  useEffect(() => {
    setFilters(SCREENER_DEFAULT_FILTERS);
  }, [scenario]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setInput(null);

    void adapter
      .listObservations()
      .then((observations) => {
        if (active) setInput(observations);
      })
      .catch(() => {
        if (active) setInput(SCREENER_ADAPTER_FAILURE);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [adapter, attempt]);

  const projection: ScreenerProjection | null = useMemo(
    () => (input === null ? null : projectScreener(scenario, input, filters)),
    [filters, input, scenario],
  );

  const clearFilters = useCallback(() => {
    setFilters(SCREENER_DEFAULT_FILTERS);
  }, []);

  return (
    <div className="page-stack screener-page">
      <section className="page-heading screener-heading">
        <div>
          <p className="eyebrow">Screener · cenário {scenario.toUpperCase()}</p>
          <h1>Screener local</h1>
          <p>
            Busca e filtros reproduzíveis sobre observações sintéticas já disponíveis,
            sem ranking, recomendação ou aquisição externa.
          </p>
        </div>
        <div className="read-only-chip">
          <span aria-hidden="true">◉</span> Somente leitura
        </div>
      </section>

      <section
        className="screener-boundary"
        role="note"
        aria-label="Limites permanentes do screener"
      >
        <strong>DEMO · OFFLINE · SINTÉTICO</strong>
        <span>
          Conectividade externa: <b>NÃO MEDIDA</b> (<code>NOT_MEASURED</code>)
        </span>
        <small>Ordem original do adaptador; nenhum score ou oportunidade.</small>
      </section>

      <section className="screener-filter-panel" aria-labelledby="screener-filters-title">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Seleção local</p>
            <h2 id="screener-filters-title">Filtros do Screener</h2>
          </div>
          <button className="button-secondary" type="button" onClick={clearFilters}>
            Limpar filtros
          </button>
        </div>

        <div className="screener-filter-grid">
          <label className="screener-filter" htmlFor="screener-query">
            <span>Ativo ou nome</span>
            <input
              id="screener-query"
              type="search"
              value={filters.query}
              placeholder="Ex.: DEMO-A ou Aurora"
              onChange={(event) =>
                setFilters((current) => ({ ...current, query: event.target.value }))
              }
            />
          </label>

          <label className="screener-filter" htmlFor="screener-availability">
            <span>Disponibilidade</span>
            <select
              id="screener-availability"
              value={filters.availability}
              onChange={(event) =>
                setFilters((current) => ({
                  ...current,
                  availability: event.target.value as ScreenerFilters["availability"],
                }))
              }
            >
              <option value="ALL">Todas</option>
              <option value="NORMAL">Disponível</option>
              <option value="STALE">Defasado</option>
              <option value="UNAVAILABLE">Indisponível</option>
            </select>
          </label>

          <FilterSelect
            id="screener-source"
            label="Fonte"
            value={filters.source}
            options={projection?.sourceOptions ?? []}
            onChange={(source) => setFilters((current) => ({ ...current, source }))}
          />

          <FilterSelect
            id="screener-quality"
            label="Qualidade"
            value={filters.quality}
            options={projection?.qualityOptions ?? []}
            onChange={(quality) => setFilters((current) => ({ ...current, quality }))}
          />
        </div>
      </section>

      <p className="sr-only" aria-live="polite" aria-atomic="true">
        {loading
          ? "Carregando Screener local."
          : projection
            ? `Estado ${projection.state}. ${projection.admittedRecordCount} registros admitidos; ${projection.matchedRecordCount} correspondências.`
            : "Screener indisponível."}
      </p>

      {loading ? (
        <div className="loading-line" role="status">
          Carregando observações locais…
        </div>
      ) : null}

      {!loading && projection?.state === "ERROR" ? (
        <div className="screener-state-stack">
          <StatePanel
            state="ERROR"
            title="Screener interrompido em modo seguro"
            description={
              (projection.diagnostics[0]
                ? diagnosticLabels[projection.diagnostics[0]]
                : null) ??
              "A coleção local não foi integralmente admitida."
            }
            actionLabel="Tentar novamente"
            onAction={retry}
          />
          <p className="screener-error-code">
            Estado <strong>ERROR</strong> · diagnóstico{" "}
            <code>{projection.diagnostics[0]}</code> · nenhuma identidade,
            contagem ou referência foi exposta.
          </p>
        </div>
      ) : null}

      {!loading && projection && projection.state !== "ERROR" ? (
        <>
          <section className="screener-summary" aria-label="Resumo do Screener">
            <article>
              <span>Estado dos filtros</span>
              <strong>{projection.state}</strong>
              <small>Leitura sintética · sem ordens</small>
            </article>
            <article>
              <span>Registros admitidos</span>
              <strong>{projection.admittedRecordCount}</strong>
              <small>coleção integral validada</small>
            </article>
            <article>
              <span>Correspondências</span>
              <strong>{projection.matchedRecordCount}</strong>
              <small>filtros combinados por AND</small>
            </article>
            <article>
              <span>Referência UTC comum</span>
              <strong className="screener-time">
                {projection.asOf ? (
                  <time dateTime={projection.asOf}>{formatUtc(projection.asOf)}</time>
                ) : (
                  "Ausente"
                )}
              </strong>
              <small>sem relógio do sistema</small>
            </article>
          </section>

          {projection.state === "EMPTY" ? (
            <StatePanel
              state="EMPTY"
              title="Coleção local vazia"
              description="A consulta foi válida e não retornou observações. EMPTY não significa filtro sem correspondência."
            />
          ) : null}

          {projection.state === "NO_MATCH" ? (
            <section className="screener-no-match" role="status">
              <p className="eyebrow">Estado NO_MATCH</p>
              <h2>Nenhum ativo corresponde aos filtros</h2>
              <p>
                A coleção admitida foi preservada; ajuste ou limpe os filtros para
                rever os resultados.
              </p>
            </section>
          ) : null}

          {projection.state === "UNAVAILABLE" ? (
            <StatePanel
              state="UNAVAILABLE"
              title="Valores locais indisponíveis"
              description="As identidades permanecem visíveis, mas valores e referência UTC estão explicitamente ausentes; ausência não é zero."
            />
          ) : null}

          {projection.diagnostics.length > 0 ? (
            <section className="screener-diagnostics" aria-labelledby="screener-diagnostics-title">
              <p className="eyebrow" id="screener-diagnostics-title">
                Diagnóstico declarado
              </p>
              <ul>
                {projection.diagnostics.map((item) => (
                  <li key={item}>
                    <code>{item}</code> — {diagnosticLabels[item]}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {projection.rows.length > 0 ? (
            <section className="screener-results-panel" aria-labelledby="screener-results-title">
              <div className="section-heading">
                <div>
                  <p className="eyebrow">Resultados admitidos</p>
                  <h2 id="screener-results-title">Ativos sintéticos</h2>
                </div>
                <span className="metadata-chip">Ordem do adaptador preservada</span>
              </div>
              <div
                className="screener-table-scroll"
                tabIndex={0}
                aria-label="Tabela rolável de resultados do Screener"
              >
                <table>
                  <caption className="sr-only">
                    Resultados sintéticos e locais do Screener
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Ativo</th>
                      <th scope="col">Preço</th>
                      <th scope="col">Variação</th>
                      <th scope="col">Fonte</th>
                      <th scope="col">Qualidade</th>
                      <th scope="col">Referência UTC</th>
                      <th scope="col">Disponibilidade</th>
                    </tr>
                  </thead>
                  <tbody>
                    {projection.rows.map((row) => (
                      <tr key={row.asset}>
                        <td>
                          <strong>{row.asset}</strong>
                          <small>{row.displayName}</small>
                        </td>
                        <td>{row.valuePresence === "PRESENT" ? formatSyntheticValue(row.price) : "Ausente"}</td>
                        <td>{row.valuePresence === "PRESENT" ? formatPercent(row.changePercent) : "Ausente"}</td>
                        <td>{explicitText(row.source)}</td>
                        <td><code>{explicitText(row.quality)}</code></td>
                        <td>
                          {row.asOf ? (
                            <time dateTime={row.asOf}>{formatUtc(row.asOf)}</time>
                          ) : (
                            "Ausente"
                          )}
                        </td>
                        <td><AvailabilityBadge availability={row.availability} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ) : null}

          <footer className="screener-classification" aria-label="Classificação do Screener">
            <span><b>Dados:</b> {projection.classification.dataClass}</span>
            <span><b>Modo:</b> {projection.classification.operatingMode}</span>
            <span><b>Conectividade:</b> {projection.classification.externalConnectivity}</span>
            <span><b>Ordenação:</b> {projection.classification.ordering}</span>
          </footer>
        </>
      ) : null}
    </div>
  );
}
