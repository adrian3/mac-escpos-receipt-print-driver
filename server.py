#!/usr/bin/env python3
import base64
import json
import math
import os
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from mac_ble_backend import CHARACTERISTIC_UUID, CHUNK_DELAY, CHUNK_SIZE, MacBlePrinter
from mac_usb_backend import MacUsbPrinter
from print_pipeline import DOTS_PER_INCH, MAX_WIDTH, prepare_print_job


APP_DIR = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "4317"))
APP_VERSION = "2026-09-11-padding-regression-tests"


def _payload_float(payload, key, default):
    value = float(payload.get(key, default))
    if not math.isfinite(value):
        raise ValueError(f"Expected a finite number for {key}")
    return value


def _payload_positive_int(payload, key):
    value = float(payload.get(key, 0))
    if not math.isfinite(value) or not value.is_integer() or value < 1:
        raise ValueError(f"Expected a whole number of 1 or greater for {key}")
    return int(value)


def _log_event(event, **fields):
    print(json.dumps({"event": event, **fields}, sort_keys=True), flush=True)


HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Receipt Printer</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #f5f5f5;
      color: #111;
    }
    main {
      max-width: 900px;
      margin: 0 auto;
      padding: 32px 20px 48px;
    }
    h1 {
      margin: 0 0 8px;
      font-size: 32px;
      line-height: 1.1;
    }
    p {
      margin: 0;
      color: #555;
      line-height: 1.5;
    }
    .layout {
      margin-top: 24px;
      display: grid;
      grid-template-columns: minmax(0, 340px) minmax(0, 1fr);
      gap: 20px;
    }
    .panel {
      background: #fff;
      border: 1px solid #ddd;
      border-radius: 8px;
      padding: 18px;
    }
    label {
      display: block;
      font-size: 13px;
      font-weight: 600;
      margin-bottom: 8px;
    }
    input[type="file"] {
      width: 100%;
      font: inherit;
    }
    select {
      width: 100%;
      height: 40px;
      margin-bottom: 14px;
      border: 1px solid #ccc;
      border-radius: 8px;
      background: #fff;
      font: inherit;
      padding: 0 12px;
    }
    input[type="number"] {
      width: 100%;
      height: 40px;
      margin-bottom: 14px;
      border: 1px solid #ccc;
      border-radius: 8px;
      background: #fff;
      font: inherit;
      padding: 0 12px;
    }
    .checkbox-row {
      display: flex;
      align-items: center;
      gap: 10px;
      margin: 0 0 14px;
    }
    .checkbox-row input {
      width: 18px;
      height: 18px;
      margin: 0;
    }
    .checkbox-row label {
      margin: 0;
      font-weight: 600;
    }
    .frame-range {
      display: none;
    }
    .frame-range.visible {
      display: block;
    }
    button {
      margin-top: 16px;
      width: 100%;
      height: 40px;
      border: 0;
      border-radius: 8px;
      background: #111;
      color: #fff;
      font: inherit;
      font-weight: 600;
      cursor: pointer;
    }
    button:disabled {
      background: #999;
      cursor: wait;
    }
    .status {
      margin-top: 12px;
      min-height: 20px;
      font-size: 13px;
    }
    .status.error { color: #b42318; }
    .status.ok { color: #067647; }
    .preview-shell {
      min-height: 420px;
      display: flex;
      align-items: center;
      justify-content: center;
      background: #fafafa;
      border: 1px dashed #ccc;
      border-radius: 8px;
      overflow: hidden;
    }
    .preview-shell img {
      display: block;
      max-width: 100%;
      max-height: 72vh;
      object-fit: contain;
      background: white;
    }
    .preview-empty {
      color: #777;
      font-size: 14px;
      text-align: center;
      padding: 24px;
    }
    .meta {
      margin-top: 10px;
      font-size: 12px;
      color: #666;
    }
    @media (max-width: 760px) {
      .layout {
        grid-template-columns: 1fr;
      }
      .preview-shell {
        min-height: 280px;
      }
    }
  </style>
</head>
<body>
  <main>
    <h1>Receipt Printer</h1>
    <p>Upload an image, preview it, then send it to the receipt printer from this browser.</p>
    <div class="layout">
      <section class="panel">
        <label for="transportSelect">Transport</label>
        <select id="transportSelect">
          <option value="usb">USB</option>
          <option value="bluetooth-ble" selected>Bluetooth BLE</option>
        </select>
        <label for="imageModeSelect">Frames</label>
        <select id="imageModeSelect">
          <option value="all-frames" selected>All GIF frames</option>
          <option value="first-frame">First frame only</option>
          <option value="custom">Custom</option>
          <option value="auto">Auto (all frames for GIFs)</option>
        </select>
        <div id="frameRangeFields" class="frame-range">
          <label for="startFrameInput">Starting frame</label>
          <input id="startFrameInput" type="number" min="1" step="1" value="1">
          <label for="endFrameInput">Ending frame</label>
          <input id="endFrameInput" type="number" min="1" step="1" value="1">
        </div>
        <label for="frameFeedInput">Feed lines between frames</label>
        <input id="frameFeedInput" type="number" min="0" max="12" value="1">
        <label for="framePauseInput">Pause between frames in seconds</label>
        <input id="framePauseInput" type="number" min="0.15" step="0.01" value="0.15">
        <label for="topSpaceInput">Extra top space in inches</label>
        <input id="topSpaceInput" type="number" min="0" step="0.05" value="0">
        <label for="bottomSpaceInput">Extra bottom space in inches</label>
        <input id="bottomSpaceInput" type="number" min="0" step="0.05" value="0">
        <div class="checkbox-row">
          <input id="rotate180Input" type="checkbox">
          <label for="rotate180Input">Rotate image 180 degrees</label>
        </div>
        <label for="imageInput">Image</label>
        <input id="imageInput" type="file" accept="image/*">
        <button id="printButton" disabled>Print</button>
        <div id="status" class="status"></div>
        <div class="meta">Images print at the printer's full width of """ + str(MAX_WIDTH) + """ px. Version """ + APP_VERSION + """.</div>
      </section>
      <section class="panel">
        <div id="previewShell" class="preview-shell">
          <div class="preview-empty">Choose an image to preview it here.</div>
        </div>
        <div id="meta" class="meta"></div>
      </section>
    </div>
  </main>
  <script>
    const input = document.getElementById("imageInput");
    const transportSelect = document.getElementById("transportSelect");
    const imageModeSelect = document.getElementById("imageModeSelect");
    const frameRangeFields = document.getElementById("frameRangeFields");
    const startFrameInput = document.getElementById("startFrameInput");
    const endFrameInput = document.getElementById("endFrameInput");
    const frameFeedInput = document.getElementById("frameFeedInput");
    const framePauseInput = document.getElementById("framePauseInput");
    const topSpaceInput = document.getElementById("topSpaceInput");
    const bottomSpaceInput = document.getElementById("bottomSpaceInput");
    const rotate180Input = document.getElementById("rotate180Input");
    const printButton = document.getElementById("printButton");
    const statusEl = document.getElementById("status");
    const previewShell = document.getElementById("previewShell");
    const metaEl = document.getElementById("meta");

    let currentFile = null;
    let currentDataUrl = "";
    const settingsStorageKey = "receipt-printer-settings-v1";

    const persistedControls = [
      transportSelect,
      imageModeSelect,
      startFrameInput,
      endFrameInput,
      frameFeedInput,
      framePauseInput,
      topSpaceInput,
      bottomSpaceInput,
      rotate180Input
    ];

    function isGifFile(file) {
      if (!file) return false;
      const type = String(file.type || "").toLowerCase();
      const name = String(file.name || "").toLowerCase();
      return type === "image/gif" || name.endsWith(".gif");
    }

    function readSettings() {
      try {
        return JSON.parse(localStorage.getItem(settingsStorageKey) || "{}");
      } catch {
        return {};
      }
    }

    function saveSettings() {
      localStorage.setItem(settingsStorageKey, JSON.stringify({
        transport: transportSelect.value,
        imageMode: imageModeSelect.value,
        startFrame: startFrameInput.value,
        endFrame: endFrameInput.value,
        frameFeed: frameFeedInput.value,
        framePauseSeconds: framePauseInput.value,
        topSpaceInches: topSpaceInput.value,
        bottomSpaceInches: bottomSpaceInput.value,
        rotate180: rotate180Input.checked
      }));
    }

    function applySavedSettings() {
      const settings = readSettings();
      if (typeof settings.transport === "string") transportSelect.value = settings.transport;
      if (typeof settings.imageMode === "string") imageModeSelect.value = settings.imageMode;
      if (settings.startFrame != null) startFrameInput.value = settings.startFrame;
      if (settings.endFrame != null) endFrameInput.value = settings.endFrame;
      if (settings.frameFeed != null) frameFeedInput.value = settings.frameFeed;
      if (settings.framePauseSeconds != null) framePauseInput.value = settings.framePauseSeconds;
      if (settings.topSpaceInches != null) topSpaceInput.value = settings.topSpaceInches;
      if (settings.bottomSpaceInches != null) bottomSpaceInput.value = settings.bottomSpaceInches;
      if (typeof settings.rotate180 === "boolean") rotate180Input.checked = settings.rotate180;
    }

    function setStatus(message, kind = "") {
      statusEl.textContent = message;
      statusEl.className = kind ? `status ${kind}` : "status";
    }

    function isPositiveInteger(value) {
      return Number.isInteger(value) && value >= 1;
    }

    function updateFrameRangeVisibility() {
      const isCustom = imageModeSelect.value === "custom";
      frameRangeFields.classList.toggle("visible", isCustom);
      startFrameInput.disabled = !isCustom;
      endFrameInput.disabled = !isCustom;
      startFrameInput.required = isCustom;
      endFrameInput.required = isCustom;

      const startFrame = Number(startFrameInput.value);
      if (isPositiveInteger(startFrame)) {
        endFrameInput.min = String(startFrame);
      } else {
        endFrameInput.min = "1";
      }
    }

    function validateFrameRange() {
      if (imageModeSelect.value !== "custom") return true;

      const startFrame = Number(startFrameInput.value);
      const endFrame = Number(endFrameInput.value);
      if (!isPositiveInteger(startFrame) || !isPositiveInteger(endFrame)) {
        setStatus("Custom frame range must use whole numbers starting at 1.", "error");
        return false;
      }
      if (startFrame > endFrame) {
        setStatus("Starting frame must be less than or equal to ending frame.", "error");
        return false;
      }
      return true;
    }

    applySavedSettings();
    updateFrameRangeVisibility();
    persistedControls.forEach((control) => {
      control.addEventListener("change", () => {
        updateFrameRangeVisibility();
        saveSettings();
      });
      control.addEventListener("input", () => {
        updateFrameRangeVisibility();
        saveSettings();
      });
    });

    input.addEventListener("change", () => {
      const [file] = input.files || [];
      currentFile = file || null;
      currentDataUrl = "";
      printButton.disabled = !currentFile;
      setStatus("");

      if (!currentFile) {
        previewShell.innerHTML = '<div class="preview-empty">Choose an image to preview it here.</div>';
        metaEl.textContent = "";
        return;
      }

      const savedSettings = readSettings();
      if (typeof savedSettings.imageMode === "string") {
        imageModeSelect.value = savedSettings.imageMode;
      } else if (isGifFile(currentFile)) {
        imageModeSelect.value = "all-frames";
      } else {
        imageModeSelect.value = "first-frame";
      }
      updateFrameRangeVisibility();
      saveSettings();

      const reader = new FileReader();
      reader.onload = () => {
        currentDataUrl = String(reader.result || "");
        previewShell.innerHTML = "";
        const img = document.createElement("img");
        img.src = currentDataUrl;
        img.alt = currentFile.name;
        previewShell.appendChild(img);
        const gifNote = isGifFile(currentFile) ? " - GIF animation detected" : "";
        metaEl.textContent = `${currentFile.name} - ${Math.round(currentFile.size / 1024)} KB${gifNote}`;
      };
      reader.readAsDataURL(currentFile);
    });

    printButton.addEventListener("click", async () => {
      if (!currentFile || !currentDataUrl) return;

      printButton.disabled = true;
      const transport = transportSelect.value;
      const imageMode = imageModeSelect.value;
      const frameFeed = Number(frameFeedInput.value || "1");
      const framePauseSeconds = Math.max(0.15, Number(framePauseInput.value || "0.15"));
      const topSpaceInches = Math.max(0, Number(topSpaceInput.value || "0"));
      const bottomSpaceInches = Math.max(0, Number(bottomSpaceInput.value || "0"));
      const startFrame = Number(startFrameInput.value);
      const endFrame = Number(endFrameInput.value);
      if (!validateFrameRange()) {
        printButton.disabled = false;
        return;
      }
      setStatus(`Sending image to printer over ${transport}...`);

      try {
        const res = await fetch("/api/print", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            transport,
            imageMode,
            frameFeed,
            framePauseSeconds,
            topSpaceInches,
            bottomSpaceInches,
            startFrame,
            endFrame,
            rotate180: rotate180Input.checked,
            filename: currentFile.name,
            imageDataUrl: currentDataUrl
          })
        });

        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.error || "Print failed");
        }

        const frameSuffix = data.framesPrinted === 1 ? "1 frame" : `${data.framesPrinted} frames`;
        setStatus(`Printed ${frameSuffix} over ${transport}.`, "ok");
      } catch (error) {
        setStatus(error.message || "Print failed", "error");
      } finally {
        printButton.disabled = false;
      }
    });
  </script>
