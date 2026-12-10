import { Link } from "react-router-dom";

import type { CollectionItemOut } from "../api/collection";
import { PuzzleImage } from "./PuzzleImage";

/** Minimized collection tile (v0.9.0): just the box image with a completed
 * badge in the corner — the scan-your-shelf-at-a-glance view. Everything
 * else stays one tap away on the item page. */
export function MiniCard({ item }: { item: CollectionItemOut }) {
  return (
    <Link to={`/items/${item.id}`} className="mini-card">
      <PuzzleImage puzzle={item.puzzle} />
      {item.status === "completed" ? (
        <span className="badge badge-completed mini-card-badge">Completed</span>
      ) : null}
    </Link>
  );
}
