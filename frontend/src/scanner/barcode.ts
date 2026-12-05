/** Camera barcode scanning (build plan §6 step 1): native BarcodeDetector
 * where available, @zxing/browser fallback elsewhere (plan names ZXing).
 * The decode step is deliberately isolated so tests can mock it; the page
 * also offers manual barcode entry as the always-available fallback.
 */

export interface BarcodeScanner {
  /** Start the camera; resolves once the video stream is live. */
  start(onBarcode: (barcode: string) => void): Promise<void>;
  /** Stop decoding and release the camera. */
  stop(): void;
}

export class CameraUnavailable extends Error {
  constructor() {
    super("Camera unavailable or permission denied");
  }
}

// Minimal structural type: TS lib.dom does not ship BarcodeDetector yet.
interface DetectedBarcode {
  rawValue: string;
}
interface DetectorLike {
  detect(source: HTMLVideoElement): Promise<DetectedBarcode[]>;
}
type DetectorCtor = new (options?: { formats?: string[] }) => DetectorLike;

export function barcodeDetectorSupported(): boolean {
  return "BarcodeDetector" in globalThis;
}

function decodeFormats(): string[] {
  // Puzzle boxes ship EAN/UPC barcodes; Code 128 covers everything else.
  return ["ean_13", "ean_8", "upc_a", "upc_e", "code_128"];
}

export async function openBarcodeScanner(video: HTMLVideoElement): Promise<BarcodeScanner> {
  if (barcodeDetectorSupported()) {
    return openDetectorScanner(video);
  }
  return openZxingScanner(video);
}

async function openDetectorScanner(video: HTMLVideoElement): Promise<BarcodeScanner> {
  const Ctor = (globalThis as Record<string, unknown>).BarcodeDetector as DetectorCtor;
  const detector = new Ctor({ formats: decodeFormats() });
  let stream: MediaStream | null = null;
  let timer: ReturnType<typeof setInterval> | null = null;
  let done = false;

  return {
    async start(onBarcode) {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" } },
        audio: false,
      });
      video.srcObject = stream;
      await video.play();
      timer = setInterval(() => {
        if (done) return;
        void detector
          .detect(video)
          .then((codes) => {
            if (!done && codes.length > 0 && codes[0].rawValue) {
              done = true; // one barcode is enough; stop emitting
              onBarcode(codes[0].rawValue);
            }
          })
          .catch(() => {
            /* transient decode errors are expected between frames */
          });
      }, 250);
    },
    stop() {
      done = true;
      if (timer) clearInterval(timer);
      timer = null;
      stream?.getTracks().forEach((track) => track.stop());
      stream = null;
      video.srcObject = null;
    },
  };
}

async function openZxingScanner(video: HTMLVideoElement): Promise<BarcodeScanner> {
  const { BrowserMultiFormatReader } = await import("@zxing/browser");
  const reader = new BrowserMultiFormatReader();
  let controls: { stop: () => void } | null = null;
  let done = false;

  return {
    async start(onBarcode) {
      try {
        controls = await reader.decodeFromVideoDevice(undefined, video, (result) => {
          if (!done && result && result.getText()) {
            done = true;
            onBarcode(result.getText());
          }
        });
      } catch {
        throw new CameraUnavailable();
      }
    },
    stop() {
      done = true;
      controls?.stop();
      controls = null;
    },
  };
}
