"""Gravador VTF 7.2 (textura do Source/GMod) em RGBA8888 com mipmaps. Usa Pillow."""
import io
import struct

try:
    from PIL import Image
except ImportError:  # sem Pillow: o pacote GMod sai só com PNG
    Image = None

FMT_RGBA8888 = 0
FLAG_TRILINEAR = 0x0002
FLAG_EIGHTBITALPHA = 0x2000


def _pow2(n, cap=1024):
    p = 1
    while p < n and p < cap:
        p *= 2
    return p


def png_to_vtf(png_bytes, cap=1024):
    if Image is None:
        return None, False
    img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    return image_to_vtf(img, cap)


def color_vtf(rgb):
    if Image is None:
        return None, False
    c = tuple(max(0, min(255, int(v * 255))) for v in rgb) + (255,)
    return image_to_vtf(Image.new("RGBA", (4, 4), c))


def image_to_vtf(img, cap=1024):
    w, h = _pow2(img.width, cap), _pow2(img.height, cap)
    if (w, h) != img.size:
        img = img.resize((w, h), Image.LANCZOS)
    has_alpha = img.getextrema()[3][0] < 250
    mips = [img]
    while mips[-1].width > 1 or mips[-1].height > 1:
        mw, mh = max(1, mips[-1].width // 2), max(1, mips[-1].height // 2)
        mips.append(img.resize((mw, mh), Image.LANCZOS))
    flags = FLAG_TRILINEAR | (FLAG_EIGHTBITALPHA if has_alpha else 0)
    header = struct.pack("<4s2IIHHIHH4s3f4sfIBIBBH",
                         b"VTF\x00", 7, 2, 80, w, h, flags, 1, 0, b"\x00" * 4,
                         0.5, 0.5, 0.5, b"\x00" * 4, 1.0, FMT_RGBA8888,
                         len(mips), 0xFFFFFFFF, 0, 0, 1)
    header += b"\x00" * (80 - len(header))
    data = b"".join(m.tobytes() for m in reversed(mips))  # menor mip primeiro
    return header + data, has_alpha
