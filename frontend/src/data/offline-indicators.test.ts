import { describe, expect, it } from "vitest";
import artifact from "../generated/tb004-indicators.json";
import { isValidOfflineArtifact, readOfflineIndicators } from "./offline-indicators";

describe("TB-004 Python exported static indicator contract", () => {
  it("admite o artefato original e exibe valores decimais como texto", () => {
    expect(isValidOfflineArtifact(artifact)).toBe(true);
    const normal = readOfflineIndicators("normal");
    expect(normal.status).toBe("READY");
    expect(normal.quality).toEqual({ status: "GOOD", reason: "USABLE" });
    expect(normal.indicators.map((x) => x.decimal_value)).toEqual(["100.04", "100.0400"]);
    expect(normal.indicators[0].input_event_ids).toEqual([
      "tb004-synthetic-2", "tb004-synthetic-3", "tb004-synthetic-4",
    ]);
  });

  it("bloqueia os quatro cenários sem indicadores válidos", () => {
    for (const [scenario, status] of [
      ["empty", "EMPTY"], ["stale", "STALE"], ["error", "ERROR"], ["unavailable", "UNAVAILABLE"],
    ] as const) {
      const data = readOfflineIndicators(scenario);
      expect(data.status).toBe(status);
      expect(data.indicators).toEqual([]);
    }
    expect(readOfflineIndicators("stale").quality.reason).toBe("STALE_CANDLE");
  });

  it("falha fechado quando o arquivo não é sintético ou está fora do schema", () => {
    const malformed = JSON.parse(JSON.stringify(artifact));
    malformed.synthetic = false;
    expect(isValidOfflineArtifact(malformed)).toBe(false);
    const denied = readOfflineIndicators("normal", malformed);
    expect(denied.status).toBe("ERROR");
    expect(denied.indicators).toEqual([]);
  });

  it("nunca aceita Decimal exportado como number JS nem indicador em cenário STALE", () => {
    const tampered = JSON.parse(JSON.stringify(artifact));
    tampered.scenarios.normal.indicators[0].decimal_value = 100.04;
    expect(readOfflineIndicators("normal", tampered).status).toBe("ERROR");
    const leaked = JSON.parse(JSON.stringify(artifact));
    leaked.scenarios.stale.indicators.push(leaked.scenarios.normal.indicators[0]);
    expect(readOfflineIndicators("stale", leaked).status).toBe("ERROR");
  });

  it("não aceita cenário desconhecido nem fallback silencioso para normal", () => {
    expect(readOfflineIndicators("other").status).toBe("ERROR");
    expect(readOfflineIndicators("other").indicators).toHaveLength(0);
  });
});
