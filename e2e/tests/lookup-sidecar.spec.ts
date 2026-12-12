import {
  expect,
  test,
  type APIRequestContext,
  type Page,
} from "@playwright/test";

// v0.10.0 acceptance: the lookup sidecar (compose profile "lookup", wired as
// the "http" provider) turns barcode scans into unverified catalog hints.
// The sidecar boots with the shipped sample corpus; a barcode that exists
// only there takes the enrichment round trip: miss -> worker asks the
// sidecar -> corpus hit lands as an unverified entry -> the next scan
// resolves locally and adds in one tap.
//
// The enrichment lands in the instance-wide catalog, so the two Playwright
// projects must not share a barcode — each scans its own corpus row.

const ADMIN_EMAIL = "e2e-admin@example.com";
const ADMIN_PASSWORD = "correct-horse-battery";

// Corpus rows from lookup/fixtures/sample-corpus.tsv (boot-imported via
// LOOKUP_BOOTSTRAP_IMPORT in the e2e stack). One per project.
const CORPUS_ROWS = {
  desktop: {
    barcode: "4009991234567",
    brand: "Ravensburger",
    title: /Sunset Over The Harbor/,
    pieces: "1000 pieces",
  },
  mobile: {
    barcode: "4009997654321",
    brand: "Schmidt Spiele",
    title: /Karussell im Park/,
    pieces: "500 pieces",
  },
} as const;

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

  const email = `e2e-lookup-${Date.now()}-${Math.random()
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

async function loginViaUi(page: Page, user: {
  email: string;
  password: string;
}): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(user.email);
  await page.getByLabel("Password").fill(user.password);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("heading", { name: "Collection" })).toBeVisible();
}

test.describe("v0.10.0 lookup sidecar", () => {
  test("a corpus-only scan enriches through the sidecar and resolves on rescan", async ({
    page,
    request,
  }) => {
    const row = CORPUS_ROWS[
      test.info().project.name as keyof typeof CORPUS_ROWS
    ];
    const user = await inviteUser(request);
    await loginViaUi(page, user);

    // First scan: PieceKeeper's catalog has never seen this barcode. The
    // miss defers enrichment to the worker — the UI shows the fast manual
    // path, exactly as with no sidecar at all.
    await page.getByRole("link", { name: "Quick Add" }).click();
    await expect(page.getByRole("heading", { name: "Scan or enter UPC" })).toBeVisible();
    await page.getByTestId("manual-barcode").fill(row.barcode);
    await page.getByRole("button", { name: "Look up" }).click();
    await expect(page.getByText("No match yet")).toBeVisible();

    // The worker asks the sidecar; the corpus hit becomes an unverified
    // catalog entry (source="provider"). Poll the lookup API until the
    // enrichment lands.
    await expect
      .poll(
        async () => {
          const response = await request.get(
            `/api/v1/catalog/lookup?barcode=${row.barcode}`,
            { headers: { Authorization: `Bearer ${user.accessToken}` } },
          );
          const body = (await response.json()) as { status: string; source: string | null };
          return `${body.status}:${body.source}`;
        },
        { timeout: 20_000, message: "sidecar enrichment to land in the catalog" },
      )
      .toBe("found:provider");

    // Re-scan: the hint resolves locally now, with the corpus's details.
    await page.getByRole("button", { name: "Scan something else" }).click();
    await page.getByTestId("manual-barcode").fill(row.barcode);
    await page.getByRole("button", { name: "Look up" }).click();
    await expect(page.getByText("Found a match")).toBeVisible();
    await expect(page.getByText(row.title)).toBeVisible();
    await expect(page.getByText(row.brand).first()).toBeVisible();
    await expect(page.getByText(row.pieces)).toBeVisible();
    await expect(page.getByText(/community entry — check the details/)).toBeVisible();

    // One tap adds the item against the enriched entry.
    await page.getByRole("button", { name: "Add to collection" }).click();
    await expect(page.getByRole("heading", { name: row.title })).toBeVisible();
    await expect(page.locator(".badge-unopened")).toBeVisible();
  });
});
