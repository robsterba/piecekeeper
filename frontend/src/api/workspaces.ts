import type { components } from "./schema";
import { apiJson, jsonInit } from "./client";

export type WorkspaceOut = components["schemas"]["WorkspaceOut"];
export type MemberOut = components["schemas"]["MemberOut"];
export type InviteCreated = components["schemas"]["InviteCreated"];

/** Workspaces the current user belongs to (with role and member count). */
export async function listWorkspaces(): Promise<WorkspaceOut[]> {
  return apiJson<WorkspaceOut[]>("/api/v1/workspaces");
}

/** Create a shared (household) workspace; the caller becomes its owner. */
export async function createWorkspace(name: string): Promise<WorkspaceOut> {
  return apiJson<WorkspaceOut>("/api/v1/workspaces", jsonInit("POST", { name }));
}

/** Members of one workspace (only current members may call this). */
export async function listMembers(workspaceId: string): Promise<MemberOut[]> {
  return apiJson<MemberOut[]>(`/api/v1/workspaces/${workspaceId}/members`);
}

/** Join a workspace via an invite token (the household join flow for
 * existing accounts; new accounts register with the token instead). */
export async function acceptInvite(token: string): Promise<WorkspaceOut> {
  return apiJson<WorkspaceOut>(`/api/v1/invites/${token}/accept`, jsonInit("POST", {}));
}

/** Flip own share_stats: while on, this member's times/stats are visible to
 * the workspace's other members. Private by default. */
export async function updateMyMembership(
  workspaceId: string,
  shareStats: boolean,
): Promise<MemberOut> {
  return apiJson<MemberOut>(
    `/api/v1/workspaces/${workspaceId}/membership/me`,
    jsonInit("PATCH", { share_stats: shareStats }),
  );
}

/** Leave a shared workspace (owners cannot; deleting is out of scope). */
export async function leaveWorkspace(workspaceId: string): Promise<void> {
  await apiJson<void>(`/api/v1/workspaces/${workspaceId}/membership/me`, { method: "DELETE" });
}

/** Create a single-use invite for a household the caller owns. */
export async function createWorkspaceInvite(workspaceId: string): Promise<InviteCreated> {
  return apiJson<InviteCreated>(
    "/api/v1/invites",
    jsonInit("POST", { workspace_id: workspaceId, role: "member" }),
  );
}

/** The caller's households — true shared workspaces. Memberships in other
 * people's personal workspaces don't count: ``is_personal`` is
 * viewer-relative and cannot tell a household from an invited-into shelf. */
export async function listSharedWorkspaces(): Promise<WorkspaceOut[]> {
  const all = await listWorkspaces();
  return all.filter((workspace) => workspace.is_shared);
}

/** Everyone the caller shares a household with, deduplicated. Powers the
 * member chips on the stats pages. */
export async function listFellowMembers(): Promise<MemberOut[]> {
  const shared = await listSharedWorkspaces();
  const members = await Promise.all(shared.map((workspace) => listMembers(workspace.id)));
  const byId = new Map<string, MemberOut>();
  for (const member of members.flat()) byId.set(member.user_id, member);
  return [...byId.values()];
}
