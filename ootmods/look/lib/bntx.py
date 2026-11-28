# BNTX texture container reader and lint. Part of OoT Remake Mods.
"""BNTX parser and lint (copied from Test/research/bntx_ref.py, verified on 133 Link and 2,067 romfs textures).
Reference parser for BNTX texture containers as shipped by the OoT remake (version 0x00040101, platform 'Ounc'),
with a size model that recomputes every mip offset and the image size from format, size, mips, layers and block height.

Layout sources: KillzXGaming/LegacySwitchLibraries @ ce9b254, Syroot.NintenTools.Bntx/BntxFile.cs (IResData.Load: header)
and Texture/TextureInfo.cs (IResData.Load: BRTI), GFX/Enums.cs (SurfaceFormat, Dim, SurfaceDim); block-linear sizes
follow the Tegra GOB rules (64 B x 8 rows per GOB, mip block height shrinking with the mip) that the Switch 2 keeps
(HookshotBuilder prompt_assets.py gob_offset: same 512 B GOB, only bits inside it differ).
"""
import struct

from .bfres import nn_header_problems


# format type (SurfaceFormat >> 8) -> (block width, block height, bytes per block), Enums.cs names
FORMATS = {
    0x01: (1, 1, 1, "R4_G4"), 0x02: (1, 1, 1, "R8"), 0x03: (1, 1, 2, "R4_G4_B4_A4"), 0x04: (1, 1, 2, "A4_B4_G4_R4"),
    0x05: (1, 1, 2, "R5_G5_B5_A1"), 0x06: (1, 1, 2, "A1_B5_G5_R5"), 0x07: (1, 1, 2, "R5_G6_B5"), 0x08: (1, 1, 2, "B5_G6_R5"),
    0x09: (1, 1, 2, "R8_G8"), 0x0A: (1, 1, 2, "R16"), 0x0B: (1, 1, 4, "R8_G8_B8_A8"), 0x0C: (1, 1, 4, "B8_G8_R8_A8"),
    0x0D: (1, 1, 4, "R9_G9_B9_E5"), 0x0E: (1, 1, 4, "R10_G10_B10_A2"), 0x0F: (1, 1, 4, "R11_G11_B10"),
    0x10: (1, 1, 4, "B10_G11_R11"), 0x11: (1, 1, 4, "R16_G16"), 0x12: (1, 1, 4, "R24_G8"), 0x13: (1, 1, 4, "R32"),
    0x14: (1, 1, 8, "R16_G16_B16_A16"), 0x15: (1, 1, 8, "R32_G8_X24"), 0x16: (1, 1, 8, "R32_G32"),
    0x17: (1, 1, 12, "R32_G32_B32"), 0x18: (1, 1, 16, "R32_G32_B32_A32"),
    0x1A: (4, 4, 8, "BC1"), 0x1B: (4, 4, 16, "BC2"), 0x1C: (4, 4, 16, "BC3"), 0x1D: (4, 4, 8, "BC4"),
    0x1E: (4, 4, 16, "BC5"), 0x1F: (4, 4, 16, "BC6H"), 0x20: (4, 4, 16, "BC7"),
    0x2D: (4, 4, 16, "ASTC_4x4"), 0x2E: (5, 4, 16, "ASTC_5x4"), 0x2F: (5, 5, 16, "ASTC_5x5"), 0x30: (6, 5, 16, "ASTC_6x5"),
    0x31: (6, 6, 16, "ASTC_6x6"), 0x32: (8, 5, 16, "ASTC_8x5"), 0x33: (8, 6, 16, "ASTC_8x6"), 0x34: (8, 8, 16, "ASTC_8x8"),
    0x35: (10, 5, 16, "ASTC_10x5"), 0x36: (10, 6, 16, "ASTC_10x6"), 0x37: (10, 8, 16, "ASTC_10x8"),
    0x38: (10, 10, 16, "ASTC_10x10"), 0x39: (12, 10, 16, "ASTC_12x10"), 0x3A: (12, 12, 16, "ASTC_12x12"),
}
CHANNEL_TYPES = {1: "UNORM", 2: "SNORM", 3: "UINT", 4: "SINT", 5: "FLOAT", 6: "SRGB", 0xA: "UFLOAT"}
SURFACE_DIMS = ["1D", "2D", "3D", "Cube", "1DArray", "2DArray", "2DMsaa", "2DMsaaArray", "CubeArray"]


