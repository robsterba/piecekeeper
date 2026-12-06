import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../src/auth/AuthContext";
import { ThemeProvider } from "../src/theme/ThemeContext";
import { ActiveTimerCard } from "../src/components/ActiveTimerCard";
import { SpeedChart } from "../src/components/SpeedChart";
import { SpeedPage } from "../src/pages/SpeedPage";
import { TimerPage } from "../src/pages/TimerPage";
import type { CollectionItemOut } from "../src/api/collection";
import {
  formatClock,
  groupLabel,
  type SpeedStatsOut,
  type StoppedTimerOut,
  type TimerOut,
} from "../src/api/timers";

vi.mock("../src/api/timers", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/api/timers")>();
  return {
    ...actual,
    fetchActiveTimer: vi.fn(),
    startTimer: vi.fn(),
    pauseTimer: vi.fn(),
    resumeTimer: vi.fn(),
    stopTimer: vi.fn(),
    discardTimer: vi.fn(),
    fetchSpeedStats: vi.fn(),
  };
});

vi.mock("../src/api/collection", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/api/collection")>();
  return { ...actual, listItems: vi.fn() };
});

import { listItems } from "../src/api/collection";
import {
  fetchActiveTimer,
  fetchSpeedStats,
  pauseTimer,
  resumeTimer,
  startTimer,
  stopTimer,
} from "../src/api/timers";

function makeTimer(overrides: Partial<TimerOut> = {}): TimerOut {
  return {
    id: "timer-1",
    item_id: "item-1",
    item_title: "Blossom Bounty",
    piece_count: 1000,
    status: "running",
    active_seconds: 65,
    started_at: "2026-12-05T18:00:00Z",
    created_at: "2026-12-05T18:00:00Z",
    ...overrides,
  };
}

function makeItem(overrides: Partial<CollectionItemOut> = {}): CollectionItemOut {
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
    created_at: "2026-12-05T10:00:00Z",
    updated_at: "2026-12-05T10:00:00Z",
    tags: [],
    completions_count: 0,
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
    },
    ...overrides,
  };
}

function makeStopped(overrides: Partial<StoppedTimerOut["completion"]> = {}): StoppedTimerOut {
  return {
    completion: {
      id: "completion-1",
      item_id: "item-1",
      user_id: "user-1",
      finished_at: "2026-12-05",
      active_seconds: 1800,
      mode: "speed",
      group_size: 2,
      notes: null,
      created_at: "2026-12-05T19:00:00Z",
      piece_count: 1000,
      pieces_per_minute: 33.33,
      ...overrides,
    },
  };
}

function renderPage(page: React.ReactElement) {
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter>{page}</MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  );
}

beforeEach(() => {
  window.localStorage.clear();
  vi.restoreAllMocks();
});

describe("formatClock", () => {
  it("formats minutes and hours", () => {
    expect(formatClock(0)).toBe("0:00");
    expect(formatClock(65)).toBe("1:05");
    expect(formatClock(3725)).toBe("1:02:05");
    expect(formatClock(-5)).toBe("0:00");
  });
});

describe("groupLabel", () => {
  it("labels solo, pair, and team solves", () => {
    expect(groupLabel(1)).toBe("solo");
    expect(groupLabel(2)).toBe("pair");
    expect(groupLabel(3)).toBe("team");
    expect(groupLabel(6)).toBe("team");
  });
});

describe("ActiveTimerCard", () => {
  it("stays hidden when no timer is active", async () => {
    vi.mocked(fetchActiveTimer).mockResolvedValue(null);
    const { container } = renderPage(<ActiveTimerCard />);
    await waitFor(() => expect(fetchActiveTimer).toHaveBeenCalled());
    expect(container.querySelector('[data-testid="active-timer-card"]')).toBeNull();
  });

  it("shows the running clock and pauses from the home screen", async () => {
    vi.mocked(fetchActiveTimer).mockResolvedValue(makeTimer());
    vi.mocked(pauseTimer).mockResolvedValue(makeTimer({ status: "paused", active_seconds: 30 }));
    renderPage(<ActiveTimerCard />);

    await waitFor(() =>
      expect(screen.getByTestId("widget-clock").textContent).toBe("1:05"),
    );
    await userEvent.click(screen.getByRole("button", { name: "Pause" }));
    await waitFor(() => expect(pauseTimer).toHaveBeenCalledWith("timer-1"));
  });
});

