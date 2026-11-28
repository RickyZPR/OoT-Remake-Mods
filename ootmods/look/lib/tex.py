# BNTX texture surfaces: Switch 2 block-linear swizzle, ASTC/BCn decode, ASTC encode. Part of OoT Remake Mods.
"""Texture pixel access for the game's Tex/<name>.bntx files.

Layout: each mip level is a block-linear surface (Switch 2 GOB: the Tegra X1 512-byte GOB with offset bits 5 and 6
swapped). mip_layout() gives the byte offset of every compressed block of every level; deswizzle() turns a level into
row-major blocks, reswizzle() writes row-major blocks back into the exact same byte range (padding bytes kept).
Decode: texture2ddecoder (ASTC any block size, BC1-BC7). Encode: astc_encoder (ASTC, LDR sRGB, THOROUGH preset), one
context cached per block size. Both are pip packages (texture2ddecoder; astc-encoder-py, imported as astc_encoder),
imported on first use.
"""
import numpy as np

from . import bntx


class TexError(Exception):
    pass


def _need(cond, msg):
    if not cond:
        raise TexError(msg)


def block_offsets(nbx, nby, bpb, gobs, pitch64):
    """byte offset of every block (row-major, shape (nby, nbx)) in a block-linear surface (Switch 2 GOB)"""
    x = (np.arange(nbx, dtype=np.int64) * bpb)[None, :]
    y = np.arange(nby, dtype=np.int64)[:, None]
    a = (y // (8 * gobs)) * 512 * gobs * pitch64 + (x // 64) * 512 * gobs + (y % (8 * gobs) // 8) * 512
    return a + (((x & 63) >> 5) << 8 | ((y & 7) >> 2) << 7 | ((x & 31) >> 4) << 6 | ((y >> 1) & 1) << 5
                | (y & 1) << 4 | (x & 15))


def mip_layout(t):
    """t: one texture dict of bntx.load(). -> one dict per mip level (size, block grid, byte range, block offsets)"""
    bw, bh, bpb = bntx.FORMATS[t["format"] >> 8][:3]
    sizes = bntx.mip_sizes(t["format"], t["width"], t["height"], t["depth"], t["mip_count"], t["block_height_log2"])
    out = []
    for lv in range(t["mip_count"]):
        mw, mh = max(1, t["width"] >> lv), max(1, t["height"] >> lv)
        nbx, nby = -(-mw // bw), -(-mh // bh)
        gobs = 1 << t["block_height_log2"]
        while gobs > 1 and nby <= (gobs // 2) * 8:
            gobs //= 2
        pitch64 = (nbx * bpb + 63) // 64
        off = block_offsets(nbx, nby, bpb, gobs, pitch64)
        out.append({"level": lv, "w": mw, "h": mh, "nbx": nbx, "nby": nby, "gobs": gobs, "pitch64": pitch64,
                    "start": t["mip_offsets"][lv], "size": sizes[lv], "offsets": off, "bw": bw, "bh": bh, "bpb": bpb,
                    "format_name": t["format_name"]})
    return out


def check_layout(m):
    """the block offsets of a level are distinct, block-aligned and inside the level"""
    flat = m["offsets"].reshape(-1)
    _need(len(np.unique(flat)) == len(flat) and flat.min() >= 0 and flat.max() + m["bpb"] <= m["size"]
          and not (flat % m["bpb"]).any(), "mip %d: block offsets are not a valid layout" % m["level"])


def _idx(m):
    return m["offsets"].reshape(-1)[:, None] + np.arange(m["bpb"])[None, :]


def deswizzle(mip_bytes, m):
    return np.frombuffer(mip_bytes, np.uint8)[_idx(m)].tobytes()


def reswizzle(lin, m, base_bytes):
    buf = np.frombuffer(base_bytes, np.uint8).copy()
    buf[_idx(m)] = np.frombuffer(lin, np.uint8).reshape(-1, m["bpb"])
    return buf.tobytes()


def decode_lin(lin, m):
    """row-major blocks of one level -> uint8 RGBA (h, w, 4)"""
    import texture2ddecoder as T2D
    W, H = m["nbx"] * m["bw"], m["nby"] * m["bh"]
    f = m["format_name"].split("_")[0]   # e.g. ASTC_12x12_SRGB, BC4_UNORM
    if f.startswith("ASTC"):
        raw = T2D.decode_astc(lin, W, H, m["bw"], m["bh"])
    elif f in ("BC1", "BC3", "BC4", "BC5", "BC7"):
        raw = getattr(T2D, "decode_" + f.lower())(lin, W, H)
    elif f == "BC6H":
        raw = T2D.decode_bc6(lin, W, H)
    else:
        raise TexError("format %s is not handled" % f)
    im = np.frombuffer(raw, np.uint8).reshape(H, W, 4)[:m["h"], :m["w"]]
    return im[..., [2, 1, 0, 3]].copy()  # BGRA -> RGBA


def decode_level(data, m):
    """decoded RGBA of level m read from the whole decompressed BNTX `data`"""
    return decode_lin(deswizzle(bytes(data[m["start"]:m["start"] + m["size"]]), m), m)


_ctx = {}


def encode(rgba, m):
    """uint8 RGBA (h, w, 4) -> row-major ASTC blocks for level m (LDR sRGB, THOROUGH)"""
    import astc_encoder as A
    _need(m["format_name"].startswith("ASTC"), "only ASTC textures can be re-encoded (this one is %s)" % m["format_name"])
    key = (m["bw"], m["bh"])
    if key not in _ctx:
        _ctx[key] = A.ASTCContext(A.ASTCConfig(A.ASTCProfile.LDR_SRGB, m["bw"], m["bh"], 1,
                                               A.ASTCQualityPreset.THOROUGH))
    img = A.ASTCImage(A.ASTCType.U8, m["w"], m["h"], 1, np.ascontiguousarray(rgba).tobytes())
    comp = _ctx[key].compress(img, A.ASTCSwizzle.from_str("RGBA"))
    _need(len(comp) == m["nbx"] * m["nby"] * m["bpb"], "encoder gave %d bytes, expected %d at mip %d"
          % (len(comp), m["nbx"] * m["nby"] * m["bpb"], m["level"]))
    return comp


def mad(a, b):
    """mean absolute difference of two uint8 arrays"""
    return float(np.abs(a.astype(np.float64) - b.astype(np.float64)).mean())


def recolour_texture(data, fn):
    """data: decompressed single-texture BNTX. fn(level, rgba) -> new rgba for that level.
    Every level is decoded, passed to fn, re-encoded at the texture's own block size and written back into its own
    byte range; every byte outside the block data stays as it was. -> (new bytes, [per-level info])"""
    info = bntx.load(data)
    _need(not info["problems"], "texture problems: %s" % info["problems"])
    _need(len(info["textures"]) == 1, "%d textures in one file" % len(info["textures"]))
    t = info["textures"][0]
    _need(t["array_count"] == 1 and t["depth"] == 1, "array or 3D textures are not handled")
    mips = mip_layout(t)
    d1 = t["mip_offsets"][0] + t["image_size"]
    _need(d1 <= len(data) and mips[-1]["start"] + mips[-1]["size"] == d1, "mip data end mismatch")
    new = bytearray(data)
    rep = []
    for m in mips:
        check_layout(m)
        vb = bytes(data[m["start"]:m["start"] + m["size"]])
        lin = deswizzle(vb, m)
        _need(reswizzle(lin, m, bytes(m["size"])) == vb, "mip %d: swizzle round trip failed" % m["level"])
        img = decode_lin(lin, m)
        target = fn(m["level"], img)
        _need(target.shape == img.shape and target.dtype == np.uint8, "mip %d: recolour changed the shape" % m["level"])
        comp = encode(target, m)
        dec = decode_lin(comp, m)
        new[m["start"]:m["start"] + m["size"]] = reswizzle(comp, m, vb)
        rep.append({"level": m["level"], "size": (m["w"], m["h"]), "reencode_err_rgb": mad(dec[..., :3], target[..., :3]),
                    "reencode_err_alpha": mad(dec[..., 3], target[..., 3])})
    new = bytes(new)
    _need(len(new) == len(data), "length changed")
    err, warn = bntx.lint(info, bntx.load(new))
    _need(not err and not warn, "texture lint: %s %s" % (err, warn))
    return new, rep
