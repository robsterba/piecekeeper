import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../src/auth/AuthContext";
import { ThemeProvider } from "../src/theme/ThemeContext";
import { RegisterPage } from "../src/pages/RegisterPage";
import { ApiError } from "../src/api/client";

const registerMock = vi.hoisted(() => vi.fn());
vi.mock("../src/api/auth", () => ({
  login: vi.fn(),
  register: registerMock,
  logout: vi.fn(),
  fetchVersion: vi.fn(),
}));

async function renderAndSubmit(body: {
  email?: string;
  password?: string;
  invite?: string;
}) {
  const user = userEvent.setup();
  render(
    <ThemeProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={["/register"]}>
          <RegisterPage />
        </MemoryRouter>
      </AuthProvider>
    </ThemeProvider>,
  );
  if (body.email) await user.type(screen.getByLabelText(/email/i), body.email);
  if (body.password)
    await user.type(screen.getByLabelText(/^password/i), body.password);
  if (body.invite)
    await user.type(screen.getByLabelText(/invite token/i), body.invite);
  await user.click(screen.getByRole("button", { name: /register/i }));
  return screen.findByRole("alert");
}

beforeEach(() => {
  window.localStorage.clear();
  vi.restoreAllMocks();
});

describe("RegisterPage", () => {
  it("renders the invite token field as optional", () => {
    render(
      <ThemeProvider>
        <AuthProvider>
          <MemoryRouter initialEntries={["/register"]}>
            <RegisterPage />
          </MemoryRouter>
        </AuthProvider>
      </ThemeProvider>,
    );
    expect(screen.getByLabelText(/invite token/i)).toBeVisible();
    // Open registration is the default: the token only joins a family.
    expect(
      screen.getByText(/only needed to join a family/i),
    ).toBeVisible();
  });

  it("sends the invite token with the registration", async () => {
    registerMock.mockResolvedValue({ id: "u1", email: "new@example.com" });
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ id: "u1", email: "new@example.com" }), {
          status: 200,
        }),
      ),
    );

    await renderAndSubmit({
      email: "new@example.com",
      password: "longenough123",
      invite: "tok-123",
    });

    expect(registerMock).toHaveBeenCalledWith({
      email: "new@example.com",
      password: "longenough123",
      invite_token: "tok-123",
    });
    vi.unstubAllGlobals();
  });

  it("explains when an invite token is required", async () => {
    registerMock.mockRejectedValue(
      new ApiError(422, "REGISTRATION_INVITE_REQUIRED"),
    );

    const alert = await renderAndSubmit({
      email: "x@example.com",
      password: "longenough123",
    });

    expect(alert).toHaveTextContent("An invite token is required to register");
  });

  it("explains when the invite token is invalid", async () => {
    registerMock.mockRejectedValue(
      new ApiError(403, "REGISTRATION_INVITE_INVALID"),
    );

    const alert = await renderAndSubmit({
      email: "x@example.com",
      password: "longenough123",
      invite: "nope",
    });

    expect(alert).toHaveTextContent(
      "That invite token is invalid, expired, or already used",
    );
  });
});
