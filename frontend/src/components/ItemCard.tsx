import { Link } from "react-router-dom";

import type { CollectionItemOut } from "../api/collection";
import { StatusBadge } from "./StatusBadge";

/** Collection card (style spec §9.1): 4px status-colored left stripe. */
export function ItemCard({ item }: { item: CollectionItemOut }) {
  const { puzzle } = item;
  return (
    <Link to={`/items/${item.id}`} className={`item-card item-card-${item.status}`}>
      <div className="item-card-head">
        <span className="item-card-title">{puzzle.title}</span>
        <StatusBadge status={item.status} />
      </div>
      <div className="item-card-meta">
        <span>{puzzle.brand}</span>
        <span>{puzzle.piece_count.toLocaleString()} pieces</span>
      </div>
      {item.borrower ? <div className="item-card-meta">Lent to {item.borrower}</div> : null}
      {item.completions_count > 0 ? (
        <div className="item-card-meta muted">
          Solved {item.completions_count} time{item.completions_count === 1 ? "" : "s"}
        </div>
      ) : null}
    </Link>
  );
}
