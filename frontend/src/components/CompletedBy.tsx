import type { CollectionItemOut } from "../api/collection";

type MemberCompletion = CollectionItemOut["household"][number];

/** "Dec 28" style — the household indicator shows dates, never times. */
function shortDate(iso: string): string {
  const date = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

/** "You (Dec 1) · Sam (Dec 28)" — the always-visible household view: who has
 * finished this puzzle and when, dates only. Times never appear here; they
 * ride the per-member share_stats opt-in instead. */
export function completedByLabel(
  household: MemberCompletion[],
  currentUserId: string | undefined,
): string {
  return household
    .map((member) =>
      member.user_id === currentUserId
        ? `You (${shortDate(member.last_finished_at)})`
        : `${member.display_name} (${shortDate(member.last_finished_at)})`,
    )
    .join(" · ");
}

/** Shared collection indicator (v0.8.0). Hidden when only the current user
 * appears — solo shelves already say "Solved N times", and the indicator
 * exists to answer "have one or both of us finished this?". */
export function CompletedBy({
  item,
  currentUserId,
}: {
  item: CollectionItemOut;
  currentUserId: string | undefined;
}) {
  const others = item.household.filter((member) => member.user_id !== currentUserId);
  if (others.length === 0) return null;
  return (
    <div className="item-card-meta muted" data-testid="completed-by">
      Completed by {completedByLabel(item.household, currentUserId)}
    </div>
  );
}
