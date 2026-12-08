import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../src/api/client";
import { AuthProvider } from "../src/auth/AuthContext";
import { ThemeProvider } from "../src/theme/ThemeContext";
import { SharePanel } from "../src/components/SharePanel";
import { SharedViewPage } from "../src/pages/SharedViewPage";
import type { ShareOut, SharedPayloadOut } from "../src/api/sharing";
import type { WorkspaceOut } from "../src/api/workspaces";

vi.mock("../src/api/sharing", () => ({
  createShare: vi.fn(),
  listShares: vi.fn(),
  revokeShare: vi.fn(),
  getShared: vi.fn(),
}));

vi.mock("../src/api/workspaces", () => ({
  listWorkspaces: vi.fn(),
}));

import { createShare, getShared, listShares, revokeShare } from "../src/api/sharing";
import { listWorkspaces } from "../src/api/workspaces";

const ownerWorkspace: WorkspaceOut = {
  id: "ws-1",
  name: "Home Collection",
  is_personal: true,
  share_stats: false,
  is_shared: false,
  created_at: "2025-12-01T10:00:00Z",
  role: "owner",
  member_count: 2,
};

function shareFixture(overrides: Partial<ShareOut> = {}): ShareOut {
  return {
    id: "share-1",
    token: "tok-abc123",
    kind: "collection",
    workspace_id: "ws-1",
    workspace_name: "Home Collection",
    created_at: "2025-12-02T10:00:00Z",
    revoked_at: null,
    ...overrides,
  };
}

function collectionPayload(): SharedPayloadOut {
  return {
    kind: "collection",
    workspace_name: "Home Collection",
    collection: {
      total: 1,
      items: [
        {
          id: "item-1",
          status: "completed",
          tags: ["landscape"],
          completions_count: 2,
          created_at: "2025-12-01T10:00:00Z",
          puzzle: {
            id: "puzzle-1",
            barcode: "4001234567890",
            brand: "Ravensburger",
            title: "Blossom Bounty",
            piece_count: 1000,
            artist: null,
            dimensions: null,
            image_url: null,
            source: "user",
            verified: true,
            verified_at: "2025-12-01T10:00:00Z",
            verified_by_user_id: "user-2",
            workspace_id: "ws-9",
          },
        },
      ],
    },
    stats: null,
  };
}

beforeEach(() => {
  window.localStorage.clear();
  vi.mocked(createShare).mockReset();
  vi.mocked(listShares).mockReset();
  vi.mocked(revokeShare).mockReset();
  vi.mocked(getShared).mockReset();
  vi.mocked(listWorkspaces).mockReset().mockResolvedValue([ownerWorkspace]);
  Object.assign(navigator, {
    clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
  });
});

function renderPanel(kind: "collection" | "stats" = "collection") {
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter>
          <SharePanel kind={kind} />
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  );
}

describe("SharePanel", () => {
  it("creates a link for an owned workspace and shows the URL", async () => {
    vi.mocked(listShares).mockResolvedValueOnce([]).mockResolvedValue([shareFixture()]);
    vi.mocked(createShare).mockResolvedValue(shareFixture());
    renderPanel();

    await userEvent.click(await screen.findByRole("button", { name: "Create link" }));

    await waitFor(() =>
      expect(createShare).toHaveBeenCalledWith("ws-1", "collection"),
    );
    const input = await screen.findByLabelText("Share link for Home Collection");
    expect(input).toHaveValue(`${window.location.origin}/share/tok-abc123`);
  });

  it("copies and revokes links", async () => {
    vi.mocked(listShares).mockResolvedValue([shareFixture()]);
    renderPanel();

    await userEvent.click(await screen.findByRole("button", { name: "Copy" }));
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(
      `${window.location.origin}/share/tok-abc123`,
    );
    expect(await screen.findByRole("button", { name: "Copied" })).toBeVisible();

    await userEvent.click(screen.getByRole("button", { name: "Revoke" }));
    await waitFor(() => expect(revokeShare).toHaveBeenCalledWith("tok-abc123"));
  });

  it("filters the list to its own kind and marks revoked links", async () => {
    vi.mocked(listShares).mockResolvedValue([
      shareFixture(),
      shareFixture({ id: "share-2", token: "tok-stats", kind: "stats" }),
      shareFixture({
        id: "share-3",
        token: "tok-gone",
        kind: "stats",
        revoked_at: "2025-12-03T10:00:00Z",
      }),
    ]);
    renderPanel("stats");

    const inputs = await screen.findAllByLabelText("Share link for Home Collection");
    expect(inputs.map((el) => el.getAttribute("value"))).toEqual([
      `${window.location.origin}/share/tok-stats`,
      `${window.location.origin}/share/tok-gone`,
    ]);
    expect(screen.getByText("Revoked")).toBeVisible();
    // Only the still-active link keeps its Revoke button.
    expect(screen.getAllByRole("button", { name: "Revoke" })).toHaveLength(1);
  });

  it("tells members they cannot create links", async () => {
    vi.mocked(listShares).mockResolvedValue([]);
    vi.mocked(listWorkspaces).mockResolvedValue([
      { ...ownerWorkspace, role: "member" },
    ]);
    renderPanel();

    expect(
      await screen.findByText("Only workspace owners can create share links."),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: "Create link" })).toBeNull();
  });
});

function renderShared(token = "tok-abc123") {
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={[`/share/${token}`]}>
          <Routes>
            <Route path="/share/:token" element={<SharedViewPage />} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  );
}

describe("SharedViewPage (public, logged-out)", () => {
  it("renders a shared collection read-only", async () => {
    vi.mocked(getShared).mockResolvedValue(collectionPayload());
    renderShared();

    expect(await screen.findByText("Blossom Bounty")).toBeVisible();
    expect(screen.getByText("1,000 pieces")).toBeVisible();
    expect(screen.getByText("landscape")).toBeVisible();
    expect(screen.getByText("Solved 2 times")).toBeVisible();
    // Read-only: no links into the authenticated app.
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("renders a shared stats summary", async () => {
    vi.mocked(getShared).mockResolvedValue({
      kind: "stats",
      workspace_name: "Home Collection",
      collection: null,
      stats: {
        summary: {
          completions: 4,
          total_active_seconds: 36000,
          total_pieces: 4000,
          pieces_per_minute: 6.7,
          by_bucket: [
            {
              label: "1000-1499",
              completions: 4,
              total_active_seconds: 36000,
              total_pieces: 4000,
              pieces_per_minute: 6.7,
            },
          ],
        },
      },
    });
    renderShared();

    expect(await screen.findByText("puzzles completed")).toBeVisible();
    expect(screen.getByText("10h", { selector: ".stat-value" })).toBeVisible();
    expect(screen.getByText("4,000")).toBeVisible();
  });

  it("shows a friendly notice for revoked or unknown links", async () => {
    vi.mocked(getShared).mockRejectedValue(new ApiError(404, "Share link not found"));
    renderShared("tok-gone");

    expect(await screen.findByText("Link unavailable")).toBeVisible();
    expect(screen.getByText("This link is invalid or was revoked.")).toBeVisible();
  });
});