describe("TimerPage", () => {
  it("offers timable puzzles and starts the chosen one", async () => {
    vi.mocked(fetchActiveTimer).mockResolvedValue(null);
    vi.mocked(listItems).mockImplementation(async (params?: { status?: string }) =>
      params?.status === "in_progress"
        ? { items: [], total: 0 }
        : { items: [makeItem()], total: 1 },
    );
    vi.mocked(startTimer).mockResolvedValue(makeTimer());
    renderPage(<TimerPage />);

    const pick = await screen.findByRole("button", { name: /Blossom Bounty/i });
    await userEvent.click(pick);
    await waitFor(() => expect(startTimer).toHaveBeenCalledWith("item-1"));
    expect(await screen.findByTestId("timer-active")).toBeTruthy();
    expect(screen.getByTestId("timer-clock").textContent).toBe("1:05");
  });

  it("pauses and resumes the active timer", async () => {
    vi.mocked(fetchActiveTimer).mockResolvedValue(makeTimer());
    vi.mocked(pauseTimer).mockResolvedValue(makeTimer({ status: "paused", active_seconds: 30 }));
    vi.mocked(resumeTimer).mockResolvedValue(makeTimer());
    renderPage(<TimerPage />);

    await userEvent.click(await screen.findByRole("button", { name: "Pause" }));
    await waitFor(() => expect(pauseTimer).toHaveBeenCalledWith("timer-1"));
    expect(await screen.findByTestId("timer-paused")).toBeTruthy();

    await userEvent.click(screen.getByRole("button", { name: "Resume" }));
    await waitFor(() => expect(resumeTimer).toHaveBeenCalledWith("timer-1"));
  });

  it("stops the timer and shows the logged speed solve", async () => {
    vi.mocked(fetchActiveTimer).mockResolvedValue(makeTimer());
    vi.mocked(stopTimer).mockResolvedValue(makeStopped());
    renderPage(<TimerPage />);

    await userEvent.click(await screen.findByRole("button", { name: "Finish" }));
    await userEvent.selectOptions(screen.getByLabelText(/Who solved it\?/), "2");
    await userEvent.click(screen.getByRole("button", { name: /Stop & log solve/i }));

    await waitFor(() =>
      expect(stopTimer).toHaveBeenCalledWith("timer-1", { group_size: 2, notes: undefined }),
    );
    expect(await screen.findByTestId("timer-done")).toBeTruthy();
    expect(screen.getByText(/33\.33 pieces\/min/)).toBeTruthy();
  });
});

describe("SpeedChart", () => {
  it("renders one point per speed completion", () => {
    const { container } = renderPage(
      <SpeedChart
        points={[
          {
            completion_id: "c1",
            title: "A",
            piece_count: 500,
            pieces_per_minute: 50,
            finished_at: "2026-12-01",
          },
          {
            completion_id: "c2",
            title: "B",
            piece_count: 2500,
            pieces_per_minute: 25,
            finished_at: "2026-12-02",
          },
        ]}
      />,
    );
    expect(container.querySelectorAll("circle.chart-point")).toHaveLength(2);
  });
});

describe("SpeedPage", () => {
  it("renders records, chart, and history", async () => {
    const stats: SpeedStatsOut = {
      records: [
        {
          label: "500-999",
          completion_id: "c1",
          title: "Fast One",
          piece_count: 500,
          active_seconds: 300,
          pieces_per_minute: 100.0,
          finished_at: "2026-12-01",
          group_size: 2,
        },
      ],
      points: [
        {
          completion_id: "c1",
          title: "Fast One",
          piece_count: 500,
          pieces_per_minute: 100.0,
          finished_at: "2026-12-01",
        },
      ],
      history: [
        {
          completion_id: "c1",
          title: "Fast One",
          piece_count: 500,
          active_seconds: 300,
          pieces_per_minute: 100.0,
          finished_at: "2026-12-01",
          group_size: 1,
          notes: "edge sorter",
          thumb_url: null,
        },
      ],
    };
    vi.mocked(fetchSpeedStats).mockResolvedValue(stats);
    renderPage(<SpeedPage />);

    expect(await screen.findAllByText("Fast One")).toHaveLength(2); // record + history
    expect(screen.getByText("100.0")).toBeTruthy();
    expect(screen.getByText("edge sorter")).toBeTruthy();
    expect(screen.getByText("solo")).toBeTruthy();
  });
});
