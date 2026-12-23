"""Limit input containers before calling the Rust decoder. No filenames or URLs."""
from contextlib import closing
from io import BytesIO
from struct import unpack_from
from zlib import crc32

from pillow_rs import imageops
from pillow_rs import operations as images


MIME = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP",
        "image/x-icon": "ICO", "image/vnd.microsoft.icon": "ICO"}
EXT = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG", "webp": "WEBP", "ico": "ICO"}


def require(ok):
    if not ok:
        raise ValueError("Unsupported still image")


def png_size(data):
    require(data.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"))
    pos = 8
    for _ in range(8192):
        size, kind = unpack_from(">I4s", data, pos)
        stop = pos + 8 + size
        require(stop + 4 <= len(data) and kind not in (b"acTL", b"fcTL", b"fdAT"))
        require(crc32(data[pos+4:stop]) == unpack_from(">I", data, stop)[0])
        pos = stop + 4
        if kind == b"IEND":
            require(not size and pos == len(data))
            return unpack_from(">II", data, 16)
    raise ValueError("Missing PNG end")


def webp_size(data):
    require(data[:4] == b"RIFF" and data[8:12] == b"WEBP")
    require(unpack_from("<I", data, 4)[0] + 8 == len(data))
    pos, size, canvas = 12, None, None
    for _ in range(1024):
        kind, length = unpack_from("<4sI", data, pos)
        pos += 8
        require(pos + length <= len(data) and kind not in (b"ANIM", b"ANMF"))
        if kind == b"VP8X":
            require(pos == 20 and length == 10 and not data[pos] & 2)
            canvas = tuple(1 + int.from_bytes(data[i:i+3], "little") for i in (pos+4, pos+7))
        if kind == b"VP8 ":
            require(not size and length >= 10 and data[pos+3:pos+6] == b"\x9d\x01\x2a")
            size = tuple(n & 0x3fff for n in unpack_from("<HH", data, pos+6))
        if kind == b"VP8L":
            require(not size and length >= 5 and data[pos] == 0x2f)
            dims = unpack_from("<I", data, pos+1)[0]
            size = (1 + (dims & 0x3fff), 1 + ((dims >> 14) & 0x3fff))
        pos += length + (length & 1)
        if pos == len(data):
            require(size and (not canvas or canvas == size))
            return size
    raise ValueError("Too many WebP chunks")


def jpeg_size(data):
    require(data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"))
    pos, size = 2, None
    for _ in range(4096):
        require(data[pos] == 255)
        while data[pos] == 255:
            pos += 1
        marker, length = unpack_from(">BH", data, pos)
        require(length >= 2 and pos+1+length <= len(data))
        require(marker != 0xe2 or data[pos+3:pos+7] != b"MPF\0")
        if marker in (0xc0, 0xc1, 0xc2):
            require(not size and length >= 8)
            h, w = unpack_from(">HH", data, pos+4)
            size = (w, h)
        if marker == 0xda:
            require(size)
            return size
        pos += 1 + length
    raise ValueError("Missing JPEG frame")


def icon_size(data):
    reserved, kind, count = unpack_from("<HHH", data)
    require(not reserved and kind == 1 and 1 <= count <= 64)
    sizes = set()
    for pos in range(6, 6+count*16, 16):
        w, h, length, start = unpack_from("<BB6xII", data, pos)
        require(start >= 6+count*16 and length >= 16 and start + length <= len(data))
        payload = data[start:start+length]
        expected = (w or 256, h or 256)
        if payload.startswith(b"\x89PNG"):
            require(png_size(payload) == expected)
        else:
            header, width, height = unpack_from("<Iii", payload)
            require(40 <= header <= length and (width, height) == (expected[0], 2*expected[1]))
        sizes.add(expected)
    return sizes


def still(data, kind, *, photo=False, check_only=False):
    try:
        limit = 16_000_000 if photo or check_only else 12_000_000
        require(kind in ("PNG", "JPEG") or (kind == "WEBP" and (photo or check_only))
                or (kind == "ICO" and check_only))
        require(0 < len(data) <= (5 if photo or check_only else 64) * 1024**2)
        readers = {"JPEG": jpeg_size, "PNG": png_size, "WEBP": webp_size}
        sizes = icon_size(data) if kind == "ICO" else {readers[kind](data)}
        require(all(w > 0 and h > 0 and w*h <= limit for w, h in sizes))
        with closing(images.open(BytesIO(data), formats=(kind,))) as source:
            require(source.format == kind and source.size in sizes)
            source.verify()
        with closing(images.open(BytesIO(data), formats=(kind,))) as source:
            source.load()
            require(source.format == kind and source.size in sizes)
            if check_only:
                return
            if photo:
                source.thumbnail((768, 768))
                source = imageops.exif_transpose(source)
            mode = "RGBA" if not photo and kind == "PNG" else "RGB"
            pixels = source.convert(mode)
            # Recreate from pixels so EXIF, location and other metadata never follow the upload.
            clean = images.frombytes(mode, pixels.size, pixels.tobytes())
            out = BytesIO()
            clean.save(out, "JPEG" if photo else kind, **({"quality": 88} if photo else {}))
            return out.getvalue()
    except Exception:
        raise ValueError("Invalid or unsupported still image") from None