class BntxError(Exception):
    pass


def _u16(b, o): return struct.unpack_from("<H", b, o)[0]
def _u32(b, o): return struct.unpack_from("<I", b, o)[0]
def _u64(b, o): return struct.unpack_from("<Q", b, o)[0]


def _str(b, off):
    ln = _u16(b, off)
    if off + 2 + ln >= len(b) or b[off + 2 + ln] != 0:
        raise BntxError("bad string at 0x%x" % off)
    return b[off + 2:off + 2 + ln].decode("utf-8")


def header(b):
    """BNTX file header (BntxFile.cs IResData.Load), offsets in the file"""
    if len(b) < 0x40 or b[:4] != b"BNTX":
        raise BntxError("not a BNTX file (magic %r)" % b[:4])
    return {
        "magic": b[:4].decode(),                       # 0x00 'BNTX', 0x04 u32 0
        "version": _u32(b, 0x08),                      # 0x08 u32: 0x00040101 in OoT
        "bom": b[0x0C:0x0E].hex(),                     # 0x0C 'fffe' little endian
        "alignment_log2": b[0x0E],                     # 0x0E 12 (4096)
        "target_address_size": b[0x0F],                # 0x0F 64
        "file_name_offset": _u32(b, 0x10),             # 0x10 -> chars of the file name (u16 length 2 bytes before)
        "flag": _u16(b, 0x14),                         # 0x14
        "block_offset": _u16(b, 0x16),                 # 0x16 first block ('_STR')
        "reloc_table_offset": _u32(b, 0x18),           # 0x18 '_RLT'
        "file_size": _u32(b, 0x1C),                    # 0x1C must equal the decompressed length
        "platform": b[0x20:0x24].decode("latin-1"),    # 0x20 'Ounc' (Switch 2; Switch 1 files say 'NX  ')
        "texture_count": _u32(b, 0x24),                # 0x24
        "texture_array": _u64(b, 0x28),                # 0x28 -> u64 BRTI pointers
        "texture_data": _u64(b, 0x30),                 # 0x30 -> 'BRTD' block (data starts 0x10 later)
        "texture_dict": _u64(b, 0x38),                 # 0x38 -> '_DIC'
        "field_40": _u64(b, 0x40),                     # 0x40 (0x58 in every OoT file checked; memory pool info)
    }


