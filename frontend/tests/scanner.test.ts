import { afterEach, describe, expect, it, vi } from "vitest";

import {
  barcodeDetectorSupported,
  openBarcodeScanner,
} from "../src/scanner/barcode";

function fakeVideo() {
  const video = document.createElement("video");
  video.play = vi.fn().mockResolvedValue(undefined);
  return video;
}

function fakeStream() {
  const stop = vi.fn();
  return { getTracks: () => [{ stop }] } as unknown as MediaStream;
}

function installDetector(detected: () => string[]) {
  const detect = vi.fn().mockResolvedValue(detected().map((rawValue) => ({ rawValue })));
  const Ctor = vi.fn().mockImplementation(() => ({ detect }));
  vi.stubGlobal("BarcodeDetector", Ctor);
  return detect;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe("barcode scanner", () => {
  it("reports BarcodeDetector support", () => {
    vi.stubGlobal("BarcodeDetector", class {});
    expect(barcodeDetectorSupported()).toBe(true);
    vi.unstubAllGlobals();
    expect(barcodeDetectorSupported()).toBe(false);
  });

  it("emits exactly one barcode and latches (BarcodeDetector path)", async () => {
    vi.useFakeTimers();
    const detect = installDetector(() => ["4001234567890"]);
    const getUserMedia = vi.fn().mockResolvedValue(fakeStream());
    vi.stubGlobal("navigator", { ...navigator, mediaDevices: { getUserMedia } });

    const video = fakeVideo();
    const scanner = await openBarcodeScanner(video);
    const onBarcode = vi.fn();
    await scanner.start(onBarcode);

    await vi.advanceTimersByTimeAsync(300);
    expect(onBarcode).toHaveBeenCalledTimes(1);
    expect(onBarcode).toHaveBeenCalledWith("4001234567890");

    // Latched: later detections must not re-fire.
    await vi.advanceTimersByTimeAsync(600);
    expect(onBarcode).toHaveBeenCalledTimes(1);
    expect(detect).toHaveBeenCalled();

    scanner.stop();
    expect(video.srcObject).toBeNull();
    expect(getUserMedia).toHaveBeenCalled();
  });

  it("keeps scanning when a frame fails to decode", async () => {
    vi.useFakeTimers();
    let calls = 0;
    const detect = vi
      .fn()
      .mockImplementation(() => (calls++ === 0 ? Promise.reject(new Error("frame")) : Promise.resolve([{ rawValue: "42" }])));
    vi.stubGlobal("BarcodeDetector", vi.fn().mockImplementation(() => ({ detect })));
    vi.stubGlobal("navigator", {
      ...navigator,
      mediaDevices: { getUserMedia: vi.fn().mockResolvedValue(fakeStream()) },
    });

    const scanner = await openBarcodeScanner(fakeVideo());
    const onBarcode = vi.fn();
    await scanner.start(onBarcode);
    await vi.advanceTimersByTimeAsync(700);
    expect(onBarcode).toHaveBeenCalledWith("42");
  });

  it("falls back to ZXing when BarcodeDetector is absent", async () => {
    const stop = vi.fn();
    const controls = { stop };
    const decodeFromVideoDevice = vi.fn().mockImplementation(
      async (_device: unknown, _video: unknown, onResult: (r: { getText: () => string }) => void) => {
        onResult({ getText: () => "990123456789" });
        return controls;
      },
    );
    vi.doMock("@zxing/browser", () => ({
      BrowserMultiFormatReader: vi.fn().mockImplementation(() => ({
        decodeFromVideoDevice,
      })),
    }));

    const scanner = await openBarcodeScanner(fakeVideo());
    const onBarcode = vi.fn();
    await scanner.start(onBarcode);
    expect(onBarcode).toHaveBeenCalledWith("990123456789");
    scanner.stop();
    expect(stop).toHaveBeenCalled();
    vi.doUnmock("@zxing/browser");
  });

  it("surfaces camera errors as a camera-error state (not a crash)", async () => {
    vi.stubGlobal("BarcodeDetector", vi.fn().mockImplementation(() => ({ detect: vi.fn() })));
    vi.stubGlobal("navigator", {
      ...navigator,
      mediaDevices: { getUserMedia: vi.fn().mockRejectedValue(new Error("denied")) },
    });
    const scanner = await openBarcodeScanner(fakeVideo());
    await expect(scanner.start(vi.fn())).rejects.toThrow();
  });
});
