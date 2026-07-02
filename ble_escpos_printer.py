#!/usr/bin/env python3
"""
Send ESC/POS text or images to the portable receipt printer over BLE.

This is the standalone command-line companion to the local web app. It uses
the same printer path we verified on macOS and is handy for direct testing.
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from bleak import BleakClient, BleakScanner
from PIL import Image


DEFAULT_NAME = "BlueTooth Printer"
DEFAULT_CHARACTERISTIC = "49535343-8841-43F4-A8D4-ECBE34729BB3"
DEFAULT_CHUNK_SIZE = 20


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Print to the portable ESC/POS printer over BLE.")
    parser.add_argument("--name", default=DEFAULT_NAME, help=f"BLE device name hint. Default: {DEFAULT_NAME}")
    parser.add_argument("--address", help="BLE address/identifier to connect to directly.")
    parser.add_argument(
        "--characteristic",
        default=DEFAULT_CHARACTERISTIC,
        help=f"Writable BLE characteristic UUID. Default: {DEFAULT_CHARACTERISTIC}",
    )
    parser.add_argument("--scan-seconds", type=float, default=8.0, help="BLE scan duration when using --name.")
    parser.add_argument(
        "--write-mode",
        choices=["with-response", "without-response"],
        default="with-response",
        help="BLE write mode. Default: with-response.",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=DEFAULT_CHUNK_SIZE,
        help=f"Bytes per BLE write chunk. Default: {DEFAULT_CHUNK_SIZE}",
    )
    parser.add_argument(
        "--chunk-delay",
        type=float,
        default=0.01,
        help="Delay between BLE chunks in seconds. Default: 0.01",
    )
    parser.add_argument("--text", help="ASCII text to print.")
    parser.add_argument("--image", help="Path to an image to print.")
    parser.add_argument("--feed", type=int, default=3, help="Number of trailing line feeds. Default: 3")
    parser.add_argument("--cut", action="store_true", help="Send a cut command after printing.")
    parser.add_argument(
        "--threshold",
        type=int,
        default=128,
        help="Black/white threshold for images from 0-255. Lower is darker. Default: 128",
    )
    parser.add_argument(
        "--max-width",
        type=int,
        default=576,
        help="Resize images down to this width in pixels if needed. Default: 576",
    )
    parser.add_argument(
        "--align",
        choices=["left", "center"],
        default="left",
        help="Text and image alignment. Default: left",
    )
    parser.add_argument("--sleep-after", type=float, default=0.5, help="Pause after large writes. Default: 0.5")
    return parser.parse_args()


def match_name(device_name: str | None, local_name: str | None, wanted: str) -> bool:
    wanted = wanted.lower()
    return wanted in (device_name or "").lower() or wanted in (local_name or "").lower()


async def discover_target(name: str, scan_seconds: float):
    devices = await BleakScanner.discover(timeout=scan_seconds, return_adv=True)
    for _, (device, adv) in devices.items():
        if match_name(device.name, adv.local_name, name):
            return device
    return None


def escpos_init() -> bytes:
    return b"\x1b@"


def escpos_align(mode: str) -> bytes:
    if mode == "center":
        return b"\x1ba\x01"
    return b"\x1ba\x00"


def escpos_text_payload(text: str, feed: int, align: str) -> bytes:
    payload = bytearray()
    payload.extend(escpos_init())
    payload.extend(escpos_align(align))
    payload.extend(text.encode("ascii", errors="replace"))
    payload.extend(b"\n" * max(feed, 0))
    payload.extend(escpos_align("left"))
    return bytes(payload)


def rasterize_image(image_path: str, max_width: int, threshold: int, align: str, feed: int) -> bytes:
    image = Image.open(Path(image_path)).convert("L")

    if image.width > max_width:
        new_height = max(1, round(image.height * (max_width / image.width)))
        image = image.resize((max_width, new_height), Image.Resampling.LANCZOS)

    width = image.width
    height = image.height
    width_bytes = (width + 7) // 8
    pixels = image.load()

    raster = bytearray()
    for y in range(height):
        for byte_index in range(width_bytes):
            value = 0
            for bit in range(8):
                value <<= 1
                x = byte_index * 8 + bit
                if x < width and pixels[x, y] < threshold:
                    value |= 1
            raster.append(value)

    payload = bytearray()
    payload.extend(escpos_init())
    payload.extend(escpos_align(align))
    payload.extend(b"\x1d\x76\x30\x00")
    payload.extend(width_bytes.to_bytes(2, "little"))
    payload.extend(height.to_bytes(2, "little"))
    payload.extend(raster)
    payload.extend(b"\n" * max(feed, 0))
    payload.extend(escpos_align("left"))
    return bytes(payload)


async def write_chunked(
    client: BleakClient,
    characteristic: str,
    payload: bytes,
    chunk_size: int,
    response: bool,
    chunk_delay: float,
) -> None:
    for start in range(0, len(payload), chunk_size):
        chunk = payload[start : start + chunk_size]
        await client.write_gatt_char(characteristic, chunk, response=response)
        if chunk_delay > 0:
            await asyncio.sleep(chunk_delay)


async def main() -> int:
    args = parse_args()
    if not args.text and not args.image:
        raise SystemExit("Provide --text or --image.")
    if args.chunk_size < 1:
        raise SystemExit("--chunk-size must be at least 1.")

    response = args.write_mode == "with-response"

    if args.address:
        target = args.address
        print(f"using_address={target}")
    else:
        print(f"scanning_for={args.name!r}")
        device = await discover_target(args.name, args.scan_seconds)
        if device is None:
            raise SystemExit("Printer not found over BLE.")
        target = device
        print(f"matched_device={device.name or device.address}")
        print(f"address={device.address}")

    async with BleakClient(target) as client:
        print(f"connected={client.is_connected}")
        print(f"characteristic={args.characteristic}")
        print(f"write_with_response={response}")
        print(f"chunk_size={args.chunk_size}")
        print(f"chunk_delay={args.chunk_delay}")

        if args.text:
            payload = escpos_text_payload(args.text, args.feed, args.align)
            print(f"text_payload_bytes={len(payload)}")
            await write_chunked(
                client,
                args.characteristic,
                payload,
                chunk_size=args.chunk_size,
                response=response,
                chunk_delay=args.chunk_delay,
            )

        if args.image:
            payload = rasterize_image(args.image, args.max_width, args.threshold, args.align, args.feed)
            print(f"image_payload_bytes={len(payload)}")
            await write_chunked(
                client,
                args.characteristic,
                payload,
                chunk_size=args.chunk_size,
                response=response,
                chunk_delay=args.chunk_delay,
            )
            if args.sleep_after > 0:
                await asyncio.sleep(args.sleep_after)

        if args.cut:
            await write_chunked(
                client,
                args.characteristic,
                b"\x1dV\x00",
                chunk_size=args.chunk_size,
                response=response,
                chunk_delay=args.chunk_delay,
            )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
