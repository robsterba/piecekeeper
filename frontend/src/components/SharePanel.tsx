import { useCallback, useEffect, useState } from "react";

import { ApiError } from "../api/client";
import {
  createShare,
  listShares,
  revokeShare,
  type ShareKind,
  type ShareOut,
} from "../api/sharing";
import { listWorkspaces } from "../api/workspaces";

export function shareUrl(token: string): string {
  return `${window.location.origin}/share/${token}`;
}

const COPY_RESET_MS = 2000;

/** Owner-side share management: create, copy, and revoke public read-only
 * links for a workspace's collection or stats (plan §12 Phase 4). */
export function SharePanel({ kind }: { kind: ShareKind }) {
  const [shares, setShares] = useState<ShareOut[] | null>(null);
  const [ownedWorkspaces, setOwnedWorkspaces] = useState<{ id: string; name: string }[]>([]);
  const [workspaceId, setWorkspaceId] = useState("");
  const [busy, setBusy] = useState(false);
  const [copiedToken, setCopiedToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    try {
      const [allShares, workspaces] = await Promise.all([listShares(), listWorkspaces()]);
      const owned = workspaces
        .filter((w) => w.role === "owner")
        .map((w) => ({ id: w.id, name: w.name }));
      setShares(allShares.filter((s) => s.kind === kind));
      setOwnedWorkspaces(owned);
      setWorkspaceId((current) => current || (owned[0]?.id ?? ""));
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not load share links");
      setShares([]);
    }
  }, [kind]);

  useEffect(() => {
    void reload();
  }, [reload]);

  useEffect(() => {
    if (!copiedToken) return;
    const timer = window.setTimeout(() => setCopiedToken(null), COPY_RESET_MS);
    return () => window.clearTimeout(timer);
  }, [copiedToken]);

  async function onCreate() {
    if (!workspaceId) return;
    setBusy(true);
    setError(null);
    try {
      await createShare(workspaceId, kind);
      await reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not create the link");
    } finally {
      setBusy(false);
    }
  }

  async function onCopy(token: string) {
    try {
      await navigator.clipboard.writeText(shareUrl(token));
      setCopiedToken(token);
    } catch {
      setError("Copying failed — select the link text and copy it manually.");
    }
  }

  async function onRevoke(token: string) {
    setBusy(true);
    setError(null);
    try {
      await revokeShare(token);
      await reload();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not revoke the link");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card form-stack share-panel" data-testid={`share-panel-${kind}`}>
      <h2>
        {kind === "collection" ? "Share your collection" : "Share your stats"}
      </h2>
      <p className="muted">
        A public, read-only link. Anyone with the link can view — no account
        needed. Private details (notes, borrowers, storage spots) are never
        included.
      </p>

      {ownedWorkspaces.length > 0 ? (
        <div className="form-row">
          <label>
            Workspace
            <select
              value={workspaceId}
              onChange={(e) => setWorkspaceId(e.target.value)}
              data-testid="share-workspace"
            >
              {ownedWorkspaces.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className="btn"
            onClick={() => void onCreate()}
            disabled={busy || !workspaceId}
          >
            {busy ? "Working…" : "Create link"}
          </button>
        </div>
      ) : (
        <p className="muted">Only workspace owners can create share links.</p>
      )}

      {error ? (
        <p className="form-error" role="alert">
          {error}
        </p>
      ) : null}

      {shares === null ? (
        <p className="muted">Loading…</p>
      ) : shares.length === 0 ? (
        <p className="muted">No links yet.</p>
      ) : (
        <div>
          {shares.map((share) => (
            <div key={share.id} className="share-link-row">
              <input
                className="share-url"
                readOnly
                value={shareUrl(share.token)}
                onFocus={(e) => e.currentTarget.select()}
                aria-label={`Share link for ${share.workspace_name}`}
              />
              {share.revoked_at ? (
                <span className="share-chip">Revoked</span>
              ) : (
                <>
                  <button
                    type="button"
                    className="btn btn-secondary btn-small"
                    onClick={() => void onCopy(share.token)}
                  >
                    {copiedToken === share.token ? "Copied" : "Copy"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-small"
                    onClick={() => void onRevoke(share.token)}
                    disabled={busy}
                  >
                    Revoke
                  </button>
                </>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
