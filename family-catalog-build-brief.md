# Build Brief: Household Catalog (shared collection, private completions)

Status: **backlog, next feature**. Written to be handed to Vibe as a build
brief, in the style of the phased roadmap in
[piecekeeper-jigsaw-puzzle-collection-app-build-plan.md](./piecekeeper-jigsaw-puzzle-collection-app-build-plan.md).
Companion briefs: [add-by-url-build-brief.md](./add-by-url-build-brief.md)
(shipped in v0.7.0).

## 1. Goal

A couple (or any small group) shares one physical puzzle shelf and wants one
shared collection in PieceKeeper — but each person logs completions
independently and keeps their times private. Each member sees the shared
collection and a **"completed by" indicator** ("You — Jan 5 · Sam — Dec 28"),
never each other's times, stats, or speed data unless sharing is explicitly
switched on.

User story: my wife and I both do puzzles from the same shelf. We want one
catalog for the household, our own completion logs against it, and to see
whether one or both of us has finished a given puzzle.

## 2. What already exists (the gap is smaller than it looks)

The data model anticipated this feature — verified against the code:

- **Shared workspaces** exist end to end in the model layer: `Workspace` is
  documented as "solo personal, family/shared, or a cloud tenant"; owner and
  member roles; single-use invites with hashed tokens. **But there is no
  `POST /workspaces`** — a shared workspace cannot be created through the
  API today, and the frontend has no household UI at all.
- **Every `Completion` and `Timer` row already records `user_id`**
  (non-nullable, written from the authenticated user). Active timers are
  already per-user — two members can run independent timers on the same
  item today.
