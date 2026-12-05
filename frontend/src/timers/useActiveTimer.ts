import { useCallback, useEffect, useState } from "react";

import { ApiError } from "../api/client";
import { fetchActiveTimer, type TimerOut } from "../api/timers";

/** Server-truth timer state plus a locally ticking display (plan §7, §13).

 * The server owns every timestamp: after each action the page re-syncs from
 * the response, and between syncs the display only adds the local delta so
 * the clock moves smoothly. A paused timer's display freezes at the server
 * value, so app switches and reloads never corrupt time.
 */
export function useActiveTimer() {
  const [timer, setTimer] = useState<TimerOut | null>(null);
  const [syncedAt, setSyncedAt] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [, setNow] = useState(Date.now());

  const apply = useCallback((next: TimerOut | null) => {
    setTimer(next);
    setSyncedAt(Date.now());
  }, []);

  const refresh = useCallback(async () => {
    try {
      apply(await fetchActiveTimer());
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not load the timer");
    } finally {
      setLoaded(true);
    }
  }, [apply]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // Tick once a second while running so the display advances.
  const running = timer?.status === "running";
  useEffect(() => {
    if (!running) return;
    const tick = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(tick);
  }, [running]);

  let displaySeconds = timer?.active_seconds ?? 0;
  if (running && syncedAt > 0) {
    displaySeconds += Math.max(0, Math.floor((Date.now() - syncedAt) / 1000));
  }

  return { timer, displaySeconds, loaded, error, refresh, apply };
}
