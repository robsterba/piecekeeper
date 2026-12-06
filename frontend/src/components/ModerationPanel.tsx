import { useEffect, useState } from "react";

import { ApiError } from "../api/client";
import {
  dismissFlag,
  listDuplicates,
  listFlags,
  mergePuzzle,
  type DuplicateGroupOut,
  type FlagListOut,
} from "../api/catalog";

/** Superuser catalog moderation (plan §12 Phase 4): triage flags and merge
 * duplicate catalog entries. Rendered in Settings only for superusers. */
export function ModerationPanel() {
  const [flags, setFlags] = useState<FlagListOut[] | null>(null);
  const [groups, setGroups] = useState<DuplicateGroupOut[] | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      const [flagList, duplicateGroups] = await Promise.all([listFlags(), listDuplicates()]);
      setFlags(flagList);
      setGroups(duplicateGroups);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not load moderation data");
      setFlags([]);
      setGroups([]);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function onDismiss(flagId: string) {
    setBusyId(flagId);
    setError(null);
    try {
      await dismissFlag(flagId);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not dismiss the flag");
    } finally {
      setBusyId(null);
    }
  }

  async function onMerge(duplicateId: string, intoId: string) {
    setBusyId(duplicateId);
    setError(null);
    try {
      await mergePuzzle(duplicateId, intoId);
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not merge the entries");
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="card settings-section" data-testid="moderation-panel">
      <h2>Moderation</h2>
      <p className="form-hint">
        Community catalog triage: flagged entries and duplicate catalog rows.
        Merging moves items and solve history to the kept entry.
      </p>

      {error ? (
        <p className="form-error" role="alert">
          {error}
        </p>
      ) : null}

      <h3>Flagged entries</h3>
      {flags === null ? (
        <p className="muted">Loading…</p>
      ) : flags.length === 0 ? (
        <p className="muted">No open flags.</p>
      ) : (
        <ul className="moderation-list">
          {flags.map(({ flag, puzzle }) => (
            <li key={flag.id} className="moderation-row">
              <div>
                <strong>{puzzle.brand}</strong> — {puzzle.title} ({puzzle.piece_count} pieces)
                <div className="muted">{flag.reason}</div>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-small"
                onClick={() => void onDismiss(flag.id)}
                disabled={busyId === flag.id}
              >
                Dismiss
              </button>
            </li>
          ))}
        </ul>
      )}

      <h3>Duplicate catalog entries</h3>
      {groups === null ? (
        <p className="muted">Loading…</p>
      ) : groups.length === 0 ? (
        <p className="muted">No duplicates found.</p>
      ) : (
        groups.map((group, index) => (
          <div key={`${group.brand}-${group.title}-${index}`} className="moderation-group">
            <p>
              <strong>{group.brand}</strong> — {group.title} ({group.piece_count} pieces)
            </p>
            <ul className="moderation-list">
              {group.puzzles.slice(1).map((puzzle) => (
                <li key={puzzle.id} className="moderation-row">
                  <div className="muted">
                    Duplicate {puzzle.barcode ? `(${puzzle.barcode})` : "(no barcode)"}{" "}
                    — merge into the first entry
                  </div>
                  <button
                    type="button"
                    className="btn btn-secondary btn-small"
                    onClick={() => void onMerge(puzzle.id, group.puzzles[0].id)}
                    disabled={busyId === puzzle.id}
                  >
                    {busyId === puzzle.id ? "Merging…" : "Merge"}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ))
      )}
    </div>
  );
}
