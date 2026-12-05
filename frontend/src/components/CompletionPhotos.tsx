import { useEffect, useRef, useState } from "react";

import { listPhotos, uploadPhoto, type PhotoOut } from "../api/photos";

/** Photo gallery for one completion (build plan §8): thumbnails grid, an
 * upload affordance, and links to the web-sized variant. Client-side resize
 * (plan §13) keeps self-host volumes small; the server re-checks anyway. */
export function CompletionPhotos({ completionId }: { completionId: string }) {
  const [photos, setPhotos] = useState<PhotoOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    listPhotos(completionId)
      .then((found) => {
        if (!cancelled) setPhotos(found);
      })
      .catch(() => {
        if (!cancelled) setError("Could not load photos");
      });
    return () => {
      cancelled = true;
    };
  }, [completionId]);

  async function onPick(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      await uploadPhoto(completionId, file);
      setPhotos(await listPhotos(completionId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not upload the photo");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  return (
    <div className="completion-photos">
      {error ? (
        <p className="form-error" role="alert">
          {error}
        </p>
      ) : null}
      <div className="photo-strip">
        {(photos ?? []).map((photo) => (
          <a
            key={photo.id}
            href={photo.web_url}
            target="_blank"
            rel="noreferrer"
            className="photo-thumb"
            title={`${photo.width} x ${photo.height} — open full size`}
          >
            <img src={photo.thumb_url} alt="Completion photo" loading="lazy" />
          </a>
        ))}
        <label
          className={`btn btn-secondary btn-small photo-add ${uploading ? "is-disabled" : ""}`}
        >
          {uploading ? "Uploading…" : "Add photo"}
          <input
            ref={fileRef}
            type="file"
            accept="image/*"
            capture="environment"
            hidden
            disabled={uploading}
            onChange={(e) => void onPick(e)}
          />
        </label>
      </div>
    </div>
  );
}
