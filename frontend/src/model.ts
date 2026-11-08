export type Availability = "NORMAL" | "EMPTY" | "STALE" | "ERROR" | "UNAVAILABLE";

export type Scenario = "normal" | "empty" | "stale" | "error" | "unavailable";

export interface MarketObservationDto {
  readonly asset: string;
  readonly displayName: string;
  readonly synthetic: true;
  readonly price: number | null;
  readonly changePercent: number | null;
  readonly source: string | null;
  readonly quality: string | null;
  readonly asOf: string | null;
  readonly availability: Availability;
}

export interface HistoryPointDto {
  readonly timestamp: string;
  readonly price: number;
}

export interface MarketDetailDto {
  readonly observation: MarketObservationDto;
  readonly history: readonly HistoryPointDto[];
}

export const scenarioOptions: readonly { value: Scenario; label: string; description: string }[] = [
  { value: "normal", label: "Normal", description: "Valores sintéticos disponíveis" },
  { value: "empty", label: "Vazio", description: "Consulta válida sem observações" },
  { value: "stale", label: "Defasado", description: "Último valor conhecido, não atual" },
  { value: "error", label: "Erro", description: "Falha explícita do adaptador" },
  { value: "unavailable", label: "Indisponível", description: "Valores ainda não disponíveis" },
] as const;

export const availabilityLabels: Readonly<Record<Availability, string>> = {
  NORMAL: "Disponível",
  EMPTY: "Sem dados",
  STALE: "Defasado",
  ERROR: "Erro",
  UNAVAILABLE: "Indisponível",
};

export function isScenario(value: string): value is Scenario {
  return scenarioOptions.some((option) => option.value === value);
}

export function formatSyntheticValue(value: number | null): string {
  if (value === null) {
    return "—";
  }

  return new Intl.NumberFormat("pt-BR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value);
}

export function formatPercent(value: number | null): string {
  if (value === null) {
    return "—";
  }

  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(2).replace(".", ",")}%`;
}

export function formatUtc(value: string | null): string {
  if (value === null) {
    return "—";
  }

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "—";
  }

  return new Intl.DateTimeFormat("pt-BR", {
    dateStyle: "short",
    timeStyle: "medium",
    timeZone: "UTC",
  }).format(date) + " UTC";
}
