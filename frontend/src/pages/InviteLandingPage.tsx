import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ApiError } from "../api/client";
import { acceptInvite, type WorkspaceOut } from "../api/workspaces";
import { useAuth } from "../auth/AuthContext";

function friendlyError(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 409) return "You are already a member of this household.";
    if (err.status === 404) return "That invite is invalid, expired, or already used.";
    return err.detail;
  }
  return "Could not accept the invite; try again.";
}

/** Landing for a household invite link (route /invite/:token).
 *
 * Logged-out visitors choose: create an account (the token rides along to
 * registration) or log in and come straight back. Existing users accept in
 * place — the join flow covers both kinds of would-be member (build brief,
 * decision 4). */
export function InviteLandingPage() {
  const { token = "" } = useParams<{ token: string }>();
  const { user, ready } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [joined, setJoined] = useState<WorkspaceOut | null>(null);

  if (!ready) return null;

  async function onAccept() {
    setBusy(true);
    setError(null);
    try {
      setJoined(await acceptInvite(token));
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setBusy(false);
    }
  }

  if (!user) {
    return (
      <div className="card settings-section">
        <h1>Household invitation</h1>
        <p className="form-hint">
          You have been invited to a shared household collection. Create an account or log
          in to join — you will both see the same puzzles and each other's completed state,
          while times and stats stay private to each of you.
        </p>
        <div className="form-actions">
          <Link className="btn" to={`/register?token=${encodeURIComponent(token)}`}>
            Create an account
          </Link>
          <Link
            className="btn btn-secondary"
            to={`/login?next=${encodeURIComponent(`/invite/${token}`)}`}
          >
            Log in
          </Link>
        </div>
      </div>
    );
  }

  if (joined) {
    return (
      <div className="card settings-section">
        <h1>Welcome aboard</h1>
        <p role="status" data-testid="invite-joined">
          You are now a member of <strong>{joined.name}</strong>. You both see the shared
          collection; your times stay private unless you switch on sharing.
        </p>
        <Link to="/" className="btn">Go to the collection</Link>
      </div>
    );
  }

  return (
    <div className="card settings-section">
      <h1>Household invitation</h1>
      <p className="form-hint">
        You have been invited to join a shared household collection. You will both see the
        same puzzles and each other's completed state, while completions, times, and stats
        stay private to each of you.
      </p>
      {error ? (
        <p className="form-error" role="alert">
          {error}
        </p>
      ) : null}
      <div className="form-actions">
        <button type="button" className="btn" onClick={() => void onAccept()} disabled={busy}>
          {busy ? "Joining…" : "Join household"}
        </button>
        <Link to="/" className="btn btn-secondary">Not now</Link>
      </div>
    </div>
  );
}
