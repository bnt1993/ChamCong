"""Render the browser artwork as a multi-resolution Windows icon at build time."""
from pathlib import Path
import struct
from resvg_py import svg_to_bytes

sizes = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
header = bytearray(struct.pack('<HHH', 0, 1, len(sizes)))
images = bytearray()
for size in sizes:
    png = svg_to_bytes(svg_path='static/nghiphep.svg', width=size, height=size)
    assert struct.unpack('>II', png[16:24]) == (size, size)
    header.extend(struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32,
                              len(png), 6 + 16*len(sizes) + len(images)))
    images.extend(png)
Path('build').mkdir(exist_ok=True)
Path('build/NghiPhep.ico').write_bytes(header + images)
