import type { components } from "./schema";
import { apiJson } from "./client";

export type RecommendationOut = components["schemas"]["RecommendationOut"];
export type RecommendationsOut = components["schemas"]["RecommendationsOut"];
export type NarrativeOut = components["schemas"]["NarrativeOut"];

/** What to build next (plan §12 Phase 5): ranked wishlist + unopened ideas.
 * Responses carry the §14 `sponsored`/`source` hooks unchanged. */
export async function listRecommendations(): Promise<RecommendationsOut> {
  return apiJson<RecommendationsOut>("/api/v1/recommendations");
}
