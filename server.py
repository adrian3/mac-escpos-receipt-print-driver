#!/usr/bin/env python3
import base64
import json
import os
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from mac_ble_backend import MacBlePrinter
from mac_usb_backend import MacUsbPrinter
from print_pipeline import MAX_WIDTH, prepare_print_job


APP_DIR = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "4317"))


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
      border: 1px solid #ccc;
      border-radius: 8px;
      background: #fff;
      font: inherit;
      padding: 0 12px;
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
          <option value="bluetooth-ble">Bluetooth BLE</option>
        </select>
        <label for="imageModeSelect">Frames</label>
        <select id="imageModeSelect">
          <option value="auto">Auto (all frames for GIFs)</option>
          <option value="all-frames">All GIF frames</option>
          <option value="first-frame">First frame only</option>
        </select>
        <label for="frameFeedInput">Feed lines between frames</label>
        <input id="frameFeedInput" type="number" min="0" max="12" value="1">
        <label for="imageInput">Image</label>
        <input id="imageInput" type="file" accept="image/*">
        <button id="printButton" disabled>Print</button>
        <div id="status" class="status"></div>
        <div class="meta">Images print at the printer's full width of """ + str(MAX_WIDTH) + """ px. Animated GIFs can print frame-by-frame.</div>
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
    const frameFeedInput = document.getElementById("frameFeedInput");
    const printButton = document.getElementById("printButton");
    const statusEl = document.getElementById("status");
    const previewShell = document.getElementById("previewShell");
    const metaEl = document.getElementById("meta");

    let currentFile = null;
    let currentDataUrl = "";

    function isGifFile(file) {
      if (!file) return false;
      const type = String(file.type || "").toLowerCase();
      const name = String(file.name || "").toLowerCase();
      return type === "image/gif" || name.endsWith(".gif");
    }

    function setStatus(message, kind = "") {
      statusEl.textContent = message;
      statusEl.className = kind ? `status ${kind}` : "status";
    }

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

      if (isGifFile(currentFile)) {
        imageModeSelect.value = "auto";
      } else {
        imageModeSelect.value = "first-frame";
      }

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
      setStatus(`Sending image to printer over ${transport}...`);

      try {
        const res = await fetch("/api/print", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            transport,
            imageMode,
            frameFeed,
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
            self._json(200, {"ok": True, "transports": ["usb", "bluetooth-ble"], "maxWidth": MAX_WIDTH})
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
            transport = payload.get("transport", "usb")
            image_mode = payload.get("imageMode", "auto")
            frame_feed = max(0, min(12, int(payload.get("frameFeed", 1))))
            data_url = payload.get("imageDataUrl", "")
            if not data_url.startswith("data:image/"):
                raise ValueError("Expected an image data URL")

            encoded = data_url.split(",", 1)[1]
            image_bytes = base64.b64decode(encoded)
            job = prepare_print_job(image_bytes, image_mode=image_mode, max_width=MAX_WIDTH, threshold=128)

            if transport == "usb":
                with MacUsbPrinter() as printer:
                    printer.print_raster_frames(job.raster_frames, frame_feed=frame_feed, tail_feed=4)
            elif transport == "bluetooth-ble":
                printer = MacBlePrinter()
                printer.print_raster_frames(job.raster_frames, frame_feed=frame_feed, tail_feed=4)
            else:
                raise ValueError(f"Unsupported transport: {transport}")

            self._json(
                200,
                {
                    "ok": True,
                    "transport": transport,
                    "animated": job.animated,
                    "sourceFrames": job.total_source_frames,
                    "framesPrinted": job.frames_to_print,
                    "outputWidth": job.output_width,
                    "outputHeight": job.output_height,
                },
            )
        except Exception as exc:
            traceback.print_exc()
            self._json(500, {"error": str(exc)})

    def _html(self, code, html):
        body = html.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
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
