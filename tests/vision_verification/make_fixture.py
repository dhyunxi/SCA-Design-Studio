"""Create a deterministic, self-authored PNG. No model, CAD or external assets."""
from pathlib import Path
import struct
import zlib


def fixture(variant=0):
    width, height = 320, 220
    pixels = bytearray([255] * (width * height * 3))

    def set_pixel(x, y, color):
        if 0 <= x < width and 0 <= y < height:
            p = (y * width + x) * 3
            pixels[p:p + 3] = bytes(color)

    # Shapes, quantity and relative position are intentionally absent from the prompt.
    for x in range(35, 96):
        for y in range(35, 96):
            set_pixel(x, y, (30, 80, 210) if not variant else (30, 160, 80))
    centers = [(200, 140), (260, 140)] if not variant else [(200, 90), (200, 155), (260, 155)]
    for cx, cy in centers:
        for y in range(cy - 18, cy + 19):
            for x in range(cx - 18, cx + 19):
                if (x - cx) ** 2 + (y - cy) ** 2 <= 18 ** 2:
                    set_pixel(x, y, (210, 40, 40))

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))

    scanlines = b''.join(b'\x00' + pixels[y * width * 3:(y + 1) * width * 3] for y in range(height))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(scanlines)) + chunk(b'IEND', b''))


if __name__ == '__main__':
    for variant, name in enumerate(['input-a.png', 'input-b.png']):
        path = Path(__file__).parent / name
        path.write_bytes(fixture(variant))
        print(path.name)