</body>
</html>
"""


class ReceiptPrinterHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self._html(200, HTML)
            return
        if parsed.path == "/api/health":
            self._json(
                200,
                {
                    "ok": True,
                    "version": APP_VERSION,
                    "transports": ["usb", "bluetooth-ble"],
                    "defaultTransport": "bluetooth-ble",
                    "defaultImageMode": "all-frames",
                    "maxWidth": MAX_WIDTH,
                    "ble": {
                        "characteristic": CHARACTERISTIC_UUID,
                        "chunkSize": CHUNK_SIZE,
                        "chunkDelay": CHUNK_DELAY,
                        "writeResponse": True,
                    },
                },
            )
            return
        self._json(404, {"error": "Not found"})

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/print":
            self._json(404, {"error": "Not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            payload = json.loads(raw.decode("utf-8"))
            transport = payload.get("transport", "bluetooth-ble")
            image_mode = payload.get("imageMode", "auto")
            start_frame = None
            end_frame = None
            if image_mode == "custom":
                start_frame = _payload_positive_int(payload, "startFrame")
                end_frame = _payload_positive_int(payload, "endFrame")
                if start_frame > end_frame:
                    raise ValueError("Starting frame must be less than or equal to ending frame")
            frame_feed = max(0, min(12, int(payload.get("frameFeed", 1))))
            frame_pause = max(0.15, _payload_float(payload, "framePauseSeconds", 0.15))
            top_space_inches = max(0.0, _payload_float(payload, "topSpaceInches", 0.0))
            bottom_space_inches = max(0.0, _payload_float(payload, "bottomSpaceInches", 0.0))
            top_space_dots = round(top_space_inches * DOTS_PER_INCH)
            bottom_space_dots = round(bottom_space_inches * DOTS_PER_INCH)
            rotate_180 = bool(payload.get("rotate180", False))
            data_url = payload.get("imageDataUrl", "")
            if not data_url.startswith("data:image/"):
                raise ValueError("Expected an image data URL")

            encoded = data_url.split(",", 1)[1]
            image_bytes = base64.b64decode(encoded)
            filename = payload.get("filename", "")
            job = prepare_print_job(
                image_bytes,
                image_mode=image_mode,
                max_width=MAX_WIDTH,
                threshold=128,
                rotate_180=rotate_180,
                top_padding_dots=top_space_dots,
                bottom_padding_dots=bottom_space_dots,
                start_frame=start_frame,
                end_frame=end_frame,
            )
            raster_bytes = sum(len(frame) for frame in job.raster_frames)

            _log_event(
                "print_job_prepared",
                version=APP_VERSION,
                filename=filename,
                transport=transport,
                imageMode=image_mode,
                startFrame=start_frame,
                endFrame=end_frame,
                animated=job.animated,
                sourceFrames=job.total_source_frames,
                framesPrinted=job.frames_to_print,
                outputWidth=job.output_width,
                outputHeight=job.output_height,
                rasterBytes=raster_bytes,
                frameFeed=frame_feed,
                framePauseSeconds=frame_pause,
                topPaddingDots=top_space_dots,
                bottomPaddingDots=bottom_space_dots,
                rotate180=rotate_180,
                bleCharacteristic=CHARACTERISTIC_UUID if transport == "bluetooth-ble" else None,
                bleChunkSize=CHUNK_SIZE if transport == "bluetooth-ble" else None,
                bleChunkDelay=CHUNK_DELAY if transport == "bluetooth-ble" else None,
            )

            if transport == "usb":
                with MacUsbPrinter() as printer:
                    printer.print_raster_frames(
                        job.raster_frames,
                        frame_feed=frame_feed,
                        tail_feed=4,
                        frame_pause=frame_pause,
                        top_feed_dots=0,
                        bottom_feed_dots=0,
                    )
            elif transport == "bluetooth-ble":
                printer = MacBlePrinter()
                printer.print_raster_frames(
                    job.raster_frames,
                    frame_feed=frame_feed,
                    tail_feed=4,
                    frame_pause=frame_pause,
                    top_feed_dots=0,
                    bottom_feed_dots=0,
                )
            else:
                raise ValueError(f"Unsupported transport: {transport}")

            self._json(
                200,
                {
                    "ok": True,
                    "transport": transport,
                    "version": APP_VERSION,
                    "animated": job.animated,
                    "startFrame": start_frame,
                    "endFrame": end_frame,
                    "sourceFrames": job.total_source_frames,
                    "framesPrinted": job.frames_to_print,
                    "outputWidth": job.output_width,
                    "outputHeight": job.output_height,
                    "framePauseSeconds": frame_pause,
                    "topSpaceInches": top_space_inches,
                    "bottomSpaceInches": bottom_space_inches,
                    "topPaddingDots": top_space_dots,
                    "bottomPaddingDots": bottom_space_dots,
                    "topFeedDots": 0,
                    "bottomFeedDots": 0,
                    "rotate180": rotate_180,
                    "ble": {
                        "characteristic": CHARACTERISTIC_UUID if transport == "bluetooth-ble" else None,
                        "chunkSize": CHUNK_SIZE if transport == "bluetooth-ble" else None,
                        "chunkDelay": CHUNK_DELAY if transport == "bluetooth-ble" else None,
                        "writeResponse": True if transport == "bluetooth-ble" else None,
                    },
                },
            )
        except Exception as exc:
            traceback.print_exc()
            self._json(500, {"error": str(exc)})

    def _html(self, code, html):
        body = html.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), ReceiptPrinterHandler)
    print(f"Receipt Printer running at http://127.0.0.1:{PORT}/")
    server.serve_forever()
