import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import {
  ITEM_STATUSES,
  STATUS_LABELS,
  downloadExport,
  listItems,
  type CollectionItemOut,
} from "../api/collection";
import { ApiError } from "../api/client";
import { ActiveTimerCard } from "../components/ActiveTimerCard";
import { ImportPanel } from "../components/ImportPanel";
import { ItemCard } from "../components/ItemCard";
import { ItemsTable, type CollectionSort } from "../components/ItemsTable";
import { LoansSummary } from "../components/LoansSummary";
import { SharePanel } from "../components/SharePanel";
import { flushQueue, getQueuedAdds } from "../offline/queue";

const PAGE_SIZE = 24;
const VIEW_KEY = "piecekeeper-collection-view";

export function CollectionPage() {
  const [items, setItems] = useState<CollectionItemOut[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [queuedCount, setQueuedCount] = useState(getQueuedAdds().length);
  const [notice, setNotice] = useState<string | null>(null);
  const [sharing, setSharing] = useState(false);
  const [importing, setImporting] = useState(false);

  // v0.3.0 views: image-forward grid (default) or compact list; the choice
  // persists so the collection always opens the way it was left.
  const [view, setView] = useState<"grid" | "list" | "table">(() => {
    const saved = window.localStorage.getItem(VIEW_KEY);
    return saved === "list" || saved === "table" ? saved : "grid";
  });

  useEffect(() => {
    window.localStorage.setItem(VIEW_KEY, view);
  }, [view]);

  const [loans, setLoans] = useState<CollectionItemOut[]>([]);

  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [tag, setTag] = useState("");
  const [sort, setSort] = useState<CollectionSort>("created_desc");
  const [offset, setOffset] = useState(0);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const page = await listItems({
        q,
        status,
        tag,
        sort,
        limit: PAGE_SIZE,
        offset,
      });
      setItems(page.items);
      setTotal(page.total);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not load the collection");
    } finally {
      setLoading(false);
    }
  }, [q, status, tag, sort, offset]);

  useEffect(() => {
    void load();
  }, [load]);

  // Loans summary (v0.5.0): spans the whole collection regardless of the
  // active filters/paging, so it gets its own small fetch.
  useEffect(() => {
    let cancelled = false;
    listItems({ status: "lent_out", limit: 100 })
      .then((page) => {
        if (!cancelled) setLoans(page.items);
      })
      .catch(() => {
        if (!cancelled) setLoans([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Offline adds (plan §12): flush on mount and whenever the browser
  // reports connectivity; the banner shows what is still waiting.
  const syncQueue = useCallback(async () => {
    if (!getQueuedAdds().length) return;
    const outcome = await flushQueue();
    setQueuedCount(outcome.pending.length);
    if (outcome.synced.length) {
      setNotice(`${outcome.synced.length} offline add${outcome.synced.length > 1 ? "s" : ""} synced.`);
      await load();
    }
    if (outcome.rejected.length) {
      setNotice(`${outcome.rejected.length} queued add${outcome.rejected.length > 1 ? "s" : ""} could not be saved and were dropped.`);
    }
  }, [load]);

  useEffect(() => {
    const onOnline = () => void syncQueue();
    void syncQueue();
    window.addEventListener("online", onOnline);
    return () => window.removeEventListener("online", onOnline);
  }, [syncQueue]);

  const hasFilters = q !== "" || status !== "" || tag !== "";
  const page = Math.floor(offset / PAGE_SIZE) + 1;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <div className="page">
      <div className="page-head">
        <h1>Collection</h1>
        <div className="page-actions">
          <Link to="/stats" className="btn btn-secondary">
            Stats
          </Link>
          <button
            type="button"
            className="btn btn-secondary"
            aria-expanded={sharing}
            onClick={() => setSharing((open) => !open)}
          >
            Share
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            aria-expanded={importing}
            onClick={() => setImporting((open) => !open)}
          >
            Import CSV
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => void downloadExport("csv")}>
            Export CSV
          </button>
          <Link to="/items/new" className="btn">
            Add puzzle
          </Link>
        </div>
      </div>

      {sharing ? <SharePanel kind="collection" /> : null}
      {importing ? <ImportPanel onImported={() => void load()} /> : null}

      {queuedCount > 0 ? (
        <p className="banner banner-info" data-testid="queued-banner">
          {queuedCount} add{queuedCount > 1 ? "s" : ""} waiting to sync — will
          send automatically when you are back online.
        </p>
      ) : null}

      <ActiveTimerCard />
      <LoansSummary items={loans} />
      {notice ? (
        <p className="banner banner-ok" role="status">
          {notice}
        </p>
      ) : null}

      <div className="filter-bar">
        <input
          type="search"
          placeholder="Search brand, title, artist…"
          value={q}
          onChange={(event) => setQ(event.target.value)}
          aria-label="Search collection"
        />
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by status">
          <option value="">All statuses</option>
          {ITEM_STATUSES.map((s) => (
            <option key={s} value={s}>
              {STATUS_LABELS[s]}
            </option>
          ))}
        </select>
        <select
          value={sort}
          onChange={(e) => setSort(e.target.value as CollectionSort)}
          aria-label="Sort order"
        >
          <option value="created_desc">Newest first</option>
          <option value="created_asc">Oldest first</option>
          <option value="title_asc">Title A-Z</option>
          <option value="pieces_desc">Most pieces</option>
          <option value="pieces_asc">Fewest pieces</option>
        </select>
        <input
          type="text"
          placeholder="Tag"
          value={tag}
          onChange={(e) => setTag(e.target.value)}
          aria-label="Filter by tag"
        />
        <div className="view-toggle" role="group" aria-label="Collection view">
          <button
            type="button"
            className={`btn btn-secondary btn-small${view === "grid" ? " active" : ""}`}
            aria-pressed={view === "grid"}
            onClick={() => setView("grid")}
          >
            Grid
          </button>
          <button
            type="button"
            className={`btn btn-secondary btn-small${view === "list" ? " active" : ""}`}
            aria-pressed={view === "list"}
            onClick={() => setView("list")}
          >
            List
          </button>
          <button
            type="button"
            className={`btn btn-secondary btn-small${view === "table" ? " active" : ""}`}
            aria-pressed={view === "table"}
            onClick={() => setView("table")}
          >
            Table
          </button>
        </div>
      </div>

      {error ? <p className="form-error" role="alert">{error}</p> : null}
      {loading && items.length === 0 ? <p className="empty-state">Loading…</p> : null}

      {!loading && items.length === 0 ? (
        <div className="empty-state">
          <p>
            {hasFilters
              ? "Nothing matches those filters."
              : "Your collection is empty. Add your first puzzle — it takes under 30 seconds."}
          </p>
          {!hasFilters ? (
            <Link to="/items/new" className="btn">
              Add puzzle
            </Link>
          ) : null}
        </div>
      ) : null}

      {view === "table" ? (
        <ItemsTable items={items} sort={sort} onSortChange={setSort} />
      ) : (
        <div className={`collection-grid view-${view}`}>
          {items.map((item) => (
            <ItemCard key={item.id} item={item} variant={view} />
          ))}
        </div>
      )}

      {total > PAGE_SIZE ? (
        <div className="pagination">
          <button
            type="button"
            className="btn btn-secondary"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
          >
            Previous
          </button>
          <span className="muted">
            Page {page} of {pages}
          </span>
          <button
            type="button"
            className="btn btn-secondary"
            disabled={offset + PAGE_SIZE >= total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          >
            Next
          </button>
        </div>
      ) : null}
    </div>
  );
}