def mip_sizes(fmt, w, h, d, mips, block_height_log2):
    """block-linear byte size of each mip of one array layer (Tegra GOB = 64 B x 8 rows)"""
    bw, bh, bpb = FORMATS[fmt >> 8][:3]
    out = []
    for lv in range(mips):
        mw, mh, md = max(1, w >> lv), max(1, h >> lv), max(1, d >> lv)
        wb, hb = (mw + bw - 1) // bw, (mh + bh - 1) // bh
        gobs = 1 << block_height_log2
        while gobs > 1 and hb <= (gobs // 2) * 8:     # block height shrinks for small mips
            gobs //= 2
        row = (wb * bpb + 63) // 64 * 64
        rows = (hb + 8 * gobs - 1) // (8 * gobs) * 8 * gobs
        out.append(row * rows * md)
    return out


def texture(b, p):
    """one BRTI block at p (TextureInfo.cs IResData.Load), offsets relative to the BRTI"""
    if b[p:p + 4] != b"BRTI":
        raise BntxError("no BRTI at 0x%x" % p)
    t = {
        "brti_offset": p,
        "block_size": _u64(b, p + 0x08),               # +0x04 u32 / +0x08 u64 block header
        "flags": b[p + 0x10],                          # +0x10 u8 (bit0 ReadTextureLayout; OoT: 0x09)
        "dim": b[p + 0x11],                            # +0x11 u8 Dim (2 = 2D)
        "tile_mode": _u16(b, p + 0x12),                # +0x12 u16
        "swizzle": _u16(b, p + 0x14),                  # +0x14 u16
        "mip_count": _u16(b, p + 0x16),                # +0x16 u16
        "sample_count": _u32(b, p + 0x18),             # +0x18 u32
        "format": _u32(b, p + 0x1C),                   # +0x1C u32 SurfaceFormat (type << 8 | channel type)
        "access_flags": _u32(b, p + 0x20),             # +0x20 u32 (OoT: 0x21)
        "width": _u32(b, p + 0x24), "height": _u32(b, p + 0x28),    # +0x24, +0x28
        "depth": _u32(b, p + 0x2C), "array_count": _u32(b, p + 0x30),  # +0x2C, +0x30
        "texture_layout": _u32(b, p + 0x34),           # +0x34 low 3 bits = block height log2 (GOBs)
        "texture_layout2": _u32(b, p + 0x38),          # +0x38 (OoT: 0x000100C9 seen; Toolbox resets it)
        "reserved_nonzero": any(b[p + 0x3C:p + 0x50]), # +0x3C 20 reserved bytes
        "image_size": _u32(b, p + 0x50),               # +0x50 u32 data bytes, all layers and mips
        "alignment": _u32(b, p + 0x54),                # +0x54 u32
        "channels": b[p + 0x58:p + 0x5C].hex(),        # +0x58 4 x u8 channel sources (02030405 = RGBA)
        "surface_dim": b[p + 0x5C],                    # +0x5C u8 SurfaceDim
        "name": _str(b, _u64(b, p + 0x60)),            # +0x60 u64 name
        "parent": _u64(b, p + 0x68),                   # +0x68 -> BNTX header
        "mip_offsets_ptr": _u64(b, p + 0x70),          # +0x70 -> u64[mip_count] absolute data offsets
    }
    t["block_height_log2"] = t["texture_layout"] & 7
    ft = t["format"] >> 8
    t["format_name"] = "%s_%s" % (FORMATS[ft][3] if ft in FORMATS else hex(ft),
                                  CHANNEL_TYPES.get(t["format"] & 0xFF, hex(t["format"] & 0xFF)))
    t["surface_dim_name"] = SURFACE_DIMS[t["surface_dim"]] if t["surface_dim"] < len(SURFACE_DIMS) else str(t["surface_dim"])
    mp = t["mip_offsets_ptr"]
    t["mip_offsets"] = [_u64(b, mp + 8 * i) for i in range(t["mip_count"])] if mp else []
    return t


def check_texture(b, t, problems):
    n = t["name"]
    if t["format"] >> 8 not in FORMATS:
        problems.append("%s: unknown format 0x%x" % (n, t["format"]))
        return
    if not t["mip_count"] or not t["width"] or not t["height"] or not t["array_count"] or not t["depth"]:
        problems.append("%s: zero dimension/mips" % n)
        return
    full = max(t["width"], t["height"], t["depth"] if t["dim"] == 3 else 1).bit_length()
    if t["mip_count"] > full:
        problems.append("%s: %d mips > %d possible" % (n, t["mip_count"], full))
    sizes = mip_sizes(t["format"], t["width"], t["height"], t["depth"], t["mip_count"], t["block_height_log2"])
    layer = sum(sizes)
    # layers are padded to the texture alignment ... observed: the layer stride is the mip-0-aligned sum
    stride = layer
    if t["array_count"] > 1:
        bh_bytes = 512 << t["block_height_log2"]
        stride = (layer + bh_bytes - 1) // bh_bytes * bh_bytes
    t["computed_layer_size"], t["computed_layer_stride"] = layer, stride
    expect = stride * (t["array_count"] - 1) + layer if t["array_count"] > 1 else layer
    t["computed_image_size"] = expect
    if t["image_size"] not in (expect, stride * t["array_count"]):
        problems.append("%s: image size %d, computed %d (layer %d x %d)" % (n, t["image_size"], expect, layer, t["array_count"]))
    rel = [o - t["mip_offsets"][0] for o in t["mip_offsets"]]
    want = [sum(sizes[:i]) for i in range(len(sizes))]
    if rel != want:
        problems.append("%s: mip offsets %s, computed %s" % (n, rel[:6], want[:6]))
    if t["mip_offsets"] and t["mip_offsets"][0] + t["image_size"] > len(b):
        problems.append("%s: data runs past the end of the file" % n)


def load(path_or_bytes):
    b = bytes(path_or_bytes)
    h = header(b)
    problems = []
    if h["version"] != 0x00040101:
        problems.append("version 0x%08x (OoT ships 0x00040101)" % h["version"])
    if h["platform"] != "Ounc":
        problems.append("platform %r (OoT ships 'Ounc')" % h["platform"])
    if h["file_size"] != len(b):
        problems.append("header file size %d != data length %d" % (h["file_size"], len(b)))
    problems += nn_header_problems(b, h)
    brtd = h["texture_data"]
    if b[brtd:brtd + 4] != b"BRTD":
        problems.append("no BRTD at 0x%x" % brtd)
    texs = [texture(b, _u64(b, h["texture_array"] + 8 * i)) for i in range(h["texture_count"])]
    for t in texs:
        check_texture(b, t, problems)
    # data of all textures must sit inside BRTD, back to back in order (each starting on its alignment)
    pos = brtd + 0x10
    for t in texs:
        if t["mip_offsets"]:
            a = max(t["alignment"], 1)
            pos = (pos + a - 1) // a * a
            if t["mip_offsets"][0] != pos:
                problems.append("%s: data at 0x%x, expected 0x%x" % (t["name"], t["mip_offsets"][0], pos))
            pos = t["mip_offsets"][0] + t["image_size"]
    brtd_end = brtd + _u64(b, brtd + 8)
    if pos > brtd_end:
        problems.append("texture data ends 0x%x past BRTD end 0x%x" % (pos, brtd_end))
    fname = _str(b, h["file_name_offset"] - 2)
    return {"header": h, "file_name": fname, "textures": texs, "problems": problems,
            "brtd_size": _u64(b, brtd + 8), "data_len": len(b)}


def lint(orig, mod):
    """original vs modified texture file -> (errors, warnings)"""
    err, warn = ["modified: " + p for p in mod["problems"]], []
    if mod["header"]["platform"] != orig["header"]["platform"] or mod["header"]["version"] != orig["header"]["version"]:
        err.append("platform/version %s/0x%x -> %s/0x%x" % (orig["header"]["platform"], orig["header"]["version"],
                                                          mod["header"]["platform"], mod["header"]["version"]))
    if mod["file_name"] != orig["file_name"]:
        warn.append("BNTX file name %r -> %r" % (orig["file_name"], mod["file_name"]))
    on = [t["name"] for t in orig["textures"]]
    mn = [t["name"] for t in mod["textures"]]
    if on != mn:
        err.append("texture names %s -> %s" % (on, mn))
    for a, z in zip(orig["textures"], mod["textures"]):
        n = a["name"]
        for k in ("width", "height", "depth", "array_count", "surface_dim", "dim"):
            if a[k] != z[k]:
                (err if k in ("array_count", "surface_dim", "dim", "depth") else warn).append(
                    "%s: %s %s -> %s" % (n, k, a[k], z[k]))
        if (a["format"] & 0xFF) != (z["format"] & 0xFF) and 6 in (a["format"] & 0xFF, z["format"] & 0xFF):
            err.append("%s: colour space %s -> %s (sRGB vs linear)" % (n, a["format_name"], z["format_name"]))
        elif a["format"] != z["format"]:
            warn.append("%s: format %s -> %s" % (n, a["format_name"], z["format_name"]))
        if z["mip_count"] < a["mip_count"]:
            warn.append("%s: mips %d -> %d" % (n, a["mip_count"], z["mip_count"]))
        if a["channels"] != z["channels"]:
            warn.append("%s: channel sources %s -> %s" % (n, a["channels"], z["channels"]))
        for k in ("flags", "texture_layout2", "access_flags", "tile_mode", "alignment"):
            if a[k] != z[k]:
                warn.append("%s: %s 0x%x -> 0x%x" % (n, k, a[k], z[k]))
        if a["block_height_log2"] != z["block_height_log2"]:
            warn.append("%s: block height 2^%d -> 2^%d GOBs (size %d -> %d)" % (
                n, a["block_height_log2"], z["block_height_log2"], a["image_size"], z["image_size"]))
    return err, warn
