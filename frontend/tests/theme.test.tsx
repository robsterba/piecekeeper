import { act, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ThemeProvider, useTheme, type Theme } from "../src/theme/ThemeContext";

function Probe() {
  const { theme, darkVariant, toggleTheme, setDarkVariant } = useTheme();
  return (
    <div>
      <span data-testid="theme">{theme}</span>
      <span data-testid="variant">{darkVariant}</span>
      <button type="button" onClick={toggleTheme} data-testid="toggle">
        toggle
      </button>
      <button type="button" onClick={() => setDarkVariant("amoled")} data-testid="amoled">
        amoled
      </button>
    </div>
  );
}

function renderProbe() {
  return render(
    <ThemeProvider>
      <Probe />
    </ThemeProvider>,
  );
}

function setDomTheme(theme: Theme) {
  document.documentElement.dataset.theme = theme;
}

beforeEach(() => {
  window.localStorage.clear();
  vi.restoreAllMocks();
});

describe("theme system (style.md §10)", () => {
  it("uses the data-theme already resolved by the pre-paint script", () => {
    setDomTheme("dark");
    renderProbe();
    expect(screen.getByTestId("theme")).toHaveTextContent("dark");
  });

  it("toggle flips light -> preferred dark variant", () => {
    window.localStorage.setItem("piecekeeper-dark-variant", "amoled");
    setDomTheme("light");
    renderProbe();

    act(() => {
      screen.getByTestId("toggle").click();
    });

    expect(document.documentElement.dataset.theme).toBe("amoled");
    expect(window.localStorage.getItem("piecekeeper-theme")).toBe("amoled");
  });

  it("toggle flips dark -> light and never cycles dark <-> amoled", () => {
    setDomTheme("dark");
    renderProbe();

    act(() => {
      screen.getByTestId("toggle").click();
    });

    expect(document.documentElement.dataset.theme).toBe("light");
    expect(window.localStorage.getItem("piecekeeper-theme")).toBe("light");
  });

  it("changing the preferred variant applies immediately in dark mode", () => {
    setDomTheme("dark");
    renderProbe();

    act(() => {
      screen.getByTestId("amoled").click();
    });

    expect(document.documentElement.dataset.theme).toBe("amoled");
    expect(screen.getByTestId("theme")).toHaveTextContent("amoled");
    expect(window.localStorage.getItem("piecekeeper-dark-variant")).toBe("amoled");
  });

  it("changing the preferred variant does not leave light mode", () => {
    setDomTheme("light");
    renderProbe();

    act(() => {
      screen.getByTestId("amoled").click();
    });

    expect(document.documentElement.dataset.theme).toBe("light");
    expect(screen.getByTestId("theme")).toHaveTextContent("light");
  });

  it("toggle from amoled goes to light, not to dark", () => {
    setDomTheme("amoled");
    renderProbe();

    act(() => {
      screen.getByTestId("toggle").click();
    });

    expect(document.documentElement.dataset.theme).toBe("light");
  });
});
