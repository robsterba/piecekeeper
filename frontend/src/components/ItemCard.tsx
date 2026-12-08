import { Link } from "react-router-dom";

import { loanDurationOut, type CollectionItemOut } from "../api/collection";
import { useAuth } from "../auth/AuthContext";
import { CompletedBy } from "./CompletedBy";
import { PuzzleImage } from "./PuzzleImage";
import { StatusBadge } from "./StatusBadge";

/** Collection card (style spec §9.1): 4px status-colored left stripe.
 * v0.3.0 adds two views — "grid" leads with the box image (default on the
 * collection page), "list" is the compact text-first card. */
export function ItemCard({
  item,
  variant = "list",
}: {
  item: CollectionItemOut;
  variant?: "list" | "grid";
}) {
  const { user } = useAuth();
  const { puzzle } = item;
  const body = (
    <>
      <div className="item-card-head">
        <span className="item-card-title">{puzzle.title}</span>
        <StatusBadge status={item.status} />
      </div>
      <div className="item-card-meta">
        <span>{puzzle.brand}</span>
        <span>{puzzle.piece_count.toLocaleString()} pieces</span>
      </div>
      {item.borrower ? (
        <div className="item-card-meta">
          Lent to {item.borrower}
          {item.lent_out_at ? ` — ${loanDurationOut(item.lent_out_at)}` : ""}
        </div>
      ) : null}
      <CompletedBy item={item} currentUserId={user?.id} />
      {item.completions_count > 0 ? (
        <div className="item-card-meta muted">
          Solved {item.completions_count} time{item.completions_count === 1 ? "" : "s"}
        </div>
      ) : null}
    </>
  );
  return (
    <Link
      to={`/items/${item.id}`}
      className={`item-card item-card-${item.status} ${variant === "grid" ? "item-card-grid" : ""}`}
    >
      {variant === "grid" ? (
        <>
          <PuzzleImage puzzle={puzzle} />
          <div className="item-card-body">{body}</div>
        </>
      ) : (
        body
      )}
    </Link>
  );
}
