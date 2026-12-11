import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../src/auth/AuthContext";
import { ThemeProvider } from "../src/theme/ThemeContext";
import { ScanPanel } from "../src/components/ScanPanel";
import type { LookupOut, PuzzleOut } from "../src/api/catalog";

vi.mock("../src/api/catalog", () => ({
  lookupBarcode: vi.fn(),
  confirmPuzzle: vi.fn(),
  correctPuzzle: vi.fn(),
  flagPuzzle: vi.fn(),
}));

vi.mock("../src/api/collection", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/api/collection")>();
  return { ...actual, addItem: vi.fn() };
});

vi.mock("../src/api/workspaces", () => ({
  listWorkspaces: vi.fn(),
}));

vi.mock("../src/scanner/barcode", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/scanner/barcode")>();
  return {
    ...actual,
    barcodeDetectorSupported: vi.fn().mockReturnValue(false),
    openBarcodeScanner: vi.fn().mockResolvedValue({ start: vi.fn(), stop: vi.fn() }),
  };
});

import { confirmPuzzle, correctPuzzle, flagPuzzle, lookupBarcode } from "../src/api/catalog";
import { listWorkspaces } from "../src/api/workspaces";

const WS_MINE = "ws-mine";
const WS_OTHER = "ws-someone-else";

function communityLookup(workspaceId: string | null): LookupOut {
  return {
    status: "found",
    source: "community",
    confidence: 0.6,
    puzzle: {
      id: "puzzle-77",
      barcode: "4001234567890",
      brand: "Ravensburger",
      title: "Blossom Bounty",
      piece_count: 1000,
      artist: null,
      dimensions: null,
      image_url: null,
      source: "user",
      verified: false,
      verified_at: null,
      verified_by_user_id: null,
      workspace_id: workspaceId,
    },
  };
}

function verifiedLookup(): LookupOut {
  return {
    status: "found",
    source: "catalog",
    confidence: 1.0,
    puzzle: {
      id: "puzzle-78",
      barcode: "4009999999999",
      brand: "Educa",
      title: "Mouse Bookshop",
      piece_count: 500,
      artist: null,
      dimensions: null,
      image_url: null,
      source: "user",
      verified: true,
      verified_at: "2025-12-02T10:00:00Z",
      verified_by_user_id: "user-2",
      workspace_id: WS_OTHER,
    },
  };
}

function renderScan() {
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={["/scan"]}>
          <ScanPanel />
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  );
}

async function scanBarcode(lookup: LookupOut) {
  vi.mocked(lookupBarcode).mockResolvedValue(lookup);
  renderScan();
  await userEvent.type(screen.getByTestId("manual-barcode"), "4001234567890");
  await userEvent.click(screen.getByRole("button", { name: "Look up" }));
  await screen.findByText("Found a match");
}

beforeEach(() => {
  window.localStorage.clear();
  vi.mocked(lookupBarcode).mockReset();
  vi.mocked(confirmPuzzle).mockReset();
  vi.mocked(correctPuzzle).mockReset();
  vi.mocked(flagPuzzle).mockReset();
  vi.mocked(listWorkspaces).mockReset().mockResolvedValue([
    {
      id: WS_MINE,
      name: "Home",
      is_personal: true,
      share_stats: false,
      is_shared: false,
      created_at: "2025-12-01T10:00:00Z",
      role: "owner",
      member_count: 1,
    },
  ]);
});

describe("ScanPanel community verification (Phase 4)", () => {
  it("confirms another puzzler's unverified entry", async () => {
    await scanBarcode(communityLookup(WS_OTHER));
    const updated: PuzzleOut = {
      ...communityLookup(WS_OTHER).puzzle!,
      verified: true,
      verified_at: "2025-12-02T09:00:00Z",
      verified_by_user_id: "user-1",
    };
    vi.mocked(confirmPuzzle).mockResolvedValue(updated);

    await userEvent.click(screen.getByRole("button", { name: "Details look right — confirm" }));

    await waitFor(() => expect(confirmPuzzle).toHaveBeenCalledWith("puzzle-77"));
    expect(
      await screen.findByText(/you verified this entry for every future scan/),
    ).toBeVisible();
    // The card now reflects the verified state.
    expect(screen.getByText(/verified catalog entry/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Details look right — confirm" })).toBeNull();
  });

  it("corrects details and verifies the entry as the scanner", async () => {
    await scanBarcode(communityLookup(WS_OTHER));
    const updated: PuzzleOut = {
      ...communityLookup(WS_OTHER).puzzle!,
      piece_count: 1500,
      verified: true,
      verified_at: "2025-12-02T09:00:00Z",
      verified_by_user_id: "user-1",
    };
    vi.mocked(correctPuzzle).mockResolvedValue(updated);

    await userEvent.click(screen.getByRole("button", { name: "Fix details" }));
    await userEvent.clear(screen.getByTestId("correct-pieces"));
    await userEvent.type(screen.getByTestId("correct-pieces"), "1500");
    await userEvent.click(screen.getByRole("button", { name: "Save correction" }));

    await waitFor(() =>
      expect(correctPuzzle).toHaveBeenCalledWith("puzzle-77", {
        brand: "Ravensburger",
        title: "Blossom Bounty",
        piece_count: 1500,
        artist: null,
        dimensions: null,
      }),
    );
    expect(await screen.findByText(/correction verified this entry/)).toBeVisible();
    expect(screen.getByText(/1500 pieces/)).toBeVisible();
  });

  it("offers correction instead of confirmation for the contributor's own entry", async () => {
    await scanBarcode(communityLookup(WS_MINE));

    expect(
      screen.queryByRole("button", { name: "Details look right — confirm" }),
    ).toBeNull();
    expect(screen.getByText(/Your contribution/)).toBeVisible();
    expect(screen.getByRole("button", { name: "Fix details" })).toBeVisible();
  });

  it("flags a verified entry instead of editing it", async () => {
    await scanBarcode(verifiedLookup());
    expect(screen.queryByRole("button", { name: "Fix details" })).toBeNull();

    await userEvent.click(screen.getByRole("button", { name: "Flag it for review" }));
    await userEvent.type(screen.getByTestId("flag-reason"), "Wrong piece count on the box");
    vi.mocked(flagPuzzle).mockResolvedValue(undefined);
    await userEvent.click(screen.getByRole("button", { name: "Send report" }));

    await waitFor(() =>
      expect(flagPuzzle).toHaveBeenCalledWith("puzzle-78", "Wrong piece count on the box"),
    );
    expect(await screen.findByText(/a moderator will take a look/)).toBeVisible();
  });
});
