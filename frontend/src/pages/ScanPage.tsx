import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { ApiError } from "../api/client";
import { lookupBarcode, type LookupOut } from "../api/catalog";
import { addItem } from "../api/collection";
import {
  barcodeDetectorSupported,
  openBarcodeScanner,
  type BarcodeScanner,
} from "../scanner/barcode";

type ScanState = "starting" | "scanning" | "lookup" | "camera-error";

/** Scan a barcode (plan §6): camera first, manual entry as the always-present
 * fallback. A miss is a normal outcome — the fast manual path keeps the
 * "add in under 30 seconds" promise (§13: "not found" is normal). */
export function ScanPage() {
  const navigate = useNavigate();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const scannerRef = useRef<BarcodeScanner | null>(null);
  const [state, setState] = useState<ScanState>("starting");
  const [manual, setManual] = useState("");
  const [result, setResult] = useState<LookupOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  const stopCamera = useCallback(() => {
    scannerRef.current?.stop();
    scannerRef.current = null;
  }, []);

  const onBarcode = useCallback(
    async (barcode: string) => {
      stopCamera();
      setState("lookup");
      setError(null);
      try {
        setResult(await lookupBarcode(barcode));
      } catch (err) {
        setError(err instanceof ApiError ? err.detail : "Lookup failed — try again");
        setResult(null);
      }
    },
    [stopCamera],
  );

  useEffect(() => {
    let cancelled = false;
    const video = videoRef.current;
    if (!video) return;

    (async () => {
      try {
        const scanner = await openBarcodeScanner(video);
        if (cancelled) {
          scanner.stop();
          return;
        }
        scannerRef.current = scanner;
        await scanner.start(onBarcode);
        if (!cancelled) setState("scanning");
      } catch {
        if (!cancelled) setState("camera-error");
      }
    })();

    return () => {
      cancelled = true;
      scannerRef.current?.stop();
      scannerRef.current = null;
    };
  }, [onBarcode]);

  async function onManualLookup(event: React.FormEvent) {
    event.preventDefault();
    const barcode = manual.trim();
    if (!barcode) return;
    await onBarcode(barcode);
  }

  async function addToCollection() {
    if (!result?.puzzle) return;
    setAdding(true);
    setError(null);
    try {
      const item = await addItem({
        puzzle_id: result.puzzle.id,
        status: "unopened",
        missing_pieces: 0,
        tags: [],
      });
      navigate(`/items/${item.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not add the puzzle");
      setAdding(false);
    }
  }

  function rescan() {
    setResult(null);
    setError(null);
    setManual("");
    setState("starting");
  }

  const barcode = result?.puzzle?.barcode ?? (result ? manual.trim() : null);

  return (
    <div className="page page-narrow">
      <div className="page-head">
        <h1>Scan barcode</h1>
      </div>

      <div className="card form-stack scan-card">
        {result ? null : (
          <>
            <div className="scan-video-wrap" data-scan-state={state}>
              <video ref={videoRef} playsInline muted className="scan-video" />
              {state === "starting" ? <p className="scan-hint">Starting camera…</p> : null}
              {state === "scanning" ? (
                <p className="scan-hint">Point at the puzzle box barcode…</p>
              ) : null}
              {state === "lookup" ? <p className="scan-hint">Looking up…</p> : null}
              {state === "camera-error" ? (
                <p className="scan-hint">
                  Camera unavailable. Type the barcode digits below instead.
                </p>
              ) : null}
            </div>
            <p className="muted scan-support">
              {barcodeDetectorSupported()
                ? "Using the device barcode detector."
                : "Using the ZXing fallback scanner."}
            </p>
          </>
        )}

        {result ? (
          result.status === "found" && result.puzzle ? (
            <div className="scan-result">
              <h2>Found a match</h2>
              <p className="scan-match-title">
                <strong>{result.puzzle.brand}</strong> — {result.puzzle.title}
              </p>
              <p className="muted">
                {result.puzzle.piece_count} pieces
                {result.puzzle.artist ? ` · ${result.puzzle.artist}` : ""}
                {result.source === "catalog"
                  ? " · verified catalog entry"
                  : " · community entry — check the details"}
              </p>
              <div className="form-row">
                <button
                  type="button"
                  className="btn"
                  onClick={() => void addToCollection()}
                  disabled={adding}
                >
                  {adding ? "Adding…" : "Add to collection"}
                </button>
                <button type="button" className="btn btn-secondary" onClick={rescan}>
                  Scan again
                </button>
              </div>
              <p className="muted">
                Not this puzzle?{" "}
                <Link to={`/items/new?barcode=${encodeURIComponent(barcode ?? "")}`}>
                  Add it manually
                </Link>
              </p>
            </div>
          ) : (
            <div className="scan-result">
              <h2>No match yet</h2>
              <p>
                That is normal for puzzles — most barcodes are not in any
                product database yet. Add it manually and the scan will
                match next time.
              </p>
              <div className="form-row">
                <Link
                  to={`/items/new?barcode=${encodeURIComponent(barcode ?? "")}`}
                  className="btn"
                >
                  Add manually with this barcode
                </Link>
                <button type="button" className="btn btn-secondary" onClick={rescan}>
                  Scan something else
                </button>
              </div>
            </div>
          )
        ) : null}

        {error ? (
          <p className="form-error" role="alert">
            {error}
          </p>
        ) : null}

        {result ? null : (
          <form className="scan-manual" onSubmit={(e) => void onManualLookup(e)}>
            <label>
              Or type the barcode
              <div className="form-row">
                <input
                  value={manual}
                  onChange={(e) => setManual(e.target.value)}
                  inputMode="numeric"
                  placeholder="e.g. 4005556123456"
                  data-testid="manual-barcode"
                />
                <button type="submit" className="btn" disabled={state === "lookup"}>
                  Look up
                </button>
              </div>
            </label>
            <p className="muted">
              No scanner handy?{" "}
              <Link to="/items/new" className="btn btn-secondary btn-small">
                Add a puzzle manually
              </Link>
            </p>
          </form>
        )}
      </div>
    </div>
  );
}
