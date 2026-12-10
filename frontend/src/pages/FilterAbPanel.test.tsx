import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import generated from "../generated/tb015-filter-ab.json";
import { formatQuote } from "../data/paper-account";

function openAb() {
  act(() => {
    window.location.hash = "#/paper";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  const view = render(<App />);
  fireEvent.click(screen.getByRole("tab", { name: "A/B de filtro" }));
  return view;
}

function upload(content: string, name = "ab.json") {
  const input = screen.getByLabelText("Abrir comparação local") as HTMLInputElement;
  fireEvent.change(input, { target: { files: [new File([content], name, { type: "application/json" })] } });
}

afterEach(() => vi.restoreAllMocks());

describe("TB-015-A aba A/B de filtro", () => {
  it("mostra os dois braços, o custo das decisões e o nulo, sem rede e sem veredito", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    openAb();
    expect(screen.getByRole("heading", { name: /BUY_HOLD_BTC sozinha × com D4_SMA50/ })).toBeInTheDocument();
    const cost = screen.getByRole("region", { name: "Custo das decisões do filtro" });
    expect(within(cost).getAllByText(formatQuote(generated.decision_cost.fixed_value.difference_quote)).length).toBeGreaterThan(0);
    expect(within(cost).getByText(`p = ${generated.null_random_skip.p_value}`)).toBeInTheDocument();
    expect(screen.getByText(/SAMPLE_BELOW_MINIMUM/)).toBeInTheDocument();
    expect(screen.getByText(/FILTER_NOT_A_CANDIDATE/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /comprar|vender|enviar ordem/i })).not.toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("lista as operações puladas e abre o detalhe com motivo e hash da entrada do filtro", () => {
    openAb();
    const skipped = generated.trades_a.filter((t) => t.in_b === "SKIPPED_BY_FILTER");
    expect(screen.getAllByText("Pulada pelo filtro")).toHaveLength(skipped.length);
    expect(screen.queryByText("Tomada pelo B")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: `Ver operação ${skipped[0].id}` }));
    const detail = screen.getByRole("region", { name: `Detalhe da operação ${skipped[0].id}` });
    expect(within(detail).getByText("VETOU")).toBeInTheDocument();
    expect(within(detail).getByText(skipped[0].filter_input_sha256 as string)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Todas do braço A" }));
    expect(screen.getAllByText("Tomada pelo B").length).toBeGreaterThan(0);
  });

  it("recusa comparação inválida ou com braço A filtrado", async () => {
    openAb();
    upload("{x");
    expect((await screen.findByText(/Arquivo recusado:/)).closest("div")).toHaveTextContent("JSON inválido");
    const bad = JSON.parse(JSON.stringify(generated));
    bad.arms.a.entry_filter = "D4_SMA50";
    upload(JSON.stringify(bad));
    expect(await screen.findByText(/braço A não pode ter filtro/)).toBeInTheDocument();
    const ok = JSON.parse(JSON.stringify(generated));
    upload(JSON.stringify(ok), "ab-2024.json");
    expect(await screen.findByText(/Arquivo local: ab-2024.json/)).toBeInTheDocument();
  });
});
