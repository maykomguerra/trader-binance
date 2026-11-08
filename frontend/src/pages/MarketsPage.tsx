import { useCallback, useEffect, useState } from "react";
import type { MarketReadPort } from "../data/market-read-port";
import type { MarketDetailDto, MarketObservationDto } from "../model";
import { AssetList } from "../components/AssetList";
import { MarketDetail } from "../components/MarketDetail";
import { StatePanel } from "../components/StatePanel";

interface MarketsPageProps {
  readonly adapter: MarketReadPort;
  readonly scenario: string;
}

export function MarketsPage({ adapter, scenario }: MarketsPageProps) {
  const [observations, setObservations] = useState<readonly MarketObservationDto[]>([]);
  const [selectedAsset, setSelectedAsset] = useState("");
  const [detail, setDetail] = useState<MarketDetailDto | null>(null);
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);

  const retry = useCallback(() => setAttempt((current) => current + 1), []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(false);
    setDetail(null);

    void adapter.listObservations()
      .then((result) => {
        if (!active) return;
        setObservations(result);
        setSelectedAsset(result[0]?.asset ?? "");
      })
      .catch(() => {
        if (active) {
          setObservations([]);
          setSelectedAsset("");
          setError(true);
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => { active = false; };
  }, [adapter, attempt]);

  useEffect(() => {
    let active = true;
    if (!selectedAsset) {
      setDetail(null);
      return () => { active = false; };
    }

    void adapter.getMarketDetail(selectedAsset)
      .then((result) => {
        if (active) setDetail(result);
      })
      .catch(() => {
        if (active) {
          setDetail(null);
          setError(true);
        }
      });

    return () => { active = false; };
  }, [adapter, selectedAsset]);

  return (
    <div className="page-stack">
      <section className="page-heading">
        <div>
          <p className="eyebrow">Mercados · cenário {scenario.toUpperCase()}</p>
          <h1>Universo demonstrativo</h1>
          <p>Selecione um ativo fictício para inspecionar valores, proveniência e histórico local.</p>
        </div>
        <div className="read-only-chip"><span aria-hidden="true">◉</span> Somente leitura</div>
      </section>

      <p className="sr-only" aria-live="polite">
        {selectedAsset ? `Ativo selecionado: ${selectedAsset}` : "Nenhum ativo selecionado"}
      </p>

      {loading ? <div className="loading-line" role="status">Carregando cenário local…</div> : null}
      {!loading && error ? (
        <StatePanel
          state="ERROR"
          title="Falha explícita no adaptador local"
          description="O detalhe não foi preenchido com fallback. O retry apenas repete a leitura da mesma fixture."
          actionLabel="Tentar novamente"
          onAction={retry}
        />
      ) : null}
      {!loading && !error && observations.length === 0 ? (
        <StatePanel
          state="EMPTY"
          title="Nenhum ativo sintético disponível"
          description="Não há seleção nem linha de histórico porque a coleção retornada está vazia."
        />
      ) : null}

      {!loading && !error && observations.length > 0 ? (
        <div className="markets-layout">
          <AssetList observations={observations} selectedAsset={selectedAsset} onSelect={setSelectedAsset} />
          {detail ? (
            <MarketDetail detail={detail} />
          ) : (
            <StatePanel
              state="UNAVAILABLE"
              title="Detalhe não disponível"
              description="Nenhum detalhe sintético foi encontrado para o ativo selecionado."
            />
          )}
        </div>
      ) : null}

      <div className="feature-evidence-boundary" role="note">
        Apenas dados sintéticos locais. Nenhuma conexão à Binance ou serviço de execução.
      </div>
    </div>
  );
}
