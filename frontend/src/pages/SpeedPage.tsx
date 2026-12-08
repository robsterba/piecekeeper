import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { ApiError } from "../api/client";
import { formatDuration, MODE_LABELS } from "../api/collection";
import { fetchSpeedStats, groupLabel, type SpeedStatsOut } from "../api/timers";
import { MemberPicker } from "../components/MemberPicker";
import { SpeedChart } from "../components/SpeedChart";

/** Which competitive modes the dashboard aggregates — casual never appears,
 * so competition stats can be viewed alone or with speed runs, untainted. */
type SpeedFilter = "all" | "speed" | "competition";

const FILTERS: { value: SpeedFilter; label: string; modes: string }[] = [
  { value: "all", label: "All", modes: "speed,competition" },
  { value: "speed", label: "Speed runs", modes: "speed" },
  { value: "competition", label: "Competitions", modes: "competition" },
];

/** Speed puzzling dashboard (plan §7): personal records per puzzle size,
 * a pieces/min scatter, and recent timed solves, filterable by session type. */
export function SpeedPage() {
  const [filter, setFilter] = useState<SpeedFilter>("all");
  const [stats, setStats] = useState<SpeedStatsOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Household (v0.8.0): null = own speed stats; a member's id = shared view.
  const [memberId, setMemberId] = useState<string | null>(null);

  useEffect(() => {
    setStats(null);
    const modes = FILTERS.find((f) => f.value === filter)?.modes ?? "speed,competition";
    void fetchSpeedStats(modes, memberId ?? undefined)
      .then(setStats)
      .catch((err) => setError(err instanceof ApiError ? err.detail : "Could not load speed stats"));
  }, [filter, memberId]);

  if (error) {
    return (
      <div className="page">
        <p className="form-error" role="alert">{error}</p>
      </div>
    );
  }
  if (!stats) return <div className="page"><p className="empty-state">Loading…</p></div>;

  // In the aggregate view each entry is tagged, so competition results stand
  // out from plain speed runs; single-mode views say it in the filter itself.
  const showModeChips = filter === "all";

  return (
    <div className="page">
      <div className="page-head">
        <h1>Speed puzzling</h1>
        <div className="page-actions">
          <Link to="/timer" className="btn btn-secondary">Timer</Link>
          <Link to="/stats" className="btn btn-secondary">All stats</Link>
        </div>
      </div>

      <div className="speed-filter" role="group" aria-label="Filter by session type">
        {FILTERS.map((f) => (
          <button
            key={f.value}
            type="button"
            className="chip chip-toggle"
            aria-pressed={filter === f.value}
            onClick={() => setFilter(f.value)}
          >
            {f.label}
          </button>
        ))}
      </div>

      <MemberPicker selected={memberId} onSelect={setMemberId} label="View speed stats for" />

      <section aria-labelledby="speed-records-h">
        <h2 id="speed-records-h">Personal records</h2>
        {stats.records.length === 0 ? (
          <p className="muted" data-testid="speed-empty">
            No timed solves in this view yet. Time a solve and your best pieces/min
            for each puzzle size shows up here.
          </p>
        ) : (
          <div className="speed-records">
            {stats.records.map((record) => (
              <div className="card speed-record" key={record.completion_id}>
                <span className="speed-record-bucket">{record.label} pieces</span>
                <span className="stat-value">{record.pieces_per_minute.toFixed(1)}</span>
                <span className="stat-label">pieces/min</span>
                <span>
                  {record.title}
                  {showModeChips ? (
                    <span className="chip">{MODE_LABELS[record.mode] ?? record.mode}</span>
                  ) : null}
                </span>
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
                  {showModeChips ? (
                    <span className="chip">{MODE_LABELS[entry.mode] ?? entry.mode}</span>
                  ) : null}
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
