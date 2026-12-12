import type { components } from "./schema";
import { apiJson, jsonInit } from "./client";

export type AdminUser = components["schemas"]["AdminUserOut"];

/** Accounts list for the admin area (superuser only). */
export async function listAdminUsers(): Promise<AdminUser[]> {
  return apiJson<AdminUser[]>("/api/v1/admin/users");
}

/** Promote or demote an account. Guards: no flipping your own flag, and the
 * last superuser cannot be demoted. */
export async function setAdminFlag(
  id: string,
  isSuperuser: boolean,
): Promise<AdminUser> {
  return apiJson<AdminUser>(
    `/api/v1/admin/users/${id}`,
    jsonInit("PATCH", { is_superuser: isSuperuser }),
  );
}
