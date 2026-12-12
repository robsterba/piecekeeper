import { useEffect, useState } from "react";

import { deleteFeedback, listFeedback, type FeedbackEntry } from "../api/feedback";

const KIND_LABELS: Record<FeedbackEntry["kind"], string> = {
  bug: "Bug",
  idea: "Idea",
  question: "Question",
};

/** Feedback review (superuser): what puzzlers sent from the header box.
 * Lives in the admin area alongside catalog moderation. */
export function FeedbackReview() {
  const [entries, setEntries] = useState<FeedbackEntry[] | null>(null);

  useEffect(() => {
    let cancelled = false;
    listFeedback()
      .then((list) => {
        if (!cancelled) setEntries(list);
      })
      .catch(() => {
        if (!cancelled) setEntries([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function onRemove(id: string) {
    try {
      await deleteFeedback(id);
      setEntries((current) => current?.filter((entry) => entry.id !== id) ?? null);
    } catch {
      // The list refreshes on the next visit; nothing to show inline.
    }
  }

  return (
    <div className="card settings-section">
      <h2>Feedback</h2>
      <p className="form-hint">
        Bugs, ideas, and questions sent from the header box.
      </p>
      {entries === null ? <p className="empty-state">Loading…</p> : null}
      {entries?.length === 0 ? <p className="muted">No feedback yet.</p> : null}
      {entries?.map((entry) => (
        <div key={entry.id} className="feedback-entry">
          <div className="feedback-meta">
            <strong>{entry.user.display_name ?? entry.user.email}</strong>{" "}
            <span className="muted">
              {KIND_LABELS[entry.kind]} · {new Date(entry.created_at).toLocaleDateString()}
            </span>
          </div>
          <p>{entry.message}</p>
          <button
            type="button"
            className="btn btn-secondary btn-small"
            onClick={() => void onRemove(entry.id)}
          >
            Remove
          </button>
        </div>
      ))}
    </div>
  );
}
