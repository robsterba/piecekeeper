import { Link } from "react-router-dom";

import type { CollectionItemOut } from "../api/collection";
import { PuzzleImage } from "./PuzzleImage";

/** Minimized collection tile (v0.9.0): just the box image with a green
 * completed check in the corner — the scan-your-shelf-at-a-glance view.
 * Everything else stays one tap away on the item page. */
export function MiniCard({ item }: { item: CollectionItemOut }) {
  return (
    <Link to={`/items/${item.id}`} className="mini-card">
      <PuzzleImage puzzle={item.puzzle} />
      {item.status === "completed" ? (
        <span className="mini-card-badge" role="img" aria-label="Completed">
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path
              d="M3 8.6 6.4 12 13 4.8"
              fill="none"
              stroke="currentColor"
              strokeWidth="2.4"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </span>
      ) : null}
    </Link>
  );
}
