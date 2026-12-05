import type { components } from "./schema";
import { apiFetch, apiJson } from "./client";

export type PhotoOut = components["schemas"]["PhotoOut"];

export async function listPhotos(completionId: string): Promise<PhotoOut[]> {
  return apiJson<PhotoOut[]>(`/api/v1/completions/${completionId}/photos`);
}

/** Plan §13: cap photo size at upload by client-side resize to ~2048px.
 * Canvas re-encoding also drops EXIF client-side; the server strips again. */
export async function resizeImageFile(file: File, maxEdge = 2048): Promise<File> {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, maxEdge / Math.max(bitmap.width, bitmap.height));
  const width = Math.round(bitmap.width * scale);
  const height = Math.round(bitmap.height * scale);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) return file; // no canvas (exotic env): send the original
  ctx.drawImage(bitmap, 0, 0, width, height);
  bitmap.close();
  const blob = await new Promise<Blob | null>((resolve) =>
    canvas.toBlob(resolve, "image/jpeg", 0.9),
  );
  if (!blob) return file;
  return new File([blob], "photo.jpg", { type: "image/jpeg" });
}

export async function uploadPhoto(
  completionId: string,
  file: File,
): Promise<PhotoOut> {
  const prepared = await resizeImageFile(file);
  const form = new FormData();
  form.append("file", prepared);
  const response = await apiFetch(`/api/v1/completions/${completionId}/photos`, {
    method: "POST",
    body: form,
  });
  if (!response.ok) {
    let detail = "Could not upload the photo";
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body?.detail === "string") detail = body.detail;
    } catch {
      /* keep default */
    }
    throw new Error(detail);
  }
  return (await response.json()) as PhotoOut;
}
