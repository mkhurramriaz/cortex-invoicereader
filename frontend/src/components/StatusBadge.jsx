import { STATUS_LABELS } from "../utils";

export default function StatusBadge({ status }) {
  return (
    <span className={`badge badge-${status}`}>
      <span className="badge-dot" aria-hidden="true" />
      <span>{STATUS_LABELS[status] || status}</span>
    </span>
  );
}
