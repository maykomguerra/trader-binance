import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "./App";

function setRoute(route: string) {
  act(() => {
    window.location.hash = route;
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
}

afterEach(() => {
  window.location.hash = "";
});

describe("TB-002 frontend offline", () => {
  it("mostra limite de segurança e dashboard sintético", async () => {
    setRoute("#/dashboard?scenario=normal");
    render(<App />);
    expect(screen.getByRole("note")).toHaveTextContent("SEM CONEXÃO BINANCE");
    expect(screen.getByRole("note")).toHaveTextContent("SEM ORDENS");
    expect(await screen.findByRole("heading", { name: /Clareza primeiro/i })).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Navegação principal" })).toBeInTheDocument();
    expect(await screen.findByText("Disponíveis no cenário")).toBeInTheDocument();
    expect(screen.getByText("Observações do cenário")).toBeInTheDocument();
    expect(screen.queryByText("Disponíveis agora")).not.toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: /Indicadores offline · EMA e SMA/i })).toBeInTheDocument();
    expect(screen.getAllByText(/Valor decimal original:/i)).toHaveLength(2);
  });

  it("permite navegar por hash para Screener sem requisições externas", async () => {
    setRoute("#/screener?scenario=normal");
    render(<App />);
    await waitFor(() => expect(screen.getByRole("heading", { name: /Screener local/i })).toBeInTheDocument());
    expect(screen.getByRole("link", { name: /Screener/i })).toHaveAttribute("aria-current", "page");
    expect(screen.getByText("Estado dos filtros")).toBeInTheDocument();
    expect(screen.getByText("Leitura sintética · sem ordens")).toBeInTheDocument();
    expect(screen.queryByText("CODEX-OFFLINE-SCREENER/v1")).not.toBeInTheDocument();
  });

  it("não exibe EMA/SMA defasadas como resultados válidos", async () => {
    setRoute("#/dashboard?scenario=stale");
    render(<App />);
    expect(await screen.findByRole("heading", { name: /Indicadores bloqueados: dados defasados/i })).toBeInTheDocument();
    expect(screen.queryByText(/Valor decimal original:/i)).not.toBeInTheDocument();
  });

  it("expõe cenário vazio sem fabricar preços", async () => {
    setRoute("#/markets?scenario=empty");
    render(<App />);
    await waitFor(() => expect(screen.getByText("Nenhum ativo sintético disponível")).toBeInTheDocument());
  });
});
