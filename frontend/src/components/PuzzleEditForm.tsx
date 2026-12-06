import { useState } from "react";

import { ApiError } from "../api/client";
import { correctPuzzle, type PuzzleCorrectIn, type PuzzleOut } from "../api/catalog";

/** Catalog entry edit form (v0.2.0 management). Full-state semantics: every
 * field is sent on save, so clearing a field clears it on the entry. Barcode
 * is deliberately absent — identity is a merge concern, not an edit.
 * Callers decide edit rights; the form itself only renders and saves. */
export function PuzzleEditForm({
  puzzle,
  onSaved,
}: {
  puzzle: PuzzleOut;
  onSaved: (puzzle: PuzzleOut) => void;
}) {
  const [brand, setBrand] = useState(puzzle.brand);
  const [title, setTitle] = useState(puzzle.title);
  const [pieceCount, setPieceCount] = useState(String(puzzle.piece_count));
  const [artist, setArtist] = useState(puzzle.artist ?? "");
  const [dimensions, setDimensions] = useState(puzzle.dimensions ?? "");
  const [imageUrl, setImageUrl] = useState(puzzle.image_url ?? "");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function onSave() {
    setSaving(true);
    setError(null);
    const body: PuzzleCorrectIn = {
      brand: brand.trim(),
      title: title.trim(),
      piece_count: Number(pieceCount),
      artist: artist.trim() || null,
      dimensions: dimensions.trim() || null,
      image_url: imageUrl.trim() || null,
    };
    try {
      onSaved(await correctPuzzle(puzzle.id, body));
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not save the entry");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="form-stack">
      <label>
        Brand *
        <input value={brand} onChange={(e) => setBrand(e.target.value)} />
      </label>
      <label>
        Title *
        <input value={title} onChange={(e) => setTitle(e.target.value)} />
      </label>
      <label>
        Pieces *
        <input
          type="number"
          min={1}
          value={pieceCount}
          onChange={(e) => setPieceCount(e.target.value)}
        />
      </label>
      <label>
        Artist
        <input value={artist} onChange={(e) => setArtist(e.target.value)} />
      </label>
      <label>
        Finished size
        <input value={dimensions} onChange={(e) => setDimensions(e.target.value)} />
      </label>
      <label>
        Image URL
        <input value={imageUrl} onChange={(e) => setImageUrl(e.target.value)} />
      </label>
      {error ? <p className="form-error" role="alert">{error}</p> : null}
      <div>
        <button type="button" className="btn" onClick={() => void onSave()} disabled={saving}>
          {saving ? "Saving…" : "Save catalog entry"}
        </button>
      </div>
    </div>
  );
}
