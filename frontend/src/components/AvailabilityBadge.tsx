import { availabilityLabels, type Availability } from "../model";

interface AvailabilityBadgeProps {
  readonly availability: Availability;
}

export function AvailabilityBadge({ availability }: AvailabilityBadgeProps) {
  return (
    <span className={`availability-badge availability-${availability.toLowerCase()}`}>
      <span aria-hidden="true" className="status-dot" />
      {availabilityLabels[availability]}
    </span>
  );
}
