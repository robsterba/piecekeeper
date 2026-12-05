import { Link } from "react-router-dom";

import { formatClock, pauseTimer, resumeTimer } from "../api/timers";
import { useActiveTimer } from "../timers/useActiveTimer";

/** Compact timer widget for the collection home (plan §7). A PWA cannot put
 * a widget on the OS home screen, so the collection page IS the home surface:
 * the active clock is the first card you see. */
export function ActiveTimerCard() {
  const { timer, displaySeconds, loaded, apply, refresh } = useActiveTimer();

  if (!loaded || !timer) return null;

  async function onToggle() {
    if (!timer) return;
    try {
      apply(timer.status === "running" ? await pauseTimer(timer.id) : await resumeTimer(timer.id));
    } catch {
      void refresh(); // next sync shows the server truth
    }
  }

  return (
    <div className="card active-timer-card" data-testid="active-timer-card">
      <div className="active-timer-info">
        <span className="timer-clock-sm" data-testid="widget-clock">
          {formatClock(displaySeconds)}
        </span>
        <span>
          <strong>{timer.item_title}</strong>
          <span className="muted">
            {" "}
            · {timer.status === "running" ? "timing" : "paused"}
          </span>
        </span>
      </div>
      <div className="active-timer-actions">
        <button type="button" className="btn btn-secondary btn-small" onClick={() => void onToggle()}>
          {timer.status === "running" ? "Pause" : "Resume"}
        </button>
        <Link to="/timer" className="btn btn-secondary btn-small">
          Open timer
        </Link>
      </div>
    </div>
  );
}
