import {
  expect,
  test,
  type APIRequestContext,
  type Page,
} from "@playwright/test";

// Phase 5 acceptance (plan §12): the recommendation endpoint returns sensible
// suggestions from seeded history. Seeded via API (the arrange-then-look
// pattern shared with phases 2-4): a fresh puzzler with a clear brand
// history, one wishlist candidate that matches it, and one off-profile
// unopened candidate. The Discover page must rank the matching wishlist puzzle
// first with an honest reason; the narrative card stays absent while no LLM
// is configured (narratives are an optional decoration, not the product).

const ADMIN_EMAIL = "e2e-admin@example.com";
const ADMIN_PASSWORD = "correct-horse-battery";

interface UserCast {
  email: string;
  password: string;
  accessToken: string;
}

async function ensureAdmin(request: APIRequestContext): Promise<string> {
  await request.post("/api/v1/auth/register", {
    data: { email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  const login = await request.post("/api/v1/auth/login", {
    data: { email: ADMIN_EMAIL, password: ADMIN_PASSWORD },
  });
  expect(login.ok()).toBeTruthy();
  return ((await login.json()) as { access_token: string }).access_token;
}

async function inviteUser(request: APIRequestContext): Promise<UserCast> {
  const adminToken = await ensureAdmin(request);
  const workspaces = await request.get("/api/v1/workspaces", {
    headers: { Authorization: `Bearer ${adminToken}` },
  });
  const personal = (
    (await workspaces.json()) as { id: string; is_personal: boolean }[]
  ).find((w) => w.is_personal);
  const invite = await request.post("/api/v1/invites", {
    headers: { Authorization: `Bearer ${adminToken}` },
    data: { workspace_id: personal!.id, role: "member" },
  });
  expect(invite.ok()).toBeTruthy();
  const token = ((await invite.json()) as { token: string }).token;

  const email = `e2e-phase5-${Date.now()}-${Math.random()
    .toString(36)
    .slice(2, 8)}@example.com`;
  const password = "puzzle-times-two";
  const registered = await request.post("/api/v1/auth/register", {
    data: { email, password, invite_token: token },
  });
  expect(registered.ok()).toBeTruthy();
  const login = await request.post("/api/v1/auth/login", {
    data: { email, password },
  });
  expect(login.ok()).toBeTruthy();
  return {
    email,
    password,
    accessToken: ((await login.json()) as { access_token: string }).access_token,
  };
}

async function loginViaUi(page: Page, user: UserCast): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Password").fill(user.password);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("heading", { name: "Collection" })).toBeVisible();
}

/** Add a collection item directly through the API. */
async function addItem(
  request: APIRequestContext,
  accessToken: string,
  puzzle: { brand: string; title: string; piece_count: number },
  status: string,
): Promise<{ id: string }> {
  const response = await request.post("/api/v1/collection/items", {
    headers: { Authorization: `Bearer ${accessToken}` },
    data: { puzzle, status },
  });
  expect(response.ok()).toBeTruthy();
  return (await response.json()) as { id: string };
}

test.describe("Phase 5: recommendations", () => {
  test("the Discover page ranks the matching wishlist puzzle first with a reason", async ({
    page,
    request,
  }) => {
    const user = await inviteUser(request);
    const marker = `${Date.now()}${Math.random().toString(10).slice(2, 5)}`;

    // History: three finished Pomegranate Artesa 1000-piece puzzles.
    const finishedDays = ["2026-11-20", "2026-11-25", "2026-11-30"];
    for (const [index, day] of finishedDays.entries()) {
      const item = await addItem(
        request,
        user.accessToken,
        {
          brand: "Pomegranate Artesa",
          title: `Artesa Done ${index} ${marker}`,
          piece_count: 1000,
        },
        "in_progress",
      );
      const logged = await request.post("/api/v1/completions", {
        headers: { Authorization: `Bearer ${user.accessToken}` },
        data: {
          item_id: item.id,
          finished_at: day,
          active_seconds: 5400,
          mode: "casual",
        },
      });
      expect(logged.ok()).toBeTruthy();
    }

    // Candidates: a wishlist puzzle matching the history, and an off-profile
    // unopened one (3000 pieces, unknown brand → no signals, score 0).
    await addItem(
      request,
      user.accessToken,
      {
        brand: "Pomegranate Artesa",
        title: `Artesa Wish ${marker}`,
        piece_count: 1000,
      },
      "wishlist",
    );
    await addItem(
      request,
      user.accessToken,
      { brand: "Gibsons", title: `Harbour Lights ${marker}`, piece_count: 3000 },
      "unopened",
    );

    await loginViaUi(page, user);
    await page.goto("/discover");
    await expect(page.getByRole("heading", { name: "Discover" })).toBeVisible();

    // The brand-matched wishlist puzzle leads the list.
    const suggestions = page.locator(".recommendation-list li");
    await expect(suggestions).not.toHaveCount(0);
    await expect(suggestions.first()).toContainText(`Artesa Wish ${marker}`);
    await expect(suggestions.first()).toContainText(/you've finished 3 Pomegranate Artesa/i);

    // The §14 sponsored hook renders nothing while every slot is heuristic.
    await expect(page.getByText("Sponsored")).toHaveCount(0);

    // No LLM configured → no narrative card (narratives are optional).
    await expect(page.locator(".narrative-card")).toHaveCount(0);

    // The suggestion links into the collection item.
    await page.getByRole("link", { name: `Artesa Wish ${marker}` }).click();
    await expect(page).toHaveURL(new RegExp(`/items/[^/]+$`));
    await expect(
      page.getByRole("heading", { name: `Artesa Wish ${marker}` }),
    ).toBeVisible();
  });
});
