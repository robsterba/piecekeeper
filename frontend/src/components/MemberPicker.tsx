import { useEffect, useState } from "react";

import { listFellowMembers, type MemberOut } from "../api/workspaces";
import { useAuth } from "../auth/AuthContext";

/** Household member chips for the stats pages (v0.8.0): "You" plus everyone
 * the viewer shares a household with. Members who keep their stats private
 * appear disabled — the view is theirs to switch on, never forced. */
export function MemberPicker({
  selected,
  onSelect,
  label = "View stats for",
}: {
  selected: string | null;
  onSelect: (userId: string | null) => void;
  label?: string;
}) {
  const { user } = useAuth();
  const [members, setMembers] = useState<MemberOut[] | null>(null);

  useEffect(() => {
    let cancelled = false;
    listFellowMembers()
      .then((rows) => {
        if (!cancelled) setMembers(rows);
      })
      .catch(() => {
        if (!cancelled) setMembers([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const others = (members ?? []).filter((member) => member.user_id !== user?.id);
  if (others.length === 0) return null;

  return (
    <div className="speed-filter" role="group" aria-label={label} data-testid="member-picker">
      <button
        type="button"
        className="chip chip-toggle"
        aria-pressed={selected === null}
        onClick={() => onSelect(null)}
      >
        You
      </button>
      {others.map((member) => (
        <button
          key={member.user_id}
          type="button"
          className="chip chip-toggle"
          aria-pressed={selected === member.user_id}
          disabled={!member.share_stats}
          title={member.share_stats ? undefined : `${member.display_name} keeps their stats private`}
          onClick={() => onSelect(member.user_id)}
        >
          {member.display_name}
        </button>
      ))}
    </div>
  );
}
