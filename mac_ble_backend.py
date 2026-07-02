import asyncio

from bleak import BleakClient, BleakScanner
DEVICE_NAME = "BlueTooth Printer"
CHARACTERISTIC_UUID = "49535343-8841-43F4-A8D4-ECBE34729BB3"
CHUNK_SIZE = 20
CHUNK_DELAY = 0.01


class MacBlePrinter:
    def __init__(
        self,
        device_name=DEVICE_NAME,
        characteristic_uuid=CHARACTERISTIC_UUID,
        scan_seconds=8.0,
        chunk_size=CHUNK_SIZE,
        chunk_delay=CHUNK_DELAY,
    ):
        self.device_name = device_name
        self.characteristic_uuid = characteristic_uuid
        self.scan_seconds = scan_seconds
        self.chunk_size = chunk_size
        self.chunk_delay = chunk_delay

    def init(self):
        self._write(b"\x1b@")

    def feed(self, lines=3):
        self._write(b"\n" * lines)

    def cut(self):
        asyncio.run(self._print_raster_frames_async([], frame_feed=0, tail_feed=0, cut=True))

    def print_raster_frames(self, raster_frames, frame_feed=1, tail_feed=4, cut=False):
        asyncio.run(self._print_raster_frames_async(raster_frames, frame_feed=frame_feed, tail_feed=tail_feed, cut=cut))

    async def _discover_target(self):
        devices = await BleakScanner.discover(timeout=self.scan_seconds, return_adv=True)
        wanted = self.device_name.lower()
        for _, (device, adv) in devices.items():
            names = [device.name or "", adv.local_name or ""]
            if any(wanted in name.lower() for name in names):
                return device
        return None

    async def _write_chunked(self, client, payload):
        for start in range(0, len(payload), self.chunk_size):
            chunk = payload[start : start + self.chunk_size]
            await client.write_gatt_char(self.characteristic_uuid, chunk, response=True)
            if self.chunk_delay > 0:
                await asyncio.sleep(self.chunk_delay)

    async def _print_raster_frames_async(self, raster_frames, frame_feed=1, tail_feed=4, cut=False):
        target = await self._discover_target()
        if target is None:
            raise RuntimeError(f"BLE printer '{self.device_name}' not found")

        async with BleakClient(target) as client:
            if not client.is_connected:
                raise RuntimeError("Failed to connect to BLE printer")

            await self._write_chunked(client, b"\x1b@")

            for index, raster in enumerate(raster_frames):
                await self._write_chunked(client, raster)
                await asyncio.sleep(0.15)
                if index < len(raster_frames) - 1 and frame_feed > 0:
                    await self._write_chunked(client, b"\n" * frame_feed)

            if tail_feed > 0:
                await self._write_chunked(client, b"\n" * tail_feed)
            if cut:
                await self._write_chunked(client, b"\x1d\x56\x00")
