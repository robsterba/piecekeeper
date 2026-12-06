import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";

import { ApiError } from "../api/client";
import { getShared, type SharedPayloadOut } from "../api/sharing";
import { PuzzleImage } from "../components/PuzzleImage";
import { StatusBadge } from "../components/StatusBadge";

/** Public read-only share view (plan §12: "share link works logged-out").
 * Renders either the collection grid or the stats summary depending on the
 * link kind; private fields never arrive in the payload at all. */
export function SharedViewPage() {
  const { token = "" } = useParams();
  const [payload, setPayload] = useState<SharedPayloadOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getShared(token)
      .then((data) => {
        if (!cancelled) setPayload(data);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(
          err instanceof ApiError && err.status === 404
            ? "This link is invalid or was revoked."
            : "Could not load the shared page.",
        );
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  if (error) {
    return (
      <div className="page page-narrow">
        <div className="card form-stack">
          <h1>Link unavailable</h1>
          <p className="muted">{error}</p>
        </div>
      </div>
    );
  }
  if (!payload) {
    return (
      <div className="page">
        <p className="empty-state">Loading…</p>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="page-head">
        <h1>
          {payload.kind === "collection" ? "Shared collection" : "Shared stats"}
        </h1>
        <p className="muted">{payload.workspace_name}</p>
      </div>

      {payload.kind === "collection" && payload.collection ? (
        payload.collection.items.length === 0 ? (
          <p className="empty-state">Nothing to see here yet.</p>
        ) : (
          <div className="collection-grid view-grid">
            {payload.collection.items.map((item) => (
              <div
                key={item.id}
                className={`item-card item-card-grid item-card-${item.status}`}
              >
                <PuzzleImage puzzle={item.puzzle} />
                <div className="item-card-body">
                  <div className="item-card-head">
                    <span className="item-card-title">{item.puzzle.title}</span>
                    <StatusBadge status={item.status} />
                  </div>
                  <div className="item-card-meta">
                    <span>{item.puzzle.brand}</span>
                    <span>{item.puzzle.piece_count.toLocaleString()} pieces</span>
                  </div>
                  {item.tags.length > 0 ? (
                    <div className="item-card-meta muted">{item.tags.join(" · ")}</div>
                  ) : null}
                  {item.completions_count > 0 ? (
                    <div className="item-card-meta muted">
                      Solved {item.completions_count} time
                      {item.completions_count === 1 ? "" : "s"}
                    </div>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        )
      ) : null}

      {payload.kind === "stats" && payload.stats ? (
        <SharedStats summary={payload.stats.summary} />
      ) : null}

      <p className="muted">A read-only snapshot shared with PieceKeeper.</p>
    </div>
  );
}

function formatHours(totalSeconds: number): string {
  const hours = totalSeconds / 3600;
  if (hours === 0) return "0h";
  if (hours < 10) return `${hours.toFixed(1)}h`;
  return `${Math.round(hours)}h`;
}

function SharedStats({ summary }: { summary: NonNullable<SharedPayloadOut["stats"]>["summary"] }) {
  return (
    <>
      <div className="stats-cards">
        <div className="card stat-card">
          <span className="stat-value">{summary.completions}</span>
          <span className="stat-label">puzzles completed</span>
        </div>
        <div className="card stat-card">
          <span className="stat-value">{formatHours(summary.total_active_seconds)}</span>
          <span className="stat-label">active solving time</span>
        </div>
        <div className="card stat-card">
          <span className="stat-value">{summary.total_pieces.toLocaleString()}</span>
          <span className="stat-label">pieces assembled</span>
        </div>
        <div className="card stat-card">
          <span className="stat-value">{summary.pieces_per_minute.toFixed(1)}</span>
          <span className="stat-label">pieces per minute</span>
        </div>
      </div>
      <table className="stats-table">
        <thead>
          <tr>
            <th>Pieces</th>
            <th>Completed</th>
            <th>Active time</th>
            <th>Pieces/min</th>
          </tr>
        </thead>
        <tbody>
          {summary.by_bucket.map((bucket) => (
            <tr key={bucket.label}>
              <td>{bucket.label}</td>
              <td>{bucket.completions}</td>
              <td>{formatHours(bucket.total_active_seconds)}</td>
              <td>{bucket.pieces_per_minute.toFixed(1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
