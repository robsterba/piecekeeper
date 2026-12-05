import { type ItemStatus, STATUS_LABELS } from "../api/collection";

/** Tinted status badge (style spec §9.2): color-mix tint + status token. */
export function StatusBadge({ status }: { status: string }) {
  const label = STATUS_LABELS[status as ItemStatus] ?? status;
  return <span className={`badge badge-${status}`}>{label}</span>;
}
