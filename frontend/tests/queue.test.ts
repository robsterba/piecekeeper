import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../src/api/client";
import type { ItemCreate } from "../src/api/collection";

vi.mock("../src/api/collection", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../src/api/collection")>();
  return { ...actual, addItem: vi.fn() };
});

import { addItem } from "../src/api/collection";
import {
  enqueueAdd,
  flushQueue,
  getQueuedAdds,
  isNetworkError,
} from "../src/offline/queue";

const body: ItemCreate = {
  puzzle: { brand: "Ravensburger", title: "Blossom Bounty", piece_count: 1000 },
  status: "unopened",
  missing_pieces: 0,
  tags: [],
};

const mockedAddItem = vi.mocked(addItem);

beforeEach(() => {
  window.localStorage.clear();
  mockedAddItem.mockReset();
});

describe("offline add queue", () => {
  it("enqueues and lists pending adds", () => {
    const queued = enqueueAdd(body);
    expect(getQueuedAdds()).toHaveLength(1);
    expect(queued.body).toEqual(body);
  });

  it("flushes all pending adds when online again", async () => {
    mockedAddItem.mockResolvedValue({ id: "item-1" } as never);
    enqueueAdd(body);
    enqueueAdd(body);
    const outcome = await flushQueue();
    expect(outcome.synced).toHaveLength(2);
    expect(outcome.pending).toHaveLength(0);
    expect(mockedAddItem).toHaveBeenCalledTimes(2);
    expect(getQueuedAdds()).toHaveLength(0);
  });

  it("keeps the queue when the network is still down", async () => {
    mockedAddItem.mockRejectedValue(new TypeError("Failed to fetch"));
    const queued = enqueueAdd(body);
    const outcome = await flushQueue();
    expect(outcome.synced).toHaveLength(0);
    expect(outcome.pending.map((q) => q.id)).toEqual([queued.id]);
    expect(getQueuedAdds()).toHaveLength(1);
  });

  it("stops flushing after the first network failure (order preserved)", async () => {
    mockedAddItem.mockRejectedValue(new TypeError("Failed to fetch"));
    enqueueAdd(body);
    const second = enqueueAdd(body);
    const outcome = await flushQueue();
    expect(mockedAddItem).toHaveBeenCalledTimes(1);
    expect(outcome.pending.map((q) => q.id)).toEqual(
      getQueuedAdds().map((q) => q.id),
    );
    expect(outcome.pending).toHaveLength(2);
    expect(second).toBeDefined();
  });

  it("drops adds the server rejects (bad data must not retry forever)", async () => {
    mockedAddItem.mockRejectedValue(new ApiError(422, "Invalid"));
    enqueueAdd(body);
    const outcome = await flushQueue();
    expect(outcome.rejected).toHaveLength(1);
    expect(outcome.pending).toHaveLength(0);
    expect(getQueuedAdds()).toHaveLength(0);
  });

  it("treats corrupt storage as an empty queue", () => {
    window.localStorage.setItem("piecekeeper-add-queue", "{not json");
    expect(getQueuedAdds()).toEqual([]);
    enqueueAdd(body);
    expect(getQueuedAdds()).toHaveLength(1);
  });

  it("classifies network vs API errors", () => {
    expect(isNetworkError(new TypeError("Failed to fetch"))).toBe(true);
    expect(isNetworkError(new ApiError(500, "boom"))).toBe(false);
    expect(isNetworkError(new Error("anything else"))).toBe(true);
  });
});
