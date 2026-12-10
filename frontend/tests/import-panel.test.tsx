import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../src/auth/AuthContext";
import { ThemeProvider } from "../src/theme/ThemeContext";
import { ImportPanel } from "../src/components/ImportPanel";
import { CollectionPage } from "../src/pages/CollectionPage";
import { SettingsPage } from "../src/pages/SettingsPage";
import { ApiError } from "../src/api/client";
import type { ImportReportOut } from "../src/api/collection";

vi.mock("../src/api/workspaces", () => ({
  listWorkspaces: vi.fn(),
  createWorkspace: vi.fn(),
  leaveWorkspace: vi.fn(),
  updateMyMembership: vi.fn(),
  createWorkspaceInvite: vi.fn(),
  listMembers: vi.fn(),
}));

vi.mock("../src/api/collection", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/api/collection")>();
  return {
    ...actual,
    importCollectionCsv: vi.fn(),
    listItems: vi.fn(),
    downloadExport: vi.fn(),
  };
});

import { importCollectionCsv, listItems } from "../src/api/collection";
import { listWorkspaces } from "../src/api/workspaces";

function renderPanel(onImported = () => undefined) {
  return render(
    <ThemeProvider>
      <ImportPanel onImported={onImported} />
    </ThemeProvider>,
  );
}

function pickFile(name = "collection.csv") {
  const input = document.querySelector('input[type="file"]');
  expect(input).not.toBeNull();
  fireEvent.change(input as HTMLInputElement, {
    target: { files: [new File(["brand,title"], name, { type: "text/csv" })] },
  });
}

beforeEach(() => {
  window.localStorage.clear();
  vi.mocked(importCollectionCsv).mockReset();
  vi.mocked(listItems).mockReset();
  vi.mocked(listWorkspaces).mockReset();
});

describe("ImportPanel", () => {
  it("reports imported rows and notifies the caller", async () => {
    vi.mocked(importCollectionCsv).mockResolvedValue({
      imported: 2,
      failed: 0,
      errors: [],
    } as ImportReportOut);
    const onImported = vi.fn();
    renderPanel(onImported);

    pickFile();

    expect(await screen.findByText(/Imported 2 items/)).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(onImported).toHaveBeenCalledTimes(1);
  });

  it("lists row failures alongside the success count", async () => {
    vi.mocked(importCollectionCsv).mockResolvedValue({
      imported: 1,
      failed: 2,
      errors: [
        { row: 2, reason: "piece_count must be a positive number (got 'many')" },
        { row: 4, reason: "borrower is required when status is lent_out" },
      ],
    } as ImportReportOut);
    renderPanel();

    pickFile();

    expect(await screen.findByText(/Imported 1 item, 2 rows failed/)).toBeVisible();
    expect(screen.getByText(/Row 2: piece_count/)).toBeVisible();
    expect(screen.getByText(/Row 4: borrower/)).toBeVisible();
  });

  it("shows the API error for file-level problems", async () => {
    vi.mocked(importCollectionCsv).mockRejectedValue(
      new ApiError(422, "Missing required column(s): piece_count"),
    );
    renderPanel();

    pickFile();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Missing required column(s): piece_count",
    );
  });
});

describe("Settings: collection data (v0.9.0)", () => {
  it("shows the import panel and export button on Settings", async () => {
    vi.mocked(listWorkspaces).mockResolvedValue([]);
    render(
      <ThemeProvider>
        <AuthProvider>
          <MemoryRouter>
            <SettingsPage />
          </MemoryRouter>
        </AuthProvider>
      </ThemeProvider>,
    );

    expect(await screen.findByRole("heading", { name: "Import CSV" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Export CSV" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Choose CSV file" })).toBeVisible();
  });

  it("keeps the CSV tools off the collection screen", async () => {
    vi.mocked(listItems).mockResolvedValue({ items: [], total: 0 });
    render(
      <ThemeProvider>
        <AuthProvider>
          <MemoryRouter>
            <CollectionPage />
          </MemoryRouter>
        </AuthProvider>
      </ThemeProvider>,
    );

    await screen.findByRole("heading", { name: "Collection" });
    expect(screen.queryByRole("button", { name: "Import CSV" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Export CSV" })).toBeNull();
  });
});
