import type { components } from "./schema";
import { apiJson, jsonInit } from "./client";

export type FeedbackKind = components["schemas"]["FeedbackCreate"]["kind"];
export type FeedbackEntry = components["schemas"]["FeedbackOut"];

/** Send feedback or a suggestion — it stays on the instance for review. */
export async function submitFeedback(
  body: components["schemas"]["FeedbackCreate"],
): Promise<FeedbackEntry> {
  return apiJson<FeedbackEntry>("/api/v1/feedback", jsonInit("POST", body));
}

/** Superuser review queue (Settings). */
export async function listFeedback(): Promise<FeedbackEntry[]> {
  return apiJson<FeedbackEntry[]>("/api/v1/feedback");
}

export async function deleteFeedback(id: string): Promise<void> {
  await apiJson<void>(`/api/v1/feedback/${id}`, { method: "DELETE" });
}
