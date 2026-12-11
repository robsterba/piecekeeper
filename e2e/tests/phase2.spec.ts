import {
  expect,
  test,
  type APIRequestContext,
  type Page,
} from "@playwright/test";

// Phase 2 acceptance (plan §12): scan a barcode and get either a match or a
// fast manual path; take and view photos; add a puzzle with no signal and
// see it sync later. The camera itself cannot decode in headless Chromium —
// the scan flow is driven through the manual-entry path, which is the
// same pipeline the camera feeds (§6 steps 2-5); the decode layer is covered
// by Vitest.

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

  const email = `e2e-phase2-${Date.now()}-${Math.random()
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

async function waitForServiceWorker(page: Page): Promise<void> {
  // The precached shell is what serves the app offline; make sure the SW
  // is active before the test pulls the network.
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => undefined));
}

function uniqueBarcode(): string {
  return `4${Date.now()}${Math.random().toString(10).slice(2, 6)}`;
}

test.describe("Phase 2: scanning", () => {
  test("a known barcode matches the catalog and adds in one tap", async ({
    page,
    request,
  }) => {
    const user = await inviteUser(request);
    await loginViaUi(page, user);

    // Arrange: a catalog entry exists because someone added this puzzle
    // before (community entry, unverified — the common self-host case).
    const barcode = uniqueBarcode();
    const marker = `Lighthouse ${Math.random().toString(36).slice(2, 7)}`;
    const added = await request.post("/api/v1/collection/items", {
      headers: { Authorization: `Bearer ${user.accessToken}` },
      data: {
        puzzle: { brand: "Cobble Hill", title: marker, piece_count: 750, barcode },
        status: "unopened",
        missing_pieces: 0,
        tags: [],
      },
    });
    expect(added.ok()).toBeTruthy();

    // Act: scan flow via the manual entry field (same pipeline as the camera).
    await page.getByRole("link", { name: "Quick Add" }).click();
    await expect(page.getByRole("heading", { name: "Scan or enter UPC" })).toBeVisible();
    await page.getByTestId("manual-barcode").fill(barcode);
    await page.getByRole("button", { name: "Look up" }).click();

    // Found: the fast add path (plan §6 step 4).
    await expect(page.getByText("Found a match")).toBeVisible();
    await expect(page.getByText(marker)).toBeVisible();
    await page.getByRole("button", { name: "Add to collection" }).click();

    // The item exists and points at the same catalog puzzle.
    await expect(page.getByRole("heading", { name: marker })).toBeVisible();
    await expect(page.getByText("Cobble Hill")).toBeVisible();
    await expect(page.locator(".badge-unopened")).toBeVisible();
  });

  test("an unknown barcode leads to a prefilled manual add", async ({ page, request }) => {
    const user = await inviteUser(request);
    await loginViaUi(page, user);

    const barcode = uniqueBarcode();
    await page.getByRole("link", { name: "Quick Add" }).click();
    await page.getByTestId("manual-barcode").fill(barcode);
    await page.getByRole("button", { name: "Look up" }).click();

    // not_found is a normal outcome; the manual path carries the barcode.
    await expect(page.getByText("No match yet")).toBeVisible();
    await page
      .getByRole("link", { name: /Add manually with this barcode/ })
      .click();

    await expect(page.getByRole("heading", { name: "Add puzzle" })).toBeVisible();
    await expect(page.getByLabel("Barcode")).toHaveValue(barcode);

    // Complete the manual entry (§6 step 5: the barcode is always saved).
    const marker = `Windmill ${Math.random().toString(36).slice(2, 7)}`;
    await page.getByLabel("Brand *").fill("Ravensburger");
    await page.getByLabel("Title *").fill(marker);
    await page.getByLabel("Pieces *").fill("500");
    await page.getByRole("button", { name: "Add to collection" }).click();
    await expect(page.getByRole("heading", { name: marker })).toBeVisible();

    // The next scan of the same barcode now finds it.
    await page.getByRole("link", { name: "Quick Add" }).click();
    await page.getByTestId("manual-barcode").fill(barcode);
    await page.getByRole("button", { name: "Look up" }).click();
    await expect(page.getByText("Found a match")).toBeVisible();
    await expect(page.getByText(marker)).toBeVisible();
  });
});

test.describe("Phase 2: offline adds", () => {
  test("an add made with no signal syncs when back online", async ({
    page,
    request,
  }) => {
    test.setTimeout(60_000);
    const user = await inviteUser(request);
    await loginViaUi(page, user);
    await waitForServiceWorker(page);

    // Go dark and add a puzzle anyway.
    const context = page.context();
    await context.setOffline(true);
    await page.getByRole("link", { name: "Add puzzle" }).first().click();
    await expect(page.getByRole("heading", { name: "Add puzzle" })).toBeVisible();

    const marker = `Offline ${Math.random().toString(36).slice(2, 7)}`;
    await page.getByLabel("Brand *").fill("Educa");
    await page.getByLabel("Title *").fill(marker);
    await page.getByLabel("Pieces *").fill("1500");
    await page.getByRole("button", { name: "Add to collection" }).click();

    // The app stays usable offline and the add is visibly queued.
    await expect(page.getByTestId("queued-banner")).toBeVisible();
    await expect(page.getByTestId("queued-banner")).toContainText("1 add");

    // Reconnect: the queue flushes and the collection shows the puzzle.
    await context.setOffline(false);
    await expect(page.getByText(/offline add synced/)).toBeVisible();
    await expect(page.getByText(marker)).toBeVisible();
    await expect(page.getByTestId("queued-banner")).toHaveCount(0);
  });
});

test.describe("Phase 2: photos", () => {
  test("upload a photo on a completion and see it in the gallery", async ({
    page,
    request,
  }) => {
    const user = await inviteUser(request);

    // Arrange: one item with one logged completion.
    const marker = `Sunset ${Math.random().toString(36).slice(2, 7)}`;
    const item = await request.post("/api/v1/collection/items", {
      headers: { Authorization: `Bearer ${user.accessToken}` },
      data: {
        puzzle: { brand: "Heye", title: marker, piece_count: 2000 },
        status: "completed",
        missing_pieces: 0,
        tags: [],
      },
    });
    expect(item.ok()).toBeTruthy();
    const itemId = ((await item.json()) as { id: string }).id;
    const completion = await request.post("/api/v1/completions", {
      headers: { Authorization: `Bearer ${user.accessToken}` },
      data: { item_id: itemId, finished_at: "2025-12-20", active_seconds: 5400 },
    });
    expect(completion.ok()).toBeTruthy();

    await loginViaUi(page, user);
    await page.goto("/");
    await page.getByText(marker).click();
    await expect(page.getByRole("heading", { name: marker })).toBeVisible();

    // Upload a photo from the completion row (plan §8).
    const png = Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
      "base64",
    );
    const input = page.getByLabel("Add photo");
    await input.setInputFiles({
      name: "finished.png",
      mimeType: "image/png",
      buffer: png,
    });

    // The thumbnail appears once processed client-side (server stores it).
    await expect(page.locator('img[alt="Completion photo"]')).toHaveCount(1);
    const thumb = page.locator(".photo-thumb").first();
    await expect(thumb).toBeVisible();
  });
});
