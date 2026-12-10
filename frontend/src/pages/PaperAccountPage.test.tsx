import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import generated from "../generated/tb011-paper-account.json";
import { formatQuote } from "../data/paper-account";

function openPaper() {
  act(() => {
    window.location.hash = "#/paper";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
  return render(<App />);
}

function upload(content: string, name = "report.json") {
  const input = screen.getByLabelText("Abrir relatório local") as HTMLInputElement;
  const file = new File([content], name, { type: "application/json" });
  fireEvent.change(input, { target: { files: [file] } });
}

function card(label: RegExp) {
  return within(screen.getByText(label).closest("article") as HTMLElement);
}

async function refusal() {
  return (await screen.findByText(/Arquivo recusado:/)).closest("div") as HTMLElement;
}

afterEach(() => vi.restoreAllMocks());

describe("TB-011-E página Conta simulada", () => {
  it("mostra que é simulação e os valores do ledger, sem rede", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    openPaper();
    expect(screen.getByRole("note")).toHaveTextContent("SIMULAÇÃO OFFLINE");
    expect(screen.getByRole("note")).toHaveTextContent("SEM ORDENS REAIS");
    expect(screen.getByRole("heading", { name: "Conta simulada" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Conta simulada/ })).toHaveAttribute("aria-current", "page");
    const main = generated.accounts[0];
    const metrics = screen.getByRole("region", { name: "Resumo da conta simulada" });
    expect(within(metrics).getAllByText("SIMULADO")).toHaveLength(5);
    expect(card(/Patrimônio marcado/).getByText(formatQuote(main.account.equity_marked_quote))).toBeInTheDocument();
    expect(card(/Caixa USDT/).getByText(formatQuote(main.account.cash_quote))).toBeInTheDocument();
    expect(card(/^Taxas/).getByText(formatQuote(main.account.fees.estimated_quote))).toBeInTheDocument();
    expect(within(metrics).getByText(/observada: nenhuma, sem execução real/)).toBeInTheDocument();
    expect(screen.getByText(/Fixture sintética/)).toBeInTheDocument();
    expect(screen.getByText("Confere com o ledger")).toBeInTheDocument();
    expect(screen.getByText(/STRATEGY_NOT_CANDIDATE/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /comprar|vender|enviar ordem/i })).not.toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("troca para a verificação de 200 USDT e para a conta com kill switch", () => {
    openPaper();
    fireEvent.click(screen.getByRole("tab", { name: /200 USDT virtuais/ }));
    expect(card(/Patrimônio marcado/).getByText(formatQuote(generated.accounts[1].account.equity_marked_quote))).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: /kill switch/ }));
    expect(screen.getByText("ATIVO")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("KILL_SWITCH_ENGAGED");
    expect(screen.getByText(/Causas: MANUAL/)).toBeInTheDocument();
  });

  it("lê relatório local, mostra poeira e recusas, e recusa arquivo inválido", async () => {
    openPaper();
    upload("{not json");
    expect(await refusal()).toHaveTextContent("JSON inválido");

    const bundle = JSON.parse(JSON.stringify(generated));
    bundle.source = "LOCAL_PAPER_RUN";
    bundle.accounts = [bundle.accounts[0]];
    const acc = bundle.accounts[0];
    acc.positions = [{ symbol: "ETHUSDT", quantity: "0.0009", average_price: "2200", mark_price: "2100",
      market_value_quote: "1.89", unrealized_pnl_quote: "-0.09", stop_price: "2000", below_exchange_minimum: true }];
    acc.orders.rejections = [{ client_order_id: "tb-x", symbol: "ETHUSDT", side: "SELL", intent: "STRATEGY_EXIT",
      quantity: "0.0009", decided_at_utc: "2024-02-01T00:00:00Z", status: "REJECTED", broker_reason: "NOTIONAL_MIN",
      fill_price: null, fee_quote_estimated: null, minimum_filter: true }];
    acc.alerts = [{ level: "WARNING", code: "POSITION_BELOW_MINIMUM", message: "Posição presa abaixo do mínimo da corretora (poeira): ETHUSDT." }];
    upload(JSON.stringify(bundle), "d4-2024-report.json");
    expect(await screen.findByText(/Arquivo local: d4-2024-report.json/)).toBeInTheDocument();
    expect(screen.queryByText(/Arquivo recusado/)).not.toBeInTheDocument();
    expect(screen.getByText("Presa abaixo do mínimo (poeira)")).toBeInTheDocument();
    expect(screen.getByText("NOTIONAL_MIN")).toBeInTheDocument();
    expect(screen.getByText(/POSITION_BELOW_MINIMUM/)).toBeInTheDocument();

    const halted = JSON.parse(JSON.stringify(bundle));
    halted.accounts[0].account = null;
    halted.accounts[0].status = "HALTED_INTEGRITY";
    halted.accounts[0].alerts = [{ level: "CRITICAL", code: "CHAIN_NOT_VERIFIED", message: "Cadeia SHA-256 não confere: ledger." }];
    upload(JSON.stringify(halted), "halted.json");
    expect(await screen.findByText("Ledger não verificado")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Resumo da conta simulada" })).not.toBeInTheDocument();

    const real = JSON.parse(JSON.stringify(bundle));
    real.accounts[0].account.fees.observed_quote = "3.10";
    upload(JSON.stringify(real), "real.json");
    expect(await refusal()).toHaveTextContent("valores da conta inválidos");
  });
});
