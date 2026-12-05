import type { components } from "./schema";
import { apiJson } from "./client";

export type LookupOut = components["schemas"]["LookupOut"];
export type PuzzleOut = components["schemas"]["PuzzleOut"];

/** Scan pipeline step 2 (plan §6): resolve a barcode against the catalog. */
export async function lookupBarcode(barcode: string): Promise<LookupOut> {
  const query = new URLSearchParams({ barcode });
  return apiJson<LookupOut>(`/api/v1/catalog/lookup?${query}`);
}
