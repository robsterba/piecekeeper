import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { ApiError } from "../api/client";
import { formatDuration } from "../api/collection";
import { fetchSpeedStats, groupLabel, type SpeedStatsOut } from "../api/timers";
import { SpeedChart } from "../components/SpeedChart";

/** Speed puzzling dashboard (plan §7): personal records per puzzle size,
 * a pieces/min scatter, and recent timed solves. */
export function SpeedPage() {
  const [stats, setStats] = useState<SpeedStatsOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void fetchSpeedStats()
      .then(setStats)
      .catch((err) => setError(err instanceof ApiError ? err.detail : "Could not load speed stats"));
  }, []);

  if (error) {
    return (
      <div className="page">
        <p className="form-error" role="alert">{error}</p>
      </div>
    );
  }
  if (!stats) return <div className="page"><p className="empty-state">Loading…</p></div>;

  return (
    <div className="page">
      <div className="page-head">
        <h1>Speed puzzling</h1>
        <div className="page-actions">
          <Link to="/timer" className="btn btn-secondary">Timer</Link>
          <Link to="/stats" className="btn btn-secondary">All stats</Link>
        </div>
      </div>

      <section aria-labelledby="speed-records-h">
        <h2 id="speed-records-h">Personal records</h2>
        {stats.records.length === 0 ? (
          <p className="muted" data-testid="speed-empty">
            No timed solves yet. Time a solve and your best pieces/min for each
            puzzle size shows up here.
          </p>
        ) : (
          <div className="speed-records">
            {stats.records.map((record) => (
              <div className="card speed-record" key={record.completion_id}>
                <span className="speed-record-bucket">{record.label} pieces</span>
                <span className="stat-value">{record.pieces_per_minute.toFixed(1)}</span>
                <span className="stat-label">pieces/min</span>
                <span>{record.title}</span>
                <span className="muted">
                  {formatDuration(record.active_seconds)} · {record.finished_at} ·{" "}
                  {groupLabel(record.group_size)}
                </span>
              </div>
            ))}
          </div>
        )}
      </section>

      <section aria-labelledby="speed-chart-h">
        <h2 id="speed-chart-h">Pieces/min by puzzle size</h2>
        {stats.points.length === 0 ? (
          <p className="muted">Time some solves to see how your speed scales with size.</p>
        ) : (
          <SpeedChart points={stats.points} />
        )}
      </section>

      <section aria-labelledby="speed-history-h">
        <h2 id="speed-history-h">Recent solves</h2>
        {stats.history.length === 0 ? (
          <p className="muted">Nothing yet — the timer logs them here automatically.</p>
        ) : (
          <ul className="speed-history">
            {stats.history.map((entry) => (
              <li key={entry.completion_id} className="speed-history-row">
                {entry.thumb_url ? (
                  <img className="photo-thumb" src={entry.thumb_url} alt="" />
                ) : null}
                <div>
                  <strong>{entry.title}</strong>
                  <span className="chip">{groupLabel(entry.group_size)}</span>
                  <span className="muted">
                    {" "}
                    {entry.piece_count.toLocaleString()} pieces ·{" "}
                    {formatDuration(entry.active_seconds)} · {entry.pieces_per_minute} pieces/min ·{" "}
                    {entry.finished_at}
                  </span>
                  {entry.notes ? <p className="muted speed-note">{entry.notes}</p> : null}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
