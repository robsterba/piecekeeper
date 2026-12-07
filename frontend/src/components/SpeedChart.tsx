import type { SpeedPointOut } from "../api/timers";

/** Hand-rolled SVG scatter (plan §3: no chart library dependency):
 * x = piece count, y = pieces/min, so speeds across sizes are comparable
 * (plan §7). Competition points take the warning color so they stand out
 * from plain speed runs. All theming flows through CSS variables (theme spec). */
export function SpeedChart({ points }: { points: SpeedPointOut[] }) {
  const width = 640;
  const height = 320;
  const pad = { top: 16, right: 16, bottom: 34, left: 48 };
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;

  const maxX = Math.max(...points.map((p) => p.piece_count), 1);
  const maxY = Math.max(...points.map((p) => p.pieces_per_minute), 1);
  const hasCompetition = points.some((p) => p.mode === "competition");
  const hasSpeed = points.some((p) => p.mode !== "competition");

  const x = (pieces: number) => pad.left + (pieces / maxX) * innerW;
  const y = (ppm: number) => pad.top + innerH - (ppm / maxY) * innerH;
  const yTicks = [maxY / 2, maxY];

  return (
    <div className="speed-chart-wrap">
      {hasCompetition && hasSpeed ? (
        <p className="speed-legend">
          <span className="speed-legend-item">
            <span className="speed-legend-dot" aria-hidden="true" /> Speed runs
          </span>
          <span className="speed-legend-item">
            <span className="speed-legend-dot speed-legend-dot-competition" aria-hidden="true" />
            Competitions
          </span>
        </p>
      ) : null}
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-label="Pieces per minute by piece count"
        className="speed-chart"
      >
        {yTicks.map((tick) => (
          <g key={tick}>
            <line
              className="chart-grid"
              x1={pad.left}
              x2={width - pad.right}
              y1={y(tick)}
              y2={y(tick)}
            />
            <text className="chart-label" x={pad.left - 8} y={y(tick) + 4} textAnchor="end">
              {Math.round(tick)}
            </text>
          </g>
        ))}
        <line
          className="chart-axis"
          x1={pad.left}
          x2={width - pad.right}
          y1={height - pad.bottom}
          y2={height - pad.bottom}
        />
        <line className="chart-axis" x1={pad.left} x2={pad.left} y1={pad.top} y2={height - pad.bottom} />
        <text className="chart-label" x={pad.left} y={height - 8}>
          0
        </text>
        <text className="chart-label" x={width - pad.right} y={height - 8} textAnchor="end">
          {maxX.toLocaleString()} pieces
        </text>
        {points.map((p) => (
          <circle
            key={p.completion_id}
            className={`chart-point${p.mode === "competition" ? " chart-point-competition" : ""}`}
            cx={x(p.piece_count)}
            cy={y(p.pieces_per_minute)}
            r={5}
          >
            <title>{`${p.title} — ${p.pieces_per_minute} pieces/min · ${p.piece_count.toLocaleString()} pieces`}</title>
          </circle>
        ))}
      </svg>
    </div>
  );
}
