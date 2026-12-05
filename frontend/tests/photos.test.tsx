import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../src/auth/AuthContext";
import { ThemeProvider } from "../src/theme/ThemeContext";
import { AddItemPage } from "../src/pages/AddItemPage";
import { CompletionPhotos } from "../src/components/CompletionPhotos";
import { getQueuedAdds } from "../src/offline/queue";
import type { PhotoOut } from "../src/api/photos";

vi.mock("../src/api/collection", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/api/collection")>();
  return { ...actual, addItem: vi.fn() };
});

vi.mock("../src/api/photos", () => ({
  listPhotos: vi.fn(),
  uploadPhoto: vi.fn(),
}));

import { addItem } from "../src/api/collection";
import { listPhotos, uploadPhoto } from "../src/api/photos";

function makePhoto(overrides: Partial<PhotoOut> = {}): PhotoOut {
  return {
    id: "photo-1",
    completion_id: "completion-1",
    width: 1600,
    height: 900,
    created_at: "2025-12-27T10:00:00Z",
    url: "/api/v1/media/photos/photo-1?variant=original&exp=1&sig=x",
    web_url: "/api/v1/media/photos/photo-1?variant=web&exp=1&sig=x",
    thumb_url: "/api/v1/media/photos/photo-1?variant=thumb&exp=1&sig=x",
    ...overrides,
  };
}

function renderWithRouter(ui: React.ReactElement, initialEntry: string) {
  let location = { pathname: "", search: "" };
  function Probe() {
    location = useLocation();
    return null;
  }
  const view = render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={[initialEntry]}>
          <Probe />
          {ui}
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  );
  return { view, getLocation: () => location };
}

beforeEach(() => {
  window.localStorage.clear();
  vi.mocked(addItem).mockReset();
  vi.mocked(listPhotos).mockReset();
  vi.mocked(uploadPhoto).mockReset();
});

describe("AddItemPage scan integration", () => {
  it("prefills the barcode from the scan flow query param", async () => {
    renderWithRouter(<AddItemPage />, "/items/new?barcode=4001234567890");
    const barcode = await screen.findByLabelText(/Barcode/);
    expect(barcode).toHaveValue("4001234567890");
  });

  it("queues the add and navigates home when offline", async () => {
    vi.mocked(addItem).mockRejectedValue(new TypeError("Failed to fetch"));
    const { getLocation } = renderWithRouter(
      <AddItemPage />,
      "/items/new?barcode=411",
    );

    await userEvent.type(await screen.findByLabelText(/Brand \*/), "Cobble Hill");
    await userEvent.type(screen.getByLabelText(/Title \*/), "Harbor Morning");
    await userEvent.type(screen.getByLabelText(/Pieces \*/), "750");
    await userEvent.click(screen.getByRole("button", { name: /Save|Add/ }));

    await waitFor(() => {
      expect(getQueuedAdds()).toHaveLength(1);
      expect(getLocation().search).toContain("queued=added");
    });
    expect(getQueuedAdds()[0].body.puzzle?.barcode).toBe("411");
  });
});

describe("CompletionPhotos gallery", () => {
  it("renders thumbnails that open the web variant", async () => {
    vi.mocked(listPhotos).mockResolvedValue([
      makePhoto(),
      makePhoto({ id: "photo-2", thumb_url: "/t2", web_url: "/w2" }),
    ]);
    renderWithRouter(<CompletionPhotos completionId="completion-1" />, "/");

    const thumbs = await screen.findAllByRole("img", { name: "Completion photo" });
    expect(thumbs).toHaveLength(2);
    const links = screen.getAllByTitle(/open full size/);
    expect(links[1]).toHaveAttribute("href", "/w2");
  });

  it("uploads a picked photo and refreshes the gallery", async () => {
    vi.mocked(listPhotos)
      .mockResolvedValueOnce([])
      .mockResolvedValueOnce([makePhoto()]);
    const mockedUpload = vi.mocked(uploadPhoto).mockResolvedValue(makePhoto());
    renderWithRouter(<CompletionPhotos completionId="completion-1" />, "/");

    const input = await screen.findByLabelText("Add photo");
    const file = new File(["pretend-bytes"], "finished.png", { type: "image/png" });
    await userEvent.upload(input as HTMLInputElement, file);

    await waitFor(() => expect(mockedUpload).toHaveBeenCalled());
    await screen.findAllByRole("img", { name: "Completion photo" });
    expect(mockedUpload.mock.calls[0][0]).toBe("completion-1");
  });

  it("shows an error when the upload fails", async () => {
    vi.mocked(listPhotos).mockResolvedValue([]);
    vi.mocked(uploadPhoto).mockRejectedValue(new Error("Photo too large"));
    renderWithRouter(<CompletionPhotos completionId="completion-1" />, "/");

    const input = await screen.findByLabelText("Add photo");
    await userEvent.upload(input as HTMLInputElement, new File(["x"], "p.png", { type: "image/png" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Photo too large");
  });
});
