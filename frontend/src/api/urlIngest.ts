import type { components } from "./schema";
import { apiJson, jsonInit } from "./client";

export type UrlLookupOut = components["schemas"]["UrlLookupOut"];

/** Add-by-URL (build brief): paste a store link, get an unverified prefill
 * hint for the add form. A miss is a normal outcome and never blocks manual
 * entry; a store-published EAN composes with the barcode pipeline, so a
 * catalog match rides along exactly like a scan. */
export function lookupUrl(url: string): Promise<UrlLookupOut> {
  return apiJson<UrlLookupOut>("/api/v1/url/lookup", jsonInit("POST", { url }));
}
