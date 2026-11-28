# Look generator: dark albedo grading for the gear and ocarina textures. Part of OoT Remake Mods.
"""The dark recolour of Dark Link's gear textures (design sections 5 and 6.4).

Colour: every texel's linear luminance Y (sRGB decoded, Rec.709 weights) is mapped to sRGB(clip(Y * k * tint)).
k is found by bisection so that the mean sRGB luminance of mip 0 reaches a target; the stages ship their k as
constants and use them only as asserts (the bisection is re-run and must land within 1e-6).
Mirror face: texels whose centre lies in the UV triangles of one shape get their own lighter k. The mask is dilated
with Pillow's MaxFilter and scaled to each mip with Pillow's float BOX resize, exactly as the original recipe did,
so Pillow is imported only inside those two functions (the ocarina stage, which has no face mask, does not need it).
Pixels: every mip is decoded from its own vanilla bytes, recoloured, ASTC-encoded (lib/tex.encode), checked for
PSNR against the pre-encode image and written back into its exact block-linear byte range.
Pure functions on bytes and arrays: no file I/O.
"""
import struct

import numpy as np

from . import bntx, tex

LUMA = np.array([0.2126, 0.7152, 0.0722])
TINT = (0.93, 0.96, 1.00)
TARGET = 0.16          # mean sRGB luminance of the dark albedo (mip 0)
FACE_TARGET = 0.35     # the Mirror Shield's smoked mirror face
DILATE = 2             # face mask dilation in texels (MaxFilter size 2r+1)
MIN_PSNR = 35.0        # dB, rgb and alpha, every mip, encoded vs pre-encode
K_TOL = 1e-6


class ToneError(Exception):
    pass


def _need(cond, msg):
    if not cond:
        raise ToneError(msg)


# ---------------------------------------------------------------------------------------------- colour
def srgb_to_lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 0.0031308), 1 / 2.4) - 0.055)


def luma_mean(rgb_u8):
    """mean sRGB luminance of an (..., 3+) uint8 array"""
    return float((rgb_u8[..., :3].reshape(-1, 3).astype(np.float64) / 255.0 @ LUMA).mean())


def grey_lin(rgba_u8):
    """linear luminance Y per pixel"""
    return srgb_to_lin(rgba_u8[..., :3].astype(np.float64) / 255.0) @ LUMA


def tone(Y, k, tint):
    """Y (linear) -> sRGB 0..1 float, shape (..., 3)"""
    return lin_to_srgb(np.clip(Y[..., None] * k * np.asarray(tint)[None], 0.0, 1.0))