- **`ItemCreate.workspace_id` already exists** ("default: the user's personal
  workspace", membership-validated); the frontend simply never sends it.
- **Reads are already workspace-unions**: collection, stats, and completions
  queries filter by *all workspaces the user is a member of*. So a member of
  a household sees household + personal items in one view with no switcher
  needed.
- **`ShareLink` already stores `created_by`** — creator-scoped stats links
  need no migration.
- **Group solves exist** (`Completion.group_size`, constraint ≥ 1).

So this is a **read-layer and UI feature**, not a data-model feature. The
one thing the current read layer gets wrong for households: completions,
stats, and speed data are visible to *every member of every workspace the
viewer belongs to* — no per-user filter anywhere. That is the privacy bug to
fix.

## 3. Semantics (decided with the user)

- **Private by default**: within a shared workspace, a member's completion
  list, times, stats, speed dashboard, and photos are visible only to
  themselves.
- **The household indicator**: every member sees, per item, who has completed
  it and **when (date only, never times)**: "You · Sam". Sources: a member's
  own completions, plus the group rule below.
- **Group solves count for the household**: a completion with
  `group_size ≥ 2` on an item in a *shared* workspace marks **all current
  members** of that workspace as having completed it (date = `finished_at`).
  Group completions in a personal workspace stay personal (a solo puzzler
  solving with a friend doesn't mark anyone else).
- **Opt-in sharing**: a per-membership `share_stats` flag (default off).
  While on, the member's completions (with times), photos, stats, and speed
  data become visible to other members of that workspace, and their name
  appears as a viewable filter on the stats/speed pages.
- **Share links**: a stats share link exposes **the link creator's** stats
  (consistent with privacy: a household aggregate would leak both members).
  Collection share links stay workspace-scoped as today.
- **Item status stays the household shelf state** (unopened, lent out,
  traded away, wishlist…): lent-out and traded are inherently household
  facts. "Completed" per person is *derived from completions*, not a shared
  status value. The existing rule that wishlist/traded items cannot take
  completions is unchanged.
- **Ownership tightening**: only a completion's author may edit or delete it
  (today any workspace member can delete any completion in scope).

## 4. Design

### Migrations (two small ones)

1. `user.display_name` — nullable string (~80). UI label: "Name" (first name
   in practice). Optional at registration; defaults to the email local-part
   until set; editable in Settings. Extends the fastapi-users schemas
   (`UserCreate`, `UserRead`, `UserUpdate`) the same way `invite_token` does.
2. `membership.share_stats` — boolean, default false.

No changes to `completion`, `timer`, or `share_link`.

### Backend

New endpoints (workspace router):

- `POST /api/v1/workspaces` — create a shared (non-personal) workspace;
  creator becomes owner. Name required.
- `POST /api/v1/invites/{token}/accept` — **join flow for existing users**:
  validates the invite (unused/unexpired), creates the membership for the
  authenticated user, marks the invite used. 409 if already a member.
  New-user registration keeps working as today via `invite_token` at
  register; both paths land in the same membership state.
- `PATCH /api/v1/workspaces/{workspace_id}/membership/me` — toggle own
  `share_stats`. Own membership only.
- `DELETE /api/v1/workspaces/{workspace_id}/membership/me` — leave a shared
  workspace (member only; an owner must not leave their household — 409;
  workspace deletion/transfer is out of scope).

Read-layer scoping (the heart of the feature):

- `completions`: list/detail/photos filter to `Completion.user_id == me`,
  plus completions of members whose `share_stats` is on (same workspace).
  Delete/edit restricted to the author.
- `stats` + `speed`: aggregate only the requesting user's completions across
  their workspaces (add the `user_id` filter — the aggregation shape is
  otherwise unchanged). New optional `user_id` query param on stats/speed
  endpoints, honored only when that member's `share_stats` is on; the share
  link path resolves `share_link.created_by` instead of the anonymous
  viewer.
- Household indicator: per item, a member summary
  (`user_id`, `display_name`, `last_finished_at`, `completions_count`) —
  no times — computed with the existing grouped-query pattern that already
  feeds `completions_count`, extended with the group-solve rule (a
  `group_size ≥ 2` completion in a shared workspace contributes a completed
  entry for every current member of that workspace). Surfaced on the item
  detail response and the collection list (cards show "You + Sam" style
  chips).

### Frontend

- **Settings — Household section** (new): create a household, copy an invite
  link, list members (display names, share-stats state), toggle own
  share-stats, leave household. No workspace switcher anywhere — the union
  view covers it.
- **Invite landing route** `/invite/{token}`: logged-out → hand off to
  registration with the token prefilled (existing register flow); logged-in
  → a confirm-join screen calling the accept endpoint.
- **AddItemPage**: an "Add to" selector — "My collection" / household —
  sending the already-supported `workspace_id`. Defaults to the household
  when the user belongs to one; remembers the last choice.
- **Collection cards + item detail**: "Completed by You (Jan 5) · Sam
  (Dec 28)" chips — dates only. Item detail's completion list shows own
  completions (times) plus shared members' (labeled per member).
- **Stats/speed pages**: mine by default; member chips for members with
  `share_stats` on, switching the view to theirs.
- **Registration**: optional Name field; Settings gets a Name edit.

## 5. Acceptance

- A household of two: create household, invite, existing user joins via the
  accept flow, new-user registration via invite both work.
- Both members see the same household items (added by either); each member's
  personal items stay invisible to the other.
- Each logs a solo completion: the other member sees the "completed by"
  chip with a date, but the completion's time does not appear anywhere in
  their views (item detail, completions list, stats, speed dashboard, share
  links).
- A together-solve (`group_size = 2`) marks both members completed.
- With `share_stats` on: the other member's times appear in the item's
  completion list, their name appears on the stats/speed member chips, and
  switching shows their dashboard.
- A stats share link shows the creator's stats only, logged out.
- Member A cannot delete or edit member B's completion.
- A member leaves the household: their data attribution is unaffected
  (their rows keep their user_id); the household indicator no longer lists
  them for new views.
- All existing solo behavior unchanged (personal workspace = single member;
  every scoping rule degenerates to today's behavior).

## 6. Tests focus

- **Visibility matrix** (the heart): a two-member household fixture — solo
  completion, group completion, share-stats on/off, stats/speed scoping,
  photos, delete/edit rights, share-link stats resolution.
- **Join flow**: accept-invite endpoint (happy, already-member 409, used and
  expired tokens, logged-out register path unchanged).
- **Group rule**: shared vs personal workspace `group_size ≥ 2`.
- **Migration/backfill**: `display_name` default from email local-part;
  `share_stats` default false.
- **Endpoint contracts**: create workspace, membership self-service (toggle,
  leave; own membership only), OpenAPI snapshot regenerated.
- **E2E** (`e2e/tests/household.spec.ts`, desktop + mobile): full family
  story — create household, invite, join as an existing user, both add a
  puzzle, both log completions (one together-solve), chips with dates,
  times invisible to the spouse until share-stats is toggled, share link
  shows creator stats.

## 7. Out of scope

- Workspace deletion or ownership transfer; multi-household membership UI
  beyond the union view; per-completion sharing granularity (the flag is
  all-or-nothing per membership); household-level stats aggregation;
  renaming "workspace" in the code (UI says "household", code keeps
  "workspace"); moderation of household members (owner vs member powers
  beyond invites stay as-is).

## 8. Open decisions at build time

- Whether the household indicator lives on `ItemOut` (computed, list+detail)
  or a detail-only endpoint with a lighter list chip — depends on the
  grouped-query cost at list scale.
- Default "Add to" target: household-if-member is the working default;
  revisit if multi-household users complain.
- Display-name fallback in chips when the member never set one (email
  local-part vs "Member").
- Whether stats share links pin the creator at creation time or resolve the
  current `created_by` (prefer current; trivial either way).
