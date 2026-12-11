import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../src/auth/AuthContext";
import { ThemeProvider } from "../src/theme/ThemeContext";
import { QuickAddPage } from "../src/pages/QuickAddPage";
import { SettingsPage } from "../src/pages/SettingsPage";
import type { UrlLookupOut } from "../src/api/urlIngest";

vi.mock("../src/api/urlIngest", () => ({
  lookupUrl: vi.fn(),
}));

vi.mock("../src/api/catalog", () => ({
  lookupBarcode: vi.fn(),
  confirmPuzzle: vi.fn(),
  correctPuzzle: vi.fn(),
  flagPuzzle: vi.fn(),
}));

vi.mock("../src/api/workspaces", () => ({
  listWorkspaces: vi.fn().mockResolvedValue([
    {
      id: "ws-1",
      name: "Home",
      is_personal: true,
      created_at: "2025-12-01T10:00:00Z",
      role: "owner",
      member_count: 1,
    },
  ]),
}));

vi.mock("../src/api/collection", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/api/collection")>();
  return { ...actual, addItem: vi.fn(), downloadExport: vi.fn() };
});

vi.mock("../src/api/feedback", () => ({
  submitFeedback: vi.fn(),
  listFeedback: vi.fn(),
  deleteFeedback: vi.fn(),
}));

// No camera in jsdom: the scan panel needs the scanner module mocked.
vi.mock("../src/scanner/barcode", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/scanner/barcode")>();
  return {
    ...actual,
    barcodeDetectorSupported: vi.fn().mockReturnValue(false),
    openBarcodeScanner: vi.fn().mockResolvedValue({
      start: vi.fn(),
      stop: vi.fn(),
    }),
  };
});

import { lookupUrl } from "../src/api/urlIngest";

function foundLookup(): UrlLookupOut {
  return {
    url: "https://www.puzzlewarehouse.com/p/bookshop/",
    domain: "www.puzzlewarehouse.com",
    status: "found",
    reason: null,
    title: "The Bookshop",
    brand: "Ravensburger",
    piece_count: 1000,
    artist: "Aimee Stewart",
    dimensions: "27 x 20 in",
    image_url: "https://cdn.puzzlewarehouse.example/img/bookshop.jpg",
    barcode: "4005556123456",
    catalog_match: null,
  };
}

/** Renders the hub plus a probe route that records the add form's handoff
 * state, so the URL panel's navigation can be asserted end to end. */
let probeState: unknown = null;

function Probe() {
  const location = useLocation();
  probeState = location.state;
  return <p data-testid="probe">add form</p>;
}

function renderQuickAdd() {
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={["/quick-add"]}>
          <Routes>
            <Route path="/quick-add" element={<QuickAddPage />} />
            <Route path="/items/new" element={<Probe />} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  );
}

beforeEach(() => {
  window.localStorage.clear();
  vi.mocked(lookupUrl).mockReset();
});

describe("QuickAddPage", () => {
  it("shows both panels by default", () => {
    renderQuickAdd();
    expect(screen.getByRole("heading", { name: "Add by URL" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Scan or enter UPC" })).toBeVisible();
  });

  it("honors the URL-only preference", () => {
    window.localStorage.setItem("piecekeeper-quick-add", "url");
    renderQuickAdd();
    expect(screen.getByRole("heading", { name: "Add by URL" })).toBeVisible();
    expect(
      screen.queryByRole("heading", { name: "Scan or enter UPC" }),
    ).toBeNull();
  });

  it("honors the scan-only preference", () => {
    window.localStorage.setItem("piecekeeper-quick-add", "scan");
    renderQuickAdd();
    expect(screen.queryByRole("heading", { name: "Add by URL" })).toBeNull();
    expect(screen.getByRole("heading", { name: "Scan or enter UPC" })).toBeVisible();
  });

  it("hands a fetched store page to the add form as router state", async () => {
    vi.mocked(lookupUrl).mockResolvedValue(foundLookup());
    const user = userEvent.setup();
    renderQuickAdd();

    await user.type(
      screen.getByLabelText("Store URL"),
      "https://www.puzzlewarehouse.com/p/bookshop/",
    );
    await user.click(screen.getByRole("button", { name: "Fetch details" }));

    await waitFor(() => expect(screen.getByTestId("probe")).toBeVisible());
    expect(probeState).toEqual({ prefill: foundLookup() });
  });

  it("shows a miss as a normal outcome with the manual path nearby", async () => {
    vi.mocked(lookupUrl).mockResolvedValue({
      url: "https://shop.example.com/x",
      domain: "shop.example.com",
      status: "not_found",
      reason: "blocked",
      title: null,
      brand: null,
      piece_count: null,
      artist: null,
      dimensions: null,
      image_url: null,
      barcode: null,
      catalog_match: null,
    });
    const user = userEvent.setup();
    renderQuickAdd();

    await user.type(screen.getByLabelText("Store URL"), "https://shop.example.com/x");
    await user.click(screen.getByRole("button", { name: "Fetch details" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      /blocked the request/i,
    );
    expect(screen.getByRole("link", { name: "Add manually" })).toBeVisible();
  });
});

describe("SettingsPage: Quick Add options", () => {
  it("persists the chosen panels", async () => {
    const user = userEvent.setup();
    render(
      <ThemeProvider>
        <AuthProvider>
          <MemoryRouter>
            <SettingsPage />
          </MemoryRouter>
        </AuthProvider>
      </ThemeProvider>,
    );

    await user.click(screen.getByRole("radio", { name: /add by url only/i }));
    expect(window.localStorage.getItem("piecekeeper-quick-add")).toBe("url");

    await user.click(screen.getByRole("radio", { name: /^both/i }));
    expect(window.localStorage.getItem("piecekeeper-quick-add")).toBe("both");
  });
});
