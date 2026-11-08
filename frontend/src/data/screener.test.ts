import { describe, expect, it, vi } from "vitest";
import type { MarketObservationDto } from "../model";
import {
  SCREENER_ADAPTER_FAILURE,
  SCREENER_DEFAULT_FILTERS,
  projectScreener,
  type ScreenerFilters,
  type ScreenerProjection,
} from "./screener";

const normalRows: readonly MarketObservationDto[] = Object.freeze([
  Object.freeze({
    asset: "DEMO-A",
    displayName: "Aurora Synthetic",
    synthetic: true as const,
    price: 128.4,
    changePercent: 1.24,
    source: "Fixture local G-02",
    quality: "SYNTHETIC_VERIFIED",
    asOf: "2026-10-14T14:30:00Z",
    availability: "NORMAL" as const,
  }),
  Object.freeze({
    asset: "DEMO-B",
    displayName: "Boreal Synthetic",
    synthetic: true as const,
    price: 84.15,
    changePercent: -0.42,
    source: "Fixture local G-02",
    quality: "SYNTHETIC_VERIFIED",
    asOf: "2026-10-14T14:30:00Z",
    availability: "NORMAL" as const,
  }),
  Object.freeze({
    asset: "DEMO-C",
    displayName: "Cobalt Synthetic",
    synthetic: true as const,
    price: 212.7,
    changePercent: 0.88,
    source: "Fixture local G-02",
    quality: "SYNTHETIC_VERIFIED",
    asOf: "2026-10-14T14:30:00Z",
    availability: "NORMAL" as const,
  }),
]);

function replace(
  row: MarketObservationDto,
  patch: Partial<MarketObservationDto>,
): MarketObservationDto {
  return { ...row, ...patch };
}

function filters(patch: Partial<ScreenerFilters> = {}): ScreenerFilters {
  return { ...SCREENER_DEFAULT_FILTERS, ...patch };
}

function expectDisclosureFreeError(
  projection: ScreenerProjection,
  diagnostic?: string,
) {
  expect(projection).toMatchObject({
    state: "ERROR",
    asOf: null,
    admittedRecordCount: 0,
    matchedRecordCount: 0,
    rows: [],
    sourceOptions: [],
    qualityOptions: [],
  });
  if (diagnostic) {
    expect(projection.diagnostics[0]).toBe(diagnostic);
  }
}

