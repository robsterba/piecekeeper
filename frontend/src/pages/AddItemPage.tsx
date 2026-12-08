import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { ApiError } from "../api/client";
import {
  ITEM_STATUSES,
  STATUS_LABELS,
  addItem,
  type ItemCreate,
  type ItemStatus,
} from "../api/collection";
import { lookupUrl } from "../api/urlIngest";
import { enqueueAdd, isNetworkError } from "../offline/queue";

const EMPTY = {
  brand: "",
  title: "",
  piece_count: "",
  artist: "",
  dimensions: "",
  barcode: "",
  image_url: "",
  status: "unopened" as ItemStatus,
  storage_location: "",
  difficulty_rating: "",
  missing_pieces: "0",
  notes: "",
  tags: "",
  borrower: "",
};

const URL_MISS_REASONS: Record<string, string> = {
  timeout: "That page took too long to load.",
  blocked: "That store blocked the request — big marketplaces often do.",
  not_html: "That link is not a product page.",
};

type UrlState = "idle" | "fetching" | "found" | "miss";

/** Add a puzzle: brand, title, and piece count carry the flow; the rest is optional. */
export function AddItemPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  // Prefill from the scan flow (plan §6 step 5): a looked-up barcode rides
  // along in the query string so manual entry never retypes it.
  const [form, setForm] = useState(() => ({
    ...EMPTY,
    barcode: searchParams.get("barcode") ?? "",
  }));
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // Add-by-URL (build brief): paste a store link, prefill as an unverified
  // hint. A miss is normal and never blocks manual entry.
  const [storeUrl, setStoreUrl] = useState("");
  const [urlState, setUrlState] = useState<UrlState>("idle");
  const [urlBanner, setUrlBanner] = useState<{ kind: "ok" | "info"; text: string } | null>(
    null,
  );

  function set<K extends keyof typeof EMPTY>(key: K, value: (typeof EMPTY)[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  async function onFetchUrl() {
    const url = storeUrl.trim();
    if (!url || urlState === "fetching") return;
    setUrlState("fetching");
    setUrlBanner(null);
    setError(null);
    try {
      const out = await lookupUrl(url);
      if (out.status === "found") {
        setForm((current) => ({
          ...current,
          brand: out.brand ?? current.brand,
          title: out.title ?? current.title,
          piece_count:
            out.piece_count != null ? String(out.piece_count) : current.piece_count,
          artist: out.artist ?? current.artist,
          dimensions: out.dimensions ?? current.dimensions,
          barcode: out.barcode ?? current.barcode,
          image_url: out.image_url ?? current.image_url,
          // Found it at a store: wishlist is the natural landing status.
          status: "wishlist" as ItemStatus,
        }));
        setUrlState("found");
        setUrlBanner({
          kind: "ok",
          text: out.catalog_match
            ? `Matched a catalog entry: ${out.catalog_match.brand} — ${out.catalog_match.title}. Details prefilled — check and save.`
            : `Details pulled from ${out.domain} — check them and save.`,
        });
      } else {
        setUrlState("miss");
        setUrlBanner({
          kind: "info",
          text: `${URL_MISS_REASONS[out.reason ?? ""] ?? "Could not read that page."} Add the puzzle manually below.`,
        });
      }
    } catch (err) {
      setUrlState("miss");
      setUrlBanner({
        kind: "info",
        text:
          err instanceof ApiError
            ? err.detail
            : "Could not read that page. Add the puzzle manually below.",
      });
    }
  }

  async function onSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    const pieceCount = Number(form.piece_count);
    if (!form.brand.trim() || !form.title.trim() || !Number.isInteger(pieceCount) || pieceCount <= 0) {
      setError("Brand, title, and piece count are required.");
      return;
    }
    const body: ItemCreate = {
      puzzle: {
        brand: form.brand.trim(),
        title: form.title.trim(),
        piece_count: pieceCount,
        ...(form.artist.trim() ? { artist: form.artist.trim() } : {}),
        ...(form.dimensions.trim() ? { dimensions: form.dimensions.trim() } : {}),
        ...(form.barcode.trim() ? { barcode: form.barcode.trim() } : {}),
        ...(form.image_url.trim() ? { image_url: form.image_url.trim() } : {}),
      },
      status: form.status,
      missing_pieces: Number(form.missing_pieces || 0),
      tags: form.tags.split(",").map((t) => t.trim()).filter(Boolean),
      ...(form.storage_location.trim() ? { storage_location: form.storage_location.trim() } : {}),
      ...(form.difficulty_rating ? { difficulty_rating: Number(form.difficulty_rating) } : {}),
      ...(form.notes.trim() ? { notes: form.notes.trim() } : {}),
      ...(form.status === "lent_out" && form.borrower.trim()
        ? { borrower: form.borrower.trim() }
        : {}),
    };
    setSaving(true);
    try {
      const item = await addItem(body);
      navigate(`/items/${item.id}`);
    } catch (err) {
      if (isNetworkError(err)) {
        // Offline (plan §12): park the add and let the collection page sync
        // it when connectivity returns.
        enqueueAdd(body);
        navigate("/?queued=added");
        return;
      }
      setError(err instanceof ApiError ? err.detail : "Could not save the puzzle");
      setSaving(false);
    }
  }

  return (
    <div className="page page-narrow">
      <div className="page-head">
        <h1>Add puzzle</h1>
      </div>
      <form className="card form-stack" onSubmit={onSubmit}>
        {error ? (
          <p className="form-error" role="alert">
            {error}
          </p>
        ) : null}

        <label>
          Paste a store link (optional)
          <div className="form-row">
            <input
              type="url"
              inputMode="url"
              value={storeUrl}
              onChange={(e) => setStoreUrl(e.target.value)}
              onKeyDown={(e) => {
                // Enter fetches the link, never submits the add form.
                if (e.key === "Enter") {
                  e.preventDefault();
                  void onFetchUrl();
                }
              }}
              placeholder="https://www.puzzlewarehouse.com/p/…"
              data-testid="store-url"
            />
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => void onFetchUrl()}
              disabled={urlState === "fetching" || !storeUrl.trim()}
              data-testid="fetch-url"
            >
              {urlState === "fetching" ? "Fetching…" : "Fetch details"}
            </button>
          </div>
        </label>
        {urlBanner ? (
          <p
            className={`banner ${urlBanner.kind === "ok" ? "banner-ok" : "banner-info"}`}
            role="status"
            data-testid="url-banner"
          >
            {urlBanner.text}
          </p>
        ) : null}

        <label>
          Brand *
          <input
            value={form.brand}
            onChange={(e) => set("brand", e.target.value)}
            placeholder="Ravensburger"
            autoFocus
          />
        </label>
        <label>
          Title *
          <input
            value={form.title}
            onChange={(e) => set("title", e.target.value)}
            placeholder="Blossom Bounty"
          />
        </label>
        <div className="form-row">
          <label>
            Pieces *
            <input
              type="number"
              min={1}
              value={form.piece_count}
              onChange={(e) => set("piece_count", e.target.value)}
              placeholder="1000"
            />
          </label>
          <label>
            Barcode
            <input value={form.barcode} onChange={(e) => set("barcode", e.target.value)} />
          </label>
        </div>
        <div className="form-row">
          <label>
            Artist
            <input value={form.artist} onChange={(e) => set("artist", e.target.value)} />
          </label>
          <label>
            Finished size
            <input
              value={form.dimensions}
              onChange={(e) => set("dimensions", e.target.value)}
              placeholder="70 x 50 cm"
            />
          </label>
        </div>
        <div className="form-row">
          <label>
            Status
            <select value={form.status} onChange={(e) => set("status", e.target.value as ItemStatus)}>
              {ITEM_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {STATUS_LABELS[s]}
                </option>
              ))}
            </select>
          </label>
          <label>
            Storage location
            <input
              value={form.storage_location}
              onChange={(e) => set("storage_location", e.target.value)}
              placeholder="Shelf A, bin 3"
            />
          </label>
        </div>
        {form.status === "lent_out" ? (
          <label>
            Lent to *
            <input value={form.borrower} onChange={(e) => set("borrower", e.target.value)} />
          </label>
        ) : null}
        <div className="form-row">
          <label>
            Difficulty (1-5)
            <select
              value={form.difficulty_rating}
              onChange={(e) => set("difficulty_rating", e.target.value)}
            >
              <option value="">-</option>
              {[1, 2, 3, 4, 5].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </label>
          <label>
            Missing pieces
            <input
              type="number"
              min={0}
              value={form.missing_pieces}
              onChange={(e) => set("missing_pieces", e.target.value)}
            />
          </label>
        </div>
        <label>
          Tags (comma-separated)
          <input
            value={form.tags}
            onChange={(e) => set("tags", e.target.value)}
            placeholder="flowers, spring"
          />
        </label>
        <label>
          Notes
          <textarea rows={2} value={form.notes} onChange={(e) => set("notes", e.target.value)} />
        </label>

        <div className="form-actions">
          <button type="button" className="btn btn-secondary" onClick={() => navigate("/")}>
            Cancel
          </button>
          <button type="submit" className="btn" disabled={saving}>
            {saving ? "Saving…" : "Add to collection"}
          </button>
        </div>
      </form>
    </div>
  );
}
