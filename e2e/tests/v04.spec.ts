import { expect, test, type APIRequestContext, type Page } from "@playwright/test";
import { mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

// v0.4.0 acceptance: a box image uploaded from the item page shows up across
// the UI (persisted server-side, served from the public media route), and a
// CSV import lands rows in the collection with a row-level report.

const ADMIN_EMAIL = "e2e-admin@example.com";
const ADMIN_PASSWORD = "correct-horse-battery";

// 1x1 red PNG: decodes server-side, resizes client-side, no external file.
const TINY_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC",
  "base64",
);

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

  const email = `e2e-v04-${Date.now()}-${Math.random()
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

function marker(prefix: string): string {
  return `${prefix} ${Math.random().toString(36).slice(2, 7)}`;
}

test.describe("v0.4.0 box images", () => {
  test("an uploaded box image persists and shows across the UI", async ({
    page,
    request,
  }) => {
    const user = await inviteUser(request);
    const title = marker("Summit");
    const added = await request.post("/api/v1/collection/items", {
      headers: { Authorization: `Bearer ${user.accessToken}` },
      data: {
        puzzle: { brand: "Ravensburger", title, piece_count: 1000 },
        status: "unopened",
        missing_pieces: 0,
        tags: [],
      },
    });
    expect(added.ok()).toBeTruthy();
    const { id: itemId } = (await added.json()) as { id: string };

    await loginViaUi(page, user);
    await page.goto(`/items/${itemId}`);
    await page.getByRole("button", { name: "Edit catalog details" }).click();

    // Upload replaces the URL with the persisted media URL and previews it.
    await page.locator('input[type="file"]').setInputFiles({
      name: "box.png",
      mimeType: "image/png",
      buffer: TINY_PNG,
    });
    const urlField = page.getByLabel(/Image URL/);
    await expect(urlField).toHaveValue(/^\/api\/v1\/media\/catalog\//);
    await expect(page.locator(".image-edit-preview img")).toBeVisible();

    await page.getByRole("button", { name: "Save catalog entry" }).click();
    await expect(page.getByRole("heading", { name: title })).toBeVisible();

    // The collection grid now leads with the image.
    await page.getByRole("link", { name: "PieceKeeper" }).click();
    const card = page.locator(".item-card").filter({ hasText: title });
    await expect(card).toBeVisible();
    await expect(card.locator("img")).toBeVisible();
  });
});

test.describe("v0.4.0 CSV import", () => {
  test("imports good rows, reports bad ones, and refreshes the collection", async ({
    page,
    request,
  }) => {
    const user = await inviteUser(request);
    await loginViaUi(page, user);

    // v0.9.0: import lives on Settings; the panel is always expanded there.
    await page.goto("/settings");
    await expect(page.getByRole("heading", { name: "Import CSV" })).toBeVisible();

    // The template downloads for later edits.
    const downloadPromise = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download template" }).click();
    expect((await downloadPromise).suggestedFilename()).toBe(
      "piecekeeper-import-template.csv",
    );

    const first = marker("Harbor");
    const second = marker("Lagoon");
    const csv = [
      "brand,title,piece_count,status,tags",
      `Ravensburger,${first},1000,completed,"sea; boats"`,
      `Educa,${second},500,wishlist,`,
      `Educa,Broken row,many,,`,
    ].join("\n");
    mkdirSync(join(tmpdir(), "piecekeeper-e2e"), { recursive: true });
    const csvPath = join(tmpdir(), "piecekeeper-e2e", `import-${Date.now()}.csv`);
    writeFileSync(csvPath, csv, "utf-8");

    await page.locator('input[type="file"]').setInputFiles(csvPath);

    await expect(page.getByText(/Imported 2 items, 1 row failed/)).toBeVisible();
    await expect(page.getByText(/Row 3: piece_count/)).toBeVisible();

    // The imported rows are on the collection when we head back.
    await page.goto("/");
    await expect(page.locator(".item-card").filter({ hasText: first })).toBeVisible();
    await expect(page.locator(".item-card").filter({ hasText: second })).toBeVisible();
  });
});