describe("CODEX-OFFLINE-SCREENER/v1", () => {
  it("I05A-T01/T02 projects the admitted fixture in adapter order with exact provenance", () => {
    const projection = projectScreener("normal", normalRows, filters());

    expect(projection).toMatchObject({
      schemaVersion: "CODEX-OFFLINE-SCREENER/v1",
      state: "READY",
      asOf: "2026-10-14T14:30:00Z",
      admittedRecordCount: 3,
      matchedRecordCount: 3,
      classification: {
        dataClass: "SYNTHETIC",
        operatingMode: "OFFLINE_READ_ONLY",
        externalConnectivity: "NOT_MEASURED",
        ordering: "ADAPTER_ORDER",
      },
    });
    expect(projection.rows.map((row) => row.asset)).toEqual([
      "DEMO-A",
      "DEMO-B",
      "DEMO-C",
    ]);
    expect(projection.rows[0]).toMatchObject({
      source: "Fixture local G-02",
      quality: "SYNTHETIC_VERIFIED",
      valuePresence: "PRESENT",
    });
  });

  it("I05A-T03 applies normalized search and all filters with logical AND", () => {
    const projection = projectScreener(
      "normal",
      normalRows,
      filters({
        query: "  BOREAL  ",
        availability: "NORMAL",
        source: { mode: "EXACT", value: "Fixture local G-02" },
        quality: { mode: "EXACT", value: "SYNTHETIC_VERIFIED" },
      }),
    );
    expect(projection.rows.map((row) => row.asset)).toEqual(["DEMO-B"]);

    const noMatch = projectScreener(
      "normal",
      normalRows,
      filters({ query: "DEMO-B", availability: "STALE" }),
    );
    expect(noMatch).toMatchObject({
      state: "NO_MATCH",
      admittedRecordCount: 3,
      matchedRecordCount: 0,
      rows: [],
    });
  });

  it("I05A-T04 derives deterministic source and quality options without sorting", () => {
    const rows = [
      replace(normalRows[0]!, { source: "Source Z", quality: "Q2" }),
      replace(normalRows[1]!, { source: "Source A", quality: "Q1" }),
      replace(normalRows[2]!, { source: "Source Z", quality: "Q2" }),
    ];
    const projection = projectScreener("normal", rows, filters());
    expect(projection.sourceOptions).toEqual([
      { mode: "EXACT", value: "Source Z" },
      { mode: "EXACT", value: "Source A" },
    ]);
    expect(projection.qualityOptions).toEqual([
      { mode: "EXACT", value: "Q2" },
      { mode: "EXACT", value: "Q1" },
    ]);
  });

  it("I05A-T05 preserves declared STALE and explicit UNAVAILABLE absence", () => {
    const now = vi.spyOn(Date, "now");
    const staleRows = normalRows.map((row) =>
      replace(row, {
        availability: "STALE",
        quality: "SYNTHETIC_STALE",
        asOf: "2001-01-01T00:00:00Z",
      }),
    );
    expect(projectScreener("stale", staleRows, filters())).toMatchObject({
      state: "STALE",
      asOf: "2001-01-01T00:00:00Z",
      diagnostics: ["DECLARED_STALE"],
    });
    expect(now).not.toHaveBeenCalled();
    now.mockRestore();

    const unavailableRows = normalRows.map((row) =>
      replace(row, {
        price: null,
        changePercent: null,
        asOf: null,
        source: null,
        quality: null,
        availability: "UNAVAILABLE",
      }),
    );
    const unavailable = projectScreener(
      "unavailable",
      unavailableRows,
      filters({ source: { mode: "ABSENT" }, quality: { mode: "ABSENT" } }),
    );
    expect(unavailable).toMatchObject({
      state: "UNAVAILABLE",
      asOf: null,
      admittedRecordCount: 3,
      matchedRecordCount: 3,
      sourceOptions: [{ mode: "ABSENT" }],
      qualityOptions: [{ mode: "ABSENT" }],
    });
    expect(unavailable.rows.every((row) => row.valuePresence === "ABSENT")).toBe(
      true,
    );
  });

  it("I05A-T06 distinguishes EMPTY and both temporal variants of NO_MATCH", () => {
    expect(projectScreener("empty", [], filters())).toMatchObject({
      state: "EMPTY",
      asOf: null,
      admittedRecordCount: 0,
      matchedRecordCount: 0,
    });

    expect(
      projectScreener("normal", normalRows, filters({ query: "missing" })),
    ).toMatchObject({
      state: "NO_MATCH",
      asOf: "2026-10-14T14:30:00Z",
      admittedRecordCount: 3,
      matchedRecordCount: 0,
      rows: [],
    });

    const unavailableRows = normalRows.map((row) =>
      replace(row, {
        price: null,
        changePercent: null,
        asOf: null,
        availability: "UNAVAILABLE",
      }),
    );
    expect(
      projectScreener(
        "unavailable",
        unavailableRows,
        filters({ query: "missing" }),
      ),
    ).toMatchObject({
      state: "NO_MATCH",
      asOf: null,
      admittedRecordCount: 3,
      matchedRecordCount: 0,
      rows: [],
    });
  });

  it("I05A-T07 maps adapter and filter failures to disclosure-free ERROR", () => {
    expectDisclosureFreeError(
      projectScreener("error", SCREENER_ADAPTER_FAILURE, filters()),
      "ADAPTER_FAILURE",
    );
    expectDisclosureFreeError(
      projectScreener("normal", normalRows, {
        ...filters(),
        availability: "OTHER",
      } as unknown as ScreenerFilters),
      "INVALID_FILTER",
    );
  });

  it("I05A-T07 rejects every contradictory collection before filtering", () => {
    const contradictoryInputs: readonly (readonly MarketObservationDto[])[] = [
      [normalRows[0]!, replace(normalRows[1]!, { asset: "DEMO-A" })],
      [normalRows[0]!, replace(normalRows[1]!, { availability: "STALE" })],
      [replace(normalRows[0]!, { price: null })],
      [normalRows[0]!, replace(normalRows[1]!, { asOf: "2026-10-14T14:31:00Z" })],
      [replace(normalRows[0]!, { synthetic: false as true })],
      [replace(normalRows[0]!, { asOf: "2026-02-30T10:00:00Z" })],
      [replace(normalRows[0]!, { asset: "LIVE-A" })],
    ];
    for (const input of contradictoryInputs) {
      expectDisclosureFreeError(projectScreener("normal", input, filters()));
    }

    const nonEmptyScenarios = [
      "empty",
      "error",
      "stale",
      "unavailable",
      "unknown",
    ] as const;
    for (const scenario of nonEmptyScenarios) {
      expectDisclosureFreeError(projectScreener(scenario, normalRows, filters()));
    }
    for (const scenario of ["normal", "stale", "error", "unavailable", "unknown"] as const) {
      expectDisclosureFreeError(projectScreener(scenario, [], filters()));
    }
  });

  it("I05A-T08 is deterministic, immutable and does not mutate input", () => {
    const mutableRows = normalRows.map((row) => ({ ...row }));
    const first = projectScreener("normal", mutableRows, filters());
    const second = projectScreener("normal", mutableRows, filters());

    expect(first).toEqual(second);
    expect(Object.isFrozen(first)).toBe(true);
    expect(Object.isFrozen(first.classification)).toBe(true);
    expect(Object.isFrozen(first.rows)).toBe(true);
    expect(Object.isFrozen(first.rows[0])).toBe(true);
    expect(first.rows[0]).not.toBe(mutableRows[0]);
    mutableRows.reverse();
    mutableRows[0]!.asset = "DEMO-Z";
    expect(first.rows.map((row) => row.asset)).toEqual([
      "DEMO-A",
      "DEMO-B",
      "DEMO-C",
    ]);
  });
});
