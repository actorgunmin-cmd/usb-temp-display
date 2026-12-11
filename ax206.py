"""Minimal driver for AX206-protocol USB mini screens (QDtech "USB-Display", USB 1908:0102).

Protocol: USB mass-storage Bulk-Only Transport with a vendor CDB (0xCD) over bulk EP 0x01/0x81.
Needs the WinUSB driver bound to the device (see driver/install_driver.ps1).
"""
import struct
import time

import libusb_package
import usb.core
import usb.util

VID, PID = 0x1908, 0x0102
EP_OUT, EP_IN = 0x01, 0x81
TAG = b"\xde\xad\xbe\xef"  # literal bytes; firmware ignores pixel data with any other tag
CHUNK = 262144


class AX206:
    def __init__(self):
        self.dev = libusb_package.find(idVendor=VID, idProduct=PID)
        if self.dev is None:
            raise RuntimeError("USB-Display (1908:0102) not found")
        # Intentionally no set_configuration(): firmware drops the next packet after it.
        usb.util.claim_interface(self.dev, 0)
        self.width, self.height = self.get_size()

    # --- transport -------------------------------------------------------
    @staticmethod
    def _cbw(cdb: bytes, length: int, data_in: bool) -> bytes:
        return (b"USBC" + TAG + struct.pack("<IBBB", length, 0x80 if data_in else 0x00, 0, 16)
                + cdb.ljust(16, b"\0"))

    def _ack(self):
        for _ in range(2):
            try:
                csw = bytes(self.dev.read(EP_IN, 13, timeout=2000))
                return csw[12] if csw[:4] == b"USBS" else None
            except usb.core.USBTimeoutError:
                continue
        return None

    def _out(self, cdb: bytes, data: bytes = b""):
        self.dev.write(EP_OUT, self._cbw(cdb, len(data), False), timeout=1000)
        for i in range(0, len(data), CHUNK):
            self.dev.write(EP_OUT, data[i:i + CHUNK], timeout=10000)
        self._ack()

    def _in(self, cdb: bytes, length: int) -> bytes:
        self.dev.write(EP_OUT, self._cbw(cdb, length, True), timeout=1000)
        data = bytes(self.dev.read(EP_IN, length, timeout=4000))
        self._ack()
        return data

    # --- commands --------------------------------------------------------
    def get_size(self):
        cdb = bytearray(16); cdb[0] = 0xCD; cdb[5] = 0x02
        data = self._in(bytes(cdb), 5)
        w, h = struct.unpack("<HH", data[:4])
        if not (0 < w <= 2048 and 0 < h <= 2048):
            raise RuntimeError(f"bad LCD size reply: {data.hex()}")
        return w, h

    def set_backlight(self, level: int):
        cdb = bytearray(16); cdb[0] = 0xCD; cdb[5] = 0x06; cdb[6] = 0x01
        struct.pack_into("<HH", cdb, 7, 1, max(0, min(7, level)))
        self._out(bytes(cdb))

    def blit_rgb565(self, data: bytes):
        """Full-screen blit; data = width*height*2 bytes, RGB565 big-endian, row-major."""
        cdb = bytearray(16); cdb[0] = 0xCD; cdb[5] = 0x06; cdb[6] = 0x12
        struct.pack_into("<HHHH", cdb, 7, 0, 0, self.width - 1, self.height - 1)
        self._out(bytes(cdb), data)

    def show(self, img):
        """Show a PIL image (any mode) sized width x height."""
        img = img.convert("RGB")
        if img.size != (self.width, self.height):
            img = img.resize((self.width, self.height))
        self.blit_rgb565(img_to_rgb565be(img))

    def close(self):
        try:
            usb.util.release_interface(self.dev, 0)
        finally:
            usb.util.dispose_resources(self.dev)


def img_to_rgb565be(img) -> bytes:
    r, g, b = img.split()
    r = r.point(lambda v: v & 0xF8)
    g = g.point(lambda v: v & 0xFC)
    b = b.point(lambda v: v >> 3)
    rb, gb, bb = r.tobytes(), g.tobytes(), b.tobytes()
    out = bytearray(len(rb) * 2)
    # hi = RRRRRGGG, lo = GGGBBBBB
    out[0::2] = bytes((x | (y >> 5)) for x, y in zip(rb, gb))
    out[1::2] = bytes((((y << 3) & 0xE0) | z) for y, z in zip(gb, bb))
    return bytes(out)


if __name__ == "__main__":
    from PIL import Image, ImageDraw
    d = AX206()
    print("LCD size:", d.width, "x", d.height)
    d.set_backlight(7)
    im = Image.new("RGB", (d.width, d.height), "black")
    dr = ImageDraw.Draw(im)
    cols = ["red", "lime", "blue", "white", "yellow", "cyan", "magenta", "gray"]
    bw = d.width // len(cols)
    for i, c in enumerate(cols):
        dr.rectangle([i * bw, 0, (i + 1) * bw - 1, d.height // 2], fill=c)
    dr.text((10, d.height // 2 + 20), "USB-Display OK", fill="white")
    t = time.time(); d.show(im); print(f"frame sent in {time.time() - t:.2f}s")
    d.close()
