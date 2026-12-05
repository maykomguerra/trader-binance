import type { Availability } from "../model";

interface StatePanelProps {
  readonly state: Availability;
  readonly title: string;
  readonly description: string;
  readonly actionLabel?: string;
  readonly onAction?: () => void;
}

export function StatePanel({ state, title, description, actionLabel, onAction }: StatePanelProps) {
  return (
    <section className={`state-panel state-panel-${state.toLowerCase()}`} role={state === "ERROR" ? "alert" : "status"}>
      <div className="state-symbol" aria-hidden="true">
        {state === "ERROR" ? "!" : state === "EMPTY" ? "∅" : "·"}
      </div>
      <div>
        <p className="eyebrow">Estado {state}</p>
        <h2>{title}</h2>
        <p>{description}</p>
        {actionLabel && onAction ? (
          <button className="button-secondary" type="button" onClick={onAction}>
            {actionLabel}
          </button>
        ) : null}
      </div>
    </section>
  );
}
