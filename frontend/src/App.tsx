import { useEffect, useMemo, useState } from "react";
import { AppShell, type OfflineRoute } from "./components/AppShell";
import { SyntheticMarketReadAdapter } from "./data/synthetic-market-read-adapter";
import { DashboardPage } from "./pages/DashboardPage";
import { MarketsPage } from "./pages/MarketsPage";
import { PaperAccountPage } from "./pages/PaperAccountPage";
import { ScreenerPage } from "./pages/ScreenerPage";

interface AppLocation {
  readonly route: OfflineRoute;
  readonly scenario: string;
}

function readLocation(): AppLocation {
  const raw = window.location.hash.replace(/^#/, "") || "/dashboard";
  const [rawRoute, rawQuery = ""] = raw.split("?", 2);
  const route: OfflineRoute = rawRoute === "/markets" || rawRoute === "/screener" || rawRoute === "/paper"
    ? rawRoute
    : "/dashboard";
  const scenario = new URLSearchParams(rawQuery).get("scenario") ?? "normal";
  return { route, scenario };
}

export function App() {
  const [location, setLocation] = useState<AppLocation>(readLocation);

  useEffect(() => {
    if (!window.location.hash) {
      window.location.hash = "#/dashboard?scenario=normal";
    }
    const onHashChange = () => setLocation(readLocation());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const adapter = useMemo(
    () => new SyntheticMarketReadAdapter(location.scenario),
    [location.scenario],
  );

  const changeScenario = (scenario: string) => {
    window.location.hash = `#${location.route}?scenario=${encodeURIComponent(scenario)}`;
  };

  return (
    <AppShell route={location.route} scenario={location.scenario} onScenarioChange={changeScenario}>
      {location.route === "/paper" ? (
        <PaperAccountPage />
      ) : location.route === "/markets" ? (
        <MarketsPage adapter={adapter} scenario={location.scenario} />
      ) : location.route === "/screener" ? (
        <ScreenerPage adapter={adapter} scenario={location.scenario} />
      ) : (
        <DashboardPage adapter={adapter} scenario={location.scenario} />
      )}
    </AppShell>
  );
}
