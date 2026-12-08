"""Write the setup's icon (the green tray dot) as an .ico file: python make_icon.py out.ico

The pixels come from tray.icon_pixels, so the Start menu, the setup and the tray show the same dot."""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import tray  # noqa: E402

SIZES = (16, 24, 32, 48, 64, 256)


def bmp_entry(size):
    """One icon image: a 32-bit BMP (bottom-up rows, straight alpha) plus the 1-bit AND mask."""
    px = tray.icon_pixels(tray.GREEN, size)
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    rows = b"".join(struct.pack(f"<{size}I", *px[y * size:(y + 1) * size]) for y in reversed(range(size)))
    mask_row = ((size + 31) // 32) * 4
    return header + rows + b"\0" * (mask_row * size)


def main(out):
    images = [bmp_entry(s) for s in SIZES]
    data = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    for s, img in zip(SIZES, images):
        data += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(img), offset)
        offset += len(img)
    with open(out, "wb") as f:
        f.write(data + b"".join(images))


if __name__ == "__main__":
    main(sys.argv[1])
