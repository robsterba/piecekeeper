import { Link } from "react-router-dom";

import { loanDurationOut, type CollectionItemOut } from "../api/collection";

/** Loans summary (v0.5.0): lent-out puzzles with who has them and for how
 * long, so aging loans stay visible instead of hiding behind a status
 * filter. Rendered only when there is at least one loan out. */
export function LoansSummary({ items }: { items: CollectionItemOut[] }) {
  if (items.length === 0) return null;
  return (
    <div className="card form-stack">
      <h2>Out on loan ({items.length})</h2>
      <ul className="moderation-list">
        {items.map((item) => (
          <li key={item.id} className="moderation-row">
            <div>
              <Link to={`/items/${item.id}`}>{item.puzzle.title}</Link>{" "}
              <span className="muted">
                — lent to {item.borrower}
                {item.lent_out_at ? ` — ${loanDurationOut(item.lent_out_at)}` : ""}
              </span>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
