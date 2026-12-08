import type { components } from "./schema";
import { ApiError, apiJson, jsonInit } from "./client";

export type TimerOut = components["schemas"]["TimerOut"];
export type StoppedTimerOut = components["schemas"]["StoppedTimerOut"];
export type TimerStop = components["schemas"]["TimerStop"];
export type SpeedStatsOut = components["schemas"]["SpeedStatsOut"];
export type SpeedRecordOut = components["schemas"]["SpeedRecordOut"];
export type SpeedPointOut = components["schemas"]["SpeedPointOut"];
export type SpeedHistoryOut = components["schemas"]["SpeedHistoryOut"];

/** The active timer, or null when none is running (the API answers 404). */
export async function fetchActiveTimer(): Promise<TimerOut | null> {
  try {
    return await apiJson<TimerOut>("/api/v1/timers/active");
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

export async function startTimer(itemId: string): Promise<TimerOut> {
  return apiJson<TimerOut>("/api/v1/timers", jsonInit("POST", { item_id: itemId }));
}

export async function pauseTimer(id: string): Promise<TimerOut> {
  return apiJson<TimerOut>(`/api/v1/timers/${id}/pause`, { method: "POST" });
}

export async function resumeTimer(id: string): Promise<TimerOut> {
  return apiJson<TimerOut>(`/api/v1/timers/${id}/resume`, { method: "POST" });
}

export async function stopTimer(
  id: string,
  body: TimerStop = { mode: "speed", group_size: 1 },
): Promise<StoppedTimerOut> {
  return apiJson<StoppedTimerOut>(`/api/v1/timers/${id}/stop`, jsonInit("POST", body));
}

export async function discardTimer(id: string): Promise<void> {
  await apiJson<void>(`/api/v1/timers/${id}`, { method: "DELETE" });
}

export async function fetchSpeedStats(
  modes: string = "speed",
  userId?: string,
): Promise<SpeedStatsOut> {
  /** `modes` selects what the dashboard aggregates: "speed", "competition",
   * or both — casual completions are never part of the speed dashboard.
   * `userId` views a household member who switched share_stats on. */
  const params = new URLSearchParams({ modes });
  if (userId) params.set("user_id", userId);
  return apiJson<SpeedStatsOut>(`/api/v1/stats/speed?${params.toString()}`);
}

/** "12:34" / "1:02:03" clock display for the live timer (plan §7 phone-first). */
export function formatClock(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const hours = Math.floor(s / 3600);
  const minutes = Math.floor((s % 3600) / 60);
  const seconds = s % 60;
  const mm = String(minutes).padStart(2, "0");
  const ss = String(seconds).padStart(2, "0");
  return hours > 0 ? `${hours}:${mm}:${ss}` : `${minutes}:${ss}`;
}

/** Solo / pair / team chips for speed solves (plan §7). */
export function groupLabel(groupSize: number): string {
  if (groupSize >= 3) return "team";
  if (groupSize === 2) return "pair";
  return "solo";
}
