import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../src/auth/AuthContext";
import { ThemeProvider } from "../src/theme/ThemeContext";
import { LoginPage } from "../src/pages/LoginPage";
import { ApiError } from "../src/api/client";

const loginMock = vi.hoisted(() => vi.fn());
vi.mock("../src/api/auth", () => ({
  login: loginMock,
  register: vi.fn(),
  logout: vi.fn(),
  fetchVersion: vi.fn(),
}));

function renderLogin() {
  return render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={["/login"]}>
          <LoginPage />
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  );
}

beforeEach(() => {
  window.localStorage.clear();
  vi.restoreAllMocks();
});

describe("LoginPage", () => {
  it("renders the form with email and password fields", () => {
    renderLogin();
    expect(screen.getByLabelText(/email/i)).toBeVisible();
    expect(screen.getByLabelText(/password/i)).toBeVisible();
    expect(screen.getByRole("button", { name: /log in/i })).toBeEnabled();
  });

  it("submits credentials through the auth context", async () => {
    loginMock.mockResolvedValue({
      access_token: "a",
      refresh_token: "r",
    });
    window.fetch = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: "u1", email: "rob@example.com" }), { status: 200 }),
    );

    const user = userEvent.setup();
    renderLogin();

    await user.type(screen.getByLabelText(/email/i), "rob@example.com");
    await user.type(screen.getByLabelText(/password/i), "hunter2hunter2");
    await user.click(screen.getByRole("button", { name: /log in/i }));

    await waitFor(() => {
      expect(loginMock).toHaveBeenCalledWith({
        email: "rob@example.com",
        password: "hunter2hunter2",
      });
    });
  });

  it("shows a friendly error on 401", async () => {
    loginMock.mockRejectedValue(new ApiError(401, "Invalid email or password"));

    const user = userEvent.setup();
    renderLogin();

    await user.type(screen.getByLabelText(/email/i), "rob@example.com");
    await user.type(screen.getByLabelText(/password/i), "wrong-password");
    await user.click(screen.getByRole("button", { name: /log in/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Invalid email or password",
    );
  });
});
