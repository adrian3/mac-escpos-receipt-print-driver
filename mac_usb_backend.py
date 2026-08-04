import time

import usb.core
import usb.util
VENDOR_ID = 0x0416
PRODUCT_ID = 0x5011
INTERFACE = 0
OUT_ENDPOINT = 0x03


def _chunk(data, size=4096):
    for start in range(0, len(data), size):
        yield data[start : start + size]


class MacUsbPrinter:
    def __init__(self, vendor_id=VENDOR_ID, product_id=PRODUCT_ID, interface=INTERFACE, out_ep=OUT_ENDPOINT):
        self.vendor_id = vendor_id
        self.product_id = product_id
        self.interface = interface
        self.out_ep = out_ep
        self.dev = None

    def __enter__(self):
        self.dev = usb.core.find(idVendor=self.vendor_id, idProduct=self.product_id)
        if self.dev is None:
            raise RuntimeError("Printer not found on USB")

        try:
            self.dev.set_configuration()
        except usb.core.USBError:
            pass

        usb.util.claim_interface(self.dev, self.interface)
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.dev is not None:
            usb.util.release_interface(self.dev, self.interface)

    def write(self, payload, timeout=2000):
        for block in _chunk(payload):
            self.dev.write(self.out_ep, block, timeout=timeout)

    def init(self):
        self.write(b"\x1b@")

    def feed(self, lines=3):
        self.write(b"\n" * lines)

    def feed_dots(self, dots=0):
        remaining = max(0, int(dots))
        while remaining > 0:
            chunk = min(255, remaining)
            self.write(b"\x1bJ" + bytes([chunk]))
            remaining -= chunk

    def cut(self):
        self.write(b"\x1d\x56\x00")

    def print_raster_frames(
        self,
        raster_frames,
        frame_feed=1,
        tail_feed=4,
        cut=False,
        frame_pause=0.15,
        top_feed_dots=0,
        bottom_feed_dots=0,
    ):
        self.init()

        for index, raster in enumerate(raster_frames):
            self.feed_dots(top_feed_dots)
            self.write(raster, timeout=10000)
            self.feed_dots(bottom_feed_dots)
            if index < len(raster_frames) - 1:
                if frame_feed > 0:
                    self.feed(frame_feed)
                if frame_pause > 0:
                    time.sleep(frame_pause)

        if tail_feed > 0:
            self.feed(tail_feed)
        if cut:
            self.cut()
