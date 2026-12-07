import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { VersionBadge } from "../src/components/VersionBadge";

function mockFetch(handler: (url: string) => Response | Promise<Response>) {
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL) =>
      handler(typeof input === "string" ? input : input.toString()),
    ),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("VersionBadge (spec §7.3)", () => {
  it("renders v{version} from GET /api/version", async () => {
    mockFetch((url) =>
      url === "/api/version"
        ? new Response(JSON.stringify({ version: "0.4.1" }), { status: 200 })
        : new Response("{}", { status: 404 }),
    );

    render(<VersionBadge />);

    await waitFor(() => {
      expect(screen.getByText("v0.4.1")).toBeVisible();
    });
  });

  it("hides the badge when the fetch fails rather than showing a placeholder", async () => {
    mockFetch(() => new Response("down", { status: 503 }));

    render(<VersionBadge />);

    await waitFor(() => {
      expect(screen.queryByText(/v/)).not.toBeInTheDocument();
    });
  });
});