def solve_k(Y, tint, target):
    """k so that the mean sRGB luminance of tone(Y, k) == target (bisection; monotonic in k)"""
    Y = Y.reshape(-1)

    def f(k):
        return float((tone(Y, k, tint) @ LUMA).mean())

    lo, hi = 0.0, 1.0
    while f(hi) < target:
        hi *= 2
        _need(hi < 1e6, "target %.3f not reachable" % target)
    for _ in range(60):
        mid = (lo + hi) / 2
        if f(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def check_k(label, k, want):
    _need(abs(k - want) <= K_TOL, "%s: k %.9f is not the shipped constant %.6f (tolerance %g)" % (label, k, want, K_TOL))


def recolour(rgba, k, tint, face=None, k_face=None):
    Y = grey_lin(rgba)
    out = tone(Y, k, tint)
    if face is not None:
        out = np.where(face[..., None], tone(Y, k_face, tint), out)
    res = rgba.copy()
    res[..., :3] = np.clip(np.rint(out * 255.0), 0, 255).astype(np.uint8)
    return res


def psnr(a, b):
    mse = float(((a.astype(np.float64) - b.astype(np.float64)) ** 2).mean())
    return float("inf") if mse == 0 else 10 * np.log10(255.0 ** 2 / mse)


# ---------------------------------------------------------------------------------------------- face mask
def face_uv_triangles(b, shape_name):
    """(uv (n,2) in 0..1, triangles (m,3)) of LOD0 of one shape of a one-model BFRES v10.4 (decompressed bytes)"""
    from . import bfres
    h = bfres.header(b)
    buf_base = struct.unpack_from("<q", b, h["buffer_info"] + 8)[0]

    def u16(o): return struct.unpack_from("<H", b, o)[0]
    def u32(o): return struct.unpack_from("<I", b, o)[0]
    def u64(o): return struct.unpack_from("<Q", b, o)[0]
    def sname(o): return b[u64(o) + 2:u64(o) + 2 + u16(u64(o))].decode("utf-8")

    _need(h["num_model"] == 1, "model count %d" % h["num_model"])
    mo = h["model_array"]
    shapes = [u64(mo + 0x28) + 0x60 * i for i in range(u16(mo + 0x6A))]
    sp = [p for p in shapes if b[p:p + 4] == b"FSHP" and sname(p + 0x08) == shape_name]
    _need(len(sp) == 1, "shape %s not found once" % shape_name)
    sp = sp[0]
    p = u64(mo + 0x20) + 0x58 * u16(sp + 0x56)
    _need(b[p:p + 4] == b"FVTX", "no FVTX")
    nattr, nbuf, vc = b[p + 0x4C], b[p + 0x4D], u32(p + 0x50)
    attrs = {}
    for k in range(nattr):
        a = u64(p + 0x08) + 0x10 * k
        attrs[sname(a)] = (struct.unpack_from(">H", b, a + 8)[0], u16(a + 0xC), u16(a + 0xE))
    _need("_u0" in attrs, "no _u0 attribute")
    fmt, aoff, abuf = attrs["_u0"]
    _need(fmt == 0x0112, "_u0 format 0x%04X, expected 0x0112 (16_16 UNorm)" % fmt)
    sizes = [u32(u64(p + 0x30) + 0x10 * k) for k in range(nbuf)]
    strides = [u32(u64(p + 0x38) + 0x10 * k) for k in range(nbuf)]
    align = u16(p + 0x56)
    pos = buf_base + struct.unpack_from("<i", b, p + 0x48)[0]
    starts = []
    for s in sizes:
        if align:
            pos = (pos + align - 1) // align * align
        starts.append(pos)
        pos += s
    st = strides[abuf]
    _need(sizes[abuf] == st * vc, "vertex buffer size %d != %d x %d" % (sizes[abuf], st, vc))
    raw = np.frombuffer(b, np.uint8, st * vc, starts[abuf]).reshape(vc, st)
    uv = raw[:, aoff:aoff + 4].copy().view("<u2").reshape(vc, 2).astype(np.float64) / 65535.0
    me = u64(sp + 0x18)  # mesh 0 = LOD0
    _need(u32(me + 0x24) == 3 and u32(me + 0x28) == 1, "LOD0 is not a u16 triangle list")
    cnt, fv = u32(me + 0x2C), u32(me + 0x30)
    idx = np.frombuffer(b, "<u2", cnt, buf_base + u32(me + 0x20)).astype(np.int64) + fv
    _need(cnt % 3 == 0 and idx.max() < vc, "bad LOD0 index buffer")
    return uv, idx.reshape(-1, 3)


def raster_mask(uv, tris, W, H):
    """texel (x, y) is in when its centre lies in a UV triangle; v = 0 is the top row"""
    px = uv[:, 0] * W
    py = uv[:, 1] * H
    mask = np.zeros((H, W), bool)
    for a, b_, c in tris:
        xs, ys = px[[a, b_, c]], py[[a, b_, c]]
        x0, x1 = max(0, int(np.floor(xs.min())) - 1), min(W, int(np.ceil(xs.max())) + 1)
        y0, y1 = max(0, int(np.floor(ys.min())) - 1), min(H, int(np.ceil(ys.max())) + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
        d = (xs[1] - xs[0]) * (ys[2] - ys[0]) - (xs[2] - xs[0]) * (ys[1] - ys[0])
        if abs(d) < 1e-12:
            continue
        l1 = ((xs[2] - xs[1]) * (gy - ys[1]) - (ys[2] - ys[1]) * (gx - xs[1])) / d
        l2 = ((xs[0] - xs[2]) * (gy - ys[2]) - (ys[0] - ys[2]) * (gx - xs[2])) / d
        l3 = 1 - l1 - l2
        e = -1e-9
        mask[y0:y1, x0:x1] |= (l1 >= e) & (l2 >= e) & (l3 >= e)
    return mask


def dilate(mask, r):
    """Pillow MaxFilter(2r+1) on the 0/255 mask, > 127"""
    if r <= 0:
        return mask
    from PIL import Image, ImageFilter
    im = Image.fromarray(mask.astype(np.uint8) * 255)
    return np.asarray(im.filter(ImageFilter.MaxFilter(2 * r + 1))) > 127


def mip_mask(mask0, w, h):
    """mask for a smaller mip: Pillow float ("F") BOX resize, > 0.5 (a copy at the same size)"""
    if mask0.shape == (h, w):
        return mask0.copy()
    from PIL import Image
    f = Image.fromarray(mask0.astype(np.float32), "F").resize((w, h), Image.BOX)
    return np.asarray(f) > 0.5


# ---------------------------------------------------------------------------------------------- textures
def vanilla_mips(vdec):
    """decompressed single-texture ASTC sRGB BNTX -> (info, texture, mips, decoded vanilla images per mip).
    Gate: every mip's block layout is valid and deswizzle -> reswizzle into zeros gives the vanilla bytes back."""
    info = bntx.load(vdec)
    _need(not info["problems"], "vanilla lint problems %s" % info["problems"])
    _need(len(info["textures"]) == 1, "%d textures" % len(info["textures"]))
    t = info["textures"][0]
    _need(t["array_count"] == 1 and t["depth"] == 1 and t["format_name"].startswith("ASTC")
          and t["format_name"].endswith("SRGB"), "unexpected texture %s %s" % (t["name"], t["format_name"]))
    mips = tex.mip_layout(t)
    d1 = t["mip_offsets"][0] + t["image_size"]
    _need(d1 <= len(vdec) and mips[-1]["start"] + mips[-1]["size"] == d1, "mip data end mismatch")
    imgs = []
    for m in mips:
        tex.check_layout(m)
        vb = bytes(vdec[m["start"]:m["start"] + m["size"]])
        lin = tex.deswizzle(vb, m)
        _need(tex.reswizzle(lin, m, bytes(m["size"])) == vb, "mip %d: deswizzle/reswizzle gate failed" % m["level"])
        imgs.append(tex.decode_lin(lin, m))
    return info, t, mips, imgs


def recolour_mips(base, vdec, mips, imgs, k, tint=TINT, min_psnr=MIN_PSNR, face_masks=None, k_face=None):
    """base: the bytes to write into (vanilla, or vanilla with a renamed string). Every mip is recoloured from its
    own vanilla image, encoded, PSNR-checked and reswizzled into its vanilla byte range.
    -> (new bytes, [{"level", "psnr_rgb", "psnr_alpha"}])"""
    new = bytearray(base)
    rep = []
    for m, vimg in zip(mips, imgs):
        face = face_masks[m["level"]] if face_masks is not None else None
        pre = recolour(vimg, k, tint, face, k_face)
        comp = tex.encode(pre, m)
        dec = tex.decode_lin(comp, m)
        p_rgb, p_a = psnr(dec[..., :3], pre[..., :3]), psnr(dec[..., 3], pre[..., 3])
        _need(p_rgb >= min_psnr and p_a >= min_psnr, "mip %d: PSNR rgb %.2f alpha %.2f below %.1f"
              % (m["level"], p_rgb, p_a, min_psnr))
        vb = bytes(vdec[m["start"]:m["start"] + m["size"]])
        sw = tex.reswizzle(comp, m, vb)
        _need(tex.deswizzle(sw, m) == comp, "mip %d: swizzle round trip failed" % m["level"])
        new[m["start"]:m["start"] + m["size"]] = sw
        rep.append({"level": m["level"], "psnr_rgb": round(p_rgb, 2),
                    "psnr_alpha": "inf" if p_a == float("inf") else round(p_a, 2)})
    return bytes(new), rep


def padding_same(new, vdec, mips):
    """the bytes inside each mip that no block covers are unchanged"""
    for m in mips:
        cov = np.zeros(m["size"], bool)
        cov[(m["offsets"].reshape(-1)[:, None] + np.arange(m["bpb"])[None, :]).reshape(-1)] = True
        a = np.frombuffer(new, np.uint8, m["size"], m["start"])
        b = np.frombuffer(vdec, np.uint8, m["size"], m["start"])
        if not (a[~cov] == b[~cov]).all():
            return False
    return True
