import { describe, expect, it } from "vitest";
import generated from "../generated/tb011-paper-account.json";
import { formatFraction, formatQuote, loadFixtureBundle, parsePaperBundle, roundDecimal } from "./paper-account";

function clone(): Record<string, any> {
  return JSON.parse(JSON.stringify(generated));
}

describe("TB-011-E relatório da conta simulada", () => {
  it("aceita a fixture sintética gerada pelo Python", () => {
    const result = loadFixtureBundle();
    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.bundle.source).toBe("SYNTHETIC_FIXTURE");
    expect(result.bundle.accounts.map((a) => a.run.capital_virtual_quote)).toEqual(["10000", "200", "10000"]);
    expect(result.bundle.accounts.every((a) => a.simulated && a.account?.fees.observed_quote === null)).toBe(true);
  });

  it("recusa arquivos que não declaram simulação ou trazem taxa observada", () => {
    const notSim = clone();
    notSim.accounts[0].simulated = false;
    expect(parsePaperBundle(notSim)).toMatchObject({ ok: false });
    const observed = clone();
    observed.accounts[0].account.fees.observed_quote = "1.00";
    expect(parsePaperBundle(observed)).toMatchObject({ ok: false, reason: "valores da conta inválidos" });
    const badNumber = clone();
    badNumber.accounts[1].account.cash_quote = 197.2;
    expect(parsePaperBundle(badNumber).ok).toBe(false);
    const schema = clone();
    schema.schema = "OTHER";
    expect(parsePaperBundle(schema).ok).toBe(false);
    expect(parsePaperBundle([]).ok).toBe(false);
    const noLimits = clone();
    noLimits.accounts[0].limits = [];
    expect(parsePaperBundle(noLimits).ok).toBe(false);
  });

  it("formata decimais sem ponto flutuante binário", () => {
    expect(roundDecimal("9863.81853033638530", 2)).toBe("9.863,82");
    expect(roundDecimal("-126.30342259380", 2)).toBe("−126,30");
    expect(roundDecimal("0.004", 2)).toBe("0,00");
    expect(roundDecimal("999.995", 2)).toBe("1.000,00");
    expect(roundDecimal("10000", 0)).toBe("10.000");
    expect(formatQuote(null)).toBe("—");
    expect(formatFraction("-0.01361814696636147")).toBe("−1,36%");
    expect(formatFraction("0.1114710571023479519557428692383192")).toBe("11,15%");
    expect(formatFraction("0")).toBe("0,00%");
    expect(formatFraction("1E-30")).toBe("0,00%");
  });
});
