/** Offline add queue (build plan §12: "queued adds synced on reconnect").
 *
 * localStorage-backed: the queue holds tiny JSON bodies (one per pending
 * add), a volume where localStorage beats IndexedDB for simplicity and
 * testability. Adds that fail because the device is offline are enqueued
 * and flushed when the browser reports connectivity or the collection page
 * mounts.
 */

import { addItem, type ItemCreate } from "../api/collection";
import { ApiError } from "../api/client";

const QUEUE_KEY = "piecekeeper-add-queue";

export interface QueuedAdd {
  id: string;
  body: ItemCreate;
  queuedAt: number;
}

export interface FlushOutcome {
  synced: QueuedAdd[];
  /** Dropped because the server rejected them (bad data): retrying is futile. */
  rejected: QueuedAdd[];
  /** Left in the queue: the network is still unreachable. */
  pending: QueuedAdd[];
}

function read(): QueuedAdd[] {
  const raw = localStorage.getItem(QUEUE_KEY);
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw) as QueuedAdd[];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    localStorage.removeItem(QUEUE_KEY);
    return [];
  }
}

function write(queue: QueuedAdd[]): void {
  if (queue.length) localStorage.setItem(QUEUE_KEY, JSON.stringify(queue));
  else localStorage.removeItem(QUEUE_KEY);
}

export function getQueuedAdds(): QueuedAdd[] {
  return read();
}

export function enqueueAdd(body: ItemCreate): QueuedAdd {
  const queued: QueuedAdd = {
    id: `q-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    body,
    queuedAt: Date.now(),
  };
  write([...read(), queued]);
  return queued;
}

/** True when the failure is a network-level problem (fetch rejected),
 * not an HTTP error response. Offline queueing only applies to the former. */
export function isNetworkError(err: unknown): boolean {
  return !(err instanceof ApiError) && err instanceof Error;
}

export async function flushQueue(): Promise<FlushOutcome> {
  const queue = read();
  if (!queue.length) return { synced: [], rejected: [], pending: [] };

  const synced: QueuedAdd[] = [];
  const rejected: QueuedAdd[] = [];
  let networkDown = false;

  for (const queued of queue) {
    if (networkDown) break;
    try {
      await addItem(queued.body);
      synced.push(queued);
    } catch (err) {
      if (err instanceof ApiError) {
        rejected.push(queued); // server understood and refused: drop it
      } else {
        networkDown = true; // still offline: keep the rest for later
      }
    }
  }

  const done = new Set([...synced.map((q) => q.id), ...rejected.map((q) => q.id)]);
  const pending = queue.filter((q) => !done.has(q.id));
  write(pending);
  return { synced, rejected, pending };
}
