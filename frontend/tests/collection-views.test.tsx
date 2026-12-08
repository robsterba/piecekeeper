import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../src/auth/AuthContext";
import { ThemeProvider } from "../src/theme/ThemeContext";
import { ItemCard } from "../src/components/ItemCard";
import { CollectionPage } from "../src/pages/CollectionPage";
import type { CollectionItemOut } from "../src/api/collection";

vi.mock("../src/api/collection", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/api/collection")>();
  return {
    ...actual,
    listItems: vi.fn(),
  };
});

import { listItems } from "../src/api/collection";

function makeItem(
  overrides: Partial<CollectionItemOut> = {},
  puzzle: Partial<CollectionItemOut["puzzle"]> = {},
): CollectionItemOut {
  return {
    id: "item-1",
    workspace_id: "ws-1",
    status: "unopened",
    storage_location: null,
    missing_pieces: 0,
    difficulty_rating: null,
    borrower: null,
    lent_out_at: null,
    notes: null,
    created_at: "2025-12-01T10:00:00Z",
    updated_at: "2025-12-01T10:00:00Z",
    tags: [],
    completions_count: 0,
    household: [],
    puzzle: {
      id: "puzzle-1",
      barcode: null,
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
      workspace_id: null,
      ...puzzle,
    },
    ...overrides,
  };
}

function renderPage() {
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter>
          <CollectionPage />
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  );
}

beforeEach(() => {
  window.localStorage.clear();
  vi.mocked(listItems).mockReset();
});

describe("ItemCard views", () => {
  it("grid variant leads with the box image", () => {
    render(
      <AuthProvider>
        <MemoryRouter>
        <ItemCard
          item={makeItem({}, { image_url: "https://example.com/box.jpg" })}
          variant="grid"
        />
      </MemoryRouter>
      </AuthProvider>,
    );
    const img = screen.getByRole("img");
    expect(img).toHaveAttribute("src", "https://example.com/box.jpg");
    expect(img).toHaveAttribute("alt", "Ravensburger Blossom Bounty");
    expect(screen.getByText("Blossom Bounty")).toBeVisible();
  });

  it("grid variant shows a placeholder when the entry has no image", () => {
    render(
      <AuthProvider>
        <MemoryRouter>
        <ItemCard item={makeItem()} variant="grid" />
      </MemoryRouter>
      </AuthProvider>,
    );
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByText("No image")).toBeVisible();
  });

  it("falls back to the placeholder when the image URL fails to load", () => {
    render(
      <AuthProvider>
        <MemoryRouter>
        <ItemCard
          item={makeItem({}, { image_url: "https://example.com/missing.jpg" })}
          variant="grid"
        />
      </MemoryRouter>
      </AuthProvider>,
    );
    fireEvent.error(screen.getByRole("img"));
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByText("No image")).toBeVisible();
  });

  it("list variant stays compact with no image", () => {
    render(
      <AuthProvider>
        <MemoryRouter>
        <ItemCard
          item={makeItem({}, { image_url: "https://example.com/box.jpg" })}
        />
      </MemoryRouter>
      </AuthProvider>,
    );
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByText("Blossom Bounty")).toBeVisible();
  });
});

describe("CollectionPage view toggle", () => {
  it("defaults to the grid view and switches to list on demand", async () => {
    const user = userEvent.setup();
    vi.mocked(listItems).mockResolvedValue({
      items: [makeItem({}, { image_url: "https://example.com/box.jpg" })],
      total: 1,
    });
    renderPage();

    expect(await screen.findByRole("img")).toBeVisible();
    const listButton = screen.getByRole("button", { name: "List" });
    expect(listButton).toHaveAttribute("aria-pressed", "false");

    await user.click(listButton);
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByRole("button", { name: "List" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(window.localStorage.getItem("piecekeeper-collection-view")).toBe("list");

    await user.click(screen.getByRole("button", { name: "Grid" }));
    expect(screen.getByRole("img")).toBeVisible();
    expect(window.localStorage.getItem("piecekeeper-collection-view")).toBe("grid");
  });

  it("opens in the list view when that was the last choice", async () => {
    window.localStorage.setItem("piecekeeper-collection-view", "list");
    vi.mocked(listItems).mockImplementation(async (params) =>
      params && params.status === "lent_out"
        ? { items: [], total: 0 } // the loans summary has its own query
        : {
            items: [makeItem({}, { image_url: "https://example.com/box.jpg" })],
            total: 1,
          },
    );
    renderPage();

    await screen.findByText("Blossom Bounty");
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByRole("button", { name: "List" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });
});
