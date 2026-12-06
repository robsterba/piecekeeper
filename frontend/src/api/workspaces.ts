import type { components } from "./schema";
import { apiJson } from "./client";

export type WorkspaceOut = components["schemas"]["WorkspaceOut"];

/** Workspaces the current user belongs to (with role and member count). */
export async function listWorkspaces(): Promise<WorkspaceOut[]> {
  return apiJson<WorkspaceOut[]>("/api/v1/workspaces");
}
