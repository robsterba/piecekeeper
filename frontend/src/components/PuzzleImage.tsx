import { useState } from "react";

import type { PuzzleOut } from "../api/catalog";

/** Box-image block for collection cards (v0.3.0 views): fixed 4:3 frame so
 * rows stay even, object-fit cover so box art crops cleanly, lazy + async
 * decode, and a muted placeholder when the entry has no image or the URL
 * fails to load. */
export function PuzzleImage({ puzzle }: { puzzle: PuzzleOut }) {
  const [broken, setBroken] = useState(false);
  const url = puzzle.image_url;
  return (
    <div className="item-card-image">
      {url && !broken ? (
        <img
          src={url}
          alt={`${puzzle.brand} ${puzzle.title}`}
          loading="lazy"
          decoding="async"
          onError={() => setBroken(true)}
        />
      ) : (
        <span className="muted">No image</span>
      )}
    </div>
  );
}
