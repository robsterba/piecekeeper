import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../src/auth/AuthContext";
import { ThemeProvider } from "../src/theme/ThemeContext";
import { FeedbackDialog } from "../src/components/FeedbackDialog";
import { SettingsPage } from "../src/pages/SettingsPage";
import { ApiError } from "../src/api/client";
import type { FeedbackEntry } from "../src/api/feedback";

vi.mock("../src/api/feedback", () => ({
  submitFeedback: vi.fn(),
  listFeedback: vi.fn(),
  deleteFeedback: vi.fn(),
}));

vi.mock("../src/api/catalog", () => ({
  listFlags: vi.fn().mockResolvedValue([]),
  listDuplicates: vi.fn().mockResolvedValue([]),
  resolveFlag: vi.fn(),
  dismissFlag: vi.fn(),
  mergePuzzle: vi.fn(),
  searchPuzzles: vi.fn().mockResolvedValue([]),
}));

vi.mock("../src/api/workspaces", () => ({
  listWorkspaces: vi.fn().mockResolvedValue([]),
  createWorkspace: vi.fn(),
  listMembers: vi.fn(),
  listSharedWorkspaces: vi.fn(),
  createWorkspaceInvite: vi.fn(),
  acceptInvite: vi.fn(),
  updateMyMembership: vi.fn(),
  leaveWorkspace: vi.fn(),
}));

vi.mock("../src/api/collection", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/api/collection")>();
  return { ...actual, addItem: vi.fn(), downloadExport: vi.fn() };
});

import { deleteFeedback, listFeedback, submitFeedback } from "../src/api/feedback";

function renderDialog() {
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter>
          <FeedbackDialog />
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  );
}

/** Superuser session for the Settings review section. */
vi.mock("../src/auth/AuthContext", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/auth/AuthContext")>();
  return {
    ...actual,
    useAuth: vi.fn().mockReturnValue({
      user: {
        id: "admin-1",
        email: "admin@example.com",
        is_superuser: true,
        is_active: true,
        is_verified: true,
        created_at: "2026-01-01T00:00:00Z",
        display_name: "Admin",
      },
      ready: true,
    }),
  };
});

const entry = (overrides: Partial<FeedbackEntry> = {}): FeedbackEntry => ({
  id: "fb-1",
  kind: "idea",
  message: "A calendar view of completions would be lovely",
  created_at: "2026-12-12T10:00:00Z",
  user: { email: "sam@example.com", display_name: "Sam" },
  ...overrides,
});

beforeEach(() => {
  vi.clearAllMocks();
});

describe("FeedbackDialog", () => {
  it("sends the kind and message, then thanks the puzzler", async () => {
    vi.mocked(submitFeedback).mockResolvedValue(entry());
    const user = userEvent.setup();
    renderDialog();

    await user.click(screen.getByRole("button", { name: "Feedback" }));
    await user.selectOptions(
      screen.getByLabelText("What is this about?"),
      "question",
    );
    await user.type(screen.getByLabelText("Tell us more"), "Is there a dark mode?");
    await user.click(screen.getByRole("button", { name: "Send" }));

    await waitFor(() =>
      expect(submitFeedback).toHaveBeenCalledWith({
        kind: "question",
        message: "Is there a dark mode?",
      }),
    );
    expect(await screen.findByText("Thank you!")).toBeVisible();
  });

  it("surfaces errors without losing the draft", async () => {
    vi.mocked(submitFeedback).mockRejectedValue(
      new ApiError(500, "Internal error"),
    );
    const user = userEvent.setup();
    renderDialog();

    await user.click(screen.getByRole("button", { name: "Feedback" }));
    await user.type(screen.getByLabelText("Tell us more"), "It broke");
    await user.click(screen.getByRole("button", { name: "Send" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/internal error/i);
    expect(screen.getByLabelText("Tell us more")).toHaveValue("It broke");
  });
});

describe("SettingsPage: feedback review (superuser)", () => {
  it("lists submissions with their author and removes them", async () => {
    vi.mocked(listFeedback).mockResolvedValue([
      entry(),
      entry({ id: "fb-2", kind: "bug", message: "Timer drifts on iOS", user: { email: "rob@example.com", display_name: null } }),
    ]);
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

    expect(
      await screen.findByText("A calendar view of completions would be lovely"),
    ).toBeVisible();
    expect(screen.getByText("Timer drifts on iOS")).toBeVisible();
    // Author shown, email when there is no display name.
    expect(screen.getByText("Sam")).toBeVisible();
    expect(screen.getByText("rob@example.com")).toBeVisible();

    await user.click(screen.getAllByRole("button", { name: "Remove" })[0]);
    await waitFor(() => expect(deleteFeedback).toHaveBeenCalledWith("fb-1"));
    expect(
      screen.queryByText("A calendar view of completions would be lovely"),
    ).toBeNull();
  });

  it("shows the empty state when nothing has arrived yet", async () => {
    vi.mocked(listFeedback).mockResolvedValue([]);
    render(
      <ThemeProvider>
        <AuthProvider>
          <MemoryRouter>
            <SettingsPage />
          </MemoryRouter>
        </AuthProvider>
      </ThemeProvider>,
    );
    expect(await screen.findByText("No feedback yet.")).toBeVisible();
  });
});
