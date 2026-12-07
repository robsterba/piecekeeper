import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../src/auth/AuthContext";
import { ThemeProvider } from "../src/theme/ThemeContext";
import App from "../src/App";

function renderApp(at = "/") {
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={[at]}>
          <App />
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  );
}

beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.dataset.theme = "light";
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("app shell (spec §7)", () => {
  it("renders the header with the app title and theme toggle", async () => {
    renderApp("/login");

    expect(screen.getByText("PieceKeeper")).toBeVisible();
    expect(screen.getByTestId("theme-toggle")).toBeVisible();
  });

  it("renders the version badge next to the title in header-left", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) =>
        input.toString() === "/api/version"
          ? new Response(JSON.stringify({ version: "0.5.0" }), { status: 200 })
          : new Response("{}", { status: 404 }),
      ),
    );

    renderApp("/login");

    const badge = await screen.findByText("v0.5.0");
    const headerLeft = badge.closest(".header-left");
    expect(headerLeft).not.toBeNull();
    const title = headerLeft?.querySelector(".app-title");
    expect(title).not.toBeNull();
    // v0.4.1: the brand logo sits in the title link; empty alt keeps the
    // link's accessible name as the wordmark text.
    const logo = title?.querySelector("img.app-logo");
    expect(logo).toHaveAttribute("src", "/logo.jpeg");
    expect(logo).toHaveAttribute("alt", "");
    expect(screen.getByRole("link", { name: "PieceKeeper" })).toHaveAttribute(
      "href",
      "/",
    );
  });

  it("redirects unauthenticated users from / to the login page", async () => {
    renderApp("/");

    await waitFor(() => {
      expect(screen.getByRole("heading", { name: /log in/i })).toBeVisible();
    });
  });

  it("renders all three themes: light, dark, and amoled", async () => {
    for (const theme of ["light", "dark", "amoled"] as const) {
      document.documentElement.dataset.theme = theme;
      const { unmount } = renderApp("/login");

      expect(document.documentElement.dataset.theme).toBe(theme);
      expect(screen.getByText("PieceKeeper")).toBeVisible();
      unmount();
    }
  });
});
