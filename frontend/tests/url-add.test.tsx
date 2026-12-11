import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../src/auth/AuthContext";
import { ThemeProvider } from "../src/theme/ThemeContext";
import { AddItemPage } from "../src/pages/AddItemPage";
import type { UrlLookupOut } from "../src/api/urlIngest";

vi.mock("../src/api/urlIngest", () => ({
  lookupUrl: vi.fn(),
}));

vi.mock("../src/api/collection", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/api/collection")>();
  return { ...actual, addItem: vi.fn() };
});

import { lookupUrl } from "../src/api/urlIngest";
import { addItem } from "../src/api/collection";

function foundLookup(overrides: Partial<UrlLookupOut> = {}): UrlLookupOut {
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
    ...overrides,
  };
}

function renderAdd() {
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={["/items/new"]}>
          <AddItemPage />
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  );
}

describe("AddItemPage: add by store URL", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(addItem).mockResolvedValue({
      id: "item-1",
    } as never);
  });

  it("opens prefilled when Quick Add hands a store page over as router state", async () => {
    render(
      <ThemeProvider>
        <AuthProvider>
          <MemoryRouter
            initialEntries={[
              { pathname: "/items/new", state: { prefill: foundLookup() } },
            ]}
          >
            <AddItemPage />
          </MemoryRouter>
        </AuthProvider>
      </ThemeProvider>,
    );

    // Nothing is retyped: the fetched details sit in the form already.
    expect(screen.getByLabelText(/^brand \*/i)).toHaveValue("Ravensburger");
    expect(screen.getByLabelText(/^title \*/i)).toHaveValue("The Bookshop");
    expect(screen.getByLabelText(/pieces \*/i)).toHaveValue(1000);
    expect(screen.getByLabelText(/^status/i)).toHaveValue("wishlist");
    const banner = screen.getByTestId("url-banner");
    expect(banner).toHaveTextContent(/details pulled from the store link/i);
    expect(lookupUrl).not.toHaveBeenCalled();
  });

  it("prefills the form from a store page and lands on wishlist", async () => {
    vi.mocked(lookupUrl).mockResolvedValue(foundLookup());
    const user = userEvent.setup();
    renderAdd();

    await user.type(
      screen.getByTestId("store-url"),
      "https://www.puzzlewarehouse.com/p/bookshop/",
    );
    await user.click(screen.getByTestId("fetch-url"));

    const banner = await screen.findByTestId("url-banner");
    expect(banner).toHaveTextContent(/details pulled from www.puzzlewarehouse.com/i);
    expect(screen.getByLabelText(/^brand \*/i)).toHaveValue("Ravensburger");
    expect(screen.getByLabelText(/^title \*/i)).toHaveValue("The Bookshop");
    expect(screen.getByLabelText(/^pieces \*/i)).toHaveValue(1000);
    expect(screen.getByLabelText(/^barcode/i)).toHaveValue("4005556123456");
    expect(screen.getByLabelText(/^artist/i)).toHaveValue("Aimee Stewart");
    expect(screen.getByLabelText(/^status/i)).toHaveValue("wishlist");

    await user.click(screen.getByRole("button", { name: /add to collection/i }));
    await waitFor(() => {
      expect(addItem).toHaveBeenCalledWith(
        expect.objectContaining({
          puzzle: expect.objectContaining({
            brand: "Ravensburger",
            title: "The Bookshop",
            piece_count: 1000,
            barcode: "4005556123456",
            image_url: "https://cdn.puzzlewarehouse.example/img/bookshop.jpg",
          }),
          status: "wishlist",
        }),
      );
    });
  });

  it("surfaces a catalog match instead of the raw store data", async () => {
    vi.mocked(lookupUrl).mockResolvedValue(
      foundLookup({
        title: "Bookshop",
        catalog_match: {
          id: "puzzle-7",
          barcode: "4005556123456",
          brand: "Ravensburger",
          title: "Bookshop",
          piece_count: 1000,
          artist: null,
          dimensions: null,
          image_url: null,
          source: "user",
          verified: false,
          verified_at: null,
          verified_by_user_id: null,
          workspace_id: null,
        },
      }),
    );
    const user = userEvent.setup();
    renderAdd();

    await user.type(screen.getByTestId("store-url"), "https://shop.example.com/p/1");
    await user.click(screen.getByTestId("fetch-url"));

    const banner = await screen.findByTestId("url-banner");
    expect(banner).toHaveTextContent(/matched a catalog entry: ravensburger — bookshop/i);
    expect(screen.getByLabelText(/^title \*/i)).toHaveValue("Bookshop");
  });

  it("treats a miss as normal and never blocks manual entry", async () => {
    vi.mocked(lookupUrl).mockResolvedValue({
      url: "https://www.amazon.com/dp/B0X",
      domain: "www.amazon.com",
      status: "not_found",
      reason: "blocked",
    } as UrlLookupOut);
    const user = userEvent.setup();
    renderAdd();

    await user.type(screen.getByTestId("store-url"), "https://www.amazon.com/dp/B0X");
    await user.click(screen.getByTestId("fetch-url"));

    const banner = await screen.findByTestId("url-banner");
    expect(banner).toHaveTextContent(/that store blocked the request/i);
    expect(screen.getByLabelText(/^brand \*/i)).toHaveValue("");
    // Manual entry is unaffected: the form still submits normally.
    await user.type(screen.getByLabelText(/^brand \*/i), "Ravensburger");
    await user.type(screen.getByLabelText(/^title \*/i), "Blossom Bounty");
    await user.type(screen.getByLabelText(/^pieces \*/i), "1000");
    await user.click(screen.getByRole("button", { name: /add to collection/i }));
    await waitFor(() => expect(addItem).toHaveBeenCalled());
  });

  it("fetches on Enter without submitting the add form", async () => {
    vi.mocked(lookupUrl).mockResolvedValue(foundLookup());
    const user = userEvent.setup();
    renderAdd();

    const urlInput = screen.getByTestId("store-url");
    await user.type(urlInput, "https://www.puzzlewarehouse.com/p/bookshop/");
    await user.keyboard("{Enter}");

    await waitFor(() => expect(lookupUrl).toHaveBeenCalledTimes(1));
    expect(addItem).not.toHaveBeenCalled(); // Enter never submits the add form
    expect(await screen.findByTestId("url-banner")).toBeTruthy();
  });

  it("shows the API error when the lookup call fails", async () => {
    vi.mocked(lookupUrl).mockRejectedValue(new Error("network down"));
    const user = userEvent.setup();
    renderAdd();

    await user.type(screen.getByTestId("store-url"), "https://shop.example.com/p");
    await user.click(screen.getByTestId("fetch-url"));

    const banner = await screen.findByTestId("url-banner");
    expect(banner).toHaveTextContent(/could not read that page/i);
  });
});
