"""Convert TI-Nspire screen captures to PNG using the standard library."""

import struct
import zlib


def _decode_rle(data: bytes, group_size: int, expected_size: int) -> bytes:
    pixels = bytearray()
    offset = 0
    while offset < len(data):
        control = data[offset]
        offset += 1
        literal = control >= 128
        count = 257 - control if literal else control + 1
        block_size = count * group_size if literal else group_size
        if offset + block_size > len(data) or len(pixels) + count * group_size > expected_size:
            raise ValueError("Invalid screenshot RLE block")
        block = data[offset:offset + block_size]
        pixels.extend(block if literal else block * count)
        offset += block_size
    if len(pixels) != expected_size:
        raise ValueError("Incomplete screenshot pixel data")
    return bytes(pixels)


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return (struct.pack('>I', len(data)) + kind + data
            + struct.pack('>I', zlib.crc32(kind + data)))


def encode_png(width: int, height: int, bpp: int, compressed: bytes) -> bytes:
    """Decode packed grayscale or RGB565 screen data and return PNG bytes."""
    if bpp not in (4, 16):
        raise ValueError(f"Unsupported screenshot pixel depth: {bpp}")
    packed = _decode_rle(compressed, bpp // 4, width * height * bpp // 8)
    pixels = bytearray()
    if bpp == 16:
        for (pixel,) in struct.iter_unpack('<H', packed):
            red = (pixel >> 11) & 31
            green = (pixel >> 5) & 63
            blue = pixel & 31
            pixels.extend((red * 255 // 31, green * 255 // 63, blue * 255 // 31))
        color_type, row_size = 2, width * 3
    else:
        for pair in packed:
            pixels.extend(((pair >> 4) * 17, (pair & 15) * 17))
        color_type, row_size = 0, width

    header = struct.pack('>IIBBBBB', width, height, 8, color_type, 0, 0, 0)
    scanlines = b''.join(b'\0' + pixels[start:start + row_size]
                         for start in range(0, len(pixels), row_size))
    return (b'\x89PNG\r\n\x1a\n' + _png_chunk(b'IHDR', header)
            + _png_chunk(b'IDAT', zlib.compress(scanlines)) + _png_chunk(b'IEND', b''))
