# Look generator: dark grey copies and in-place recolours of item and young-Link textures. Part of OoT Remake Mods.
"""The texture work of the stages items and dl_child (look 2.1), on top of lib/tone and lib/tex.

dark_tex(vdec, ...) recolours every mip of a single-texture sRGB BNTX with lib/tone's rule (grey * k * tint, k found
by bisection so that the mean sRGB luminance of mip 0 reaches a target; the stage ships k and it is checked within
K_TOL), re-encodes it and writes it back into the exact byte range of each mip. It can also, in the same pass:
  - rename the texture (same length: the BNTX file name, its dictionary key and the BRTI name share one string;
    the one-entry dictionary's reference bit must not change), for a dark copy under a new file name;
  - swap the BRTI format (BC7_SRGB -> ASTC_4x4_SRGB: the same 4x4 block of 16 bytes, so every mip keeps its layout),
    because no BC7 encoder is available.
Encoders: ASTC through lib/tex.encode (astc_encoder); BC1 / BC3 through Pillow's DDS writer (DXT1 / DXT5), the mip
padded to whole 4x4 blocks by repeating its last row and column; a BC3 mip keeps its vanilla alpha blocks
(bc3_keep_alpha: the recolour never changes alpha).
Every mip passes the PSNR gate (rgb and alpha, encoded vs pre-encode, tone.MIN_PSNR). A BC1 / BC3 mip that fails it
gets its 4-colour blocks re-fitted (refine_bc: the best 565 endpoints within 1 step of Pillow's), kept if that scores
better; one smaller than 8x8 texels that still fails is re-encoded as flat 565-rounded blocks (solid_bc), kept if
that scores better.
tiny_keep: an ASTC / BC mip smaller than 8x8 texels that still fails keeps its vanilla bytes instead (documented per
texture by the stage).
Checks after the pass: same length; outside the mip data only the renamed name bytes and the 4 format bytes differ;
the bytes no block covers are unchanged; the BNTX lints clean apart from the rename (errors 'texture names') and the
format swap (warning 'format').

tex_ref_patches(vdec, texmap, rel): same-length renames of albedo references in one model's material texture lists
(the texture part of stages/ocarina.model_patches), refusing a string that any other pointer slot uses.
Pure functions on bytes and arrays: no file I/O.
"""
import io
import itertools
import struct

import numpy as np

from . import bfres, bntx, tex, tone

ASTC_4x4_SRGB = 0x2D06
BC_PILLOW = {"BC1": "DXT1", "BC3": "DXT5"}
TINY = 8


class DarkError(Exception):
    pass


def _need(cond, msg):
    if not cond:
        raise DarkError(msg)


def _u32(b, o): return struct.unpack_from("<I", b, o)[0]
def _i32(b, o): return struct.unpack_from("<i", b, o)[0]
def _u64(b, o): return struct.unpack_from("<Q", b, o)[0]
def _u16(b, o): return struct.unpack_from("<H", b, o)[0]


def family(fmt_name):
    return fmt_name.split("_")[0]


def encodable(fmt_name):
    f = family(fmt_name)
    return fmt_name.endswith("SRGB") and (f.startswith("ASTC") or f in BC_PILLOW)


def mips_of(vdec):
    """(info, texture, mips, decoded vanilla RGBA per mip) of a single-texture sRGB BNTX (ASTC, BC1, BC3 or BC7);
    every mip passes the deswizzle -> reswizzle-into-zeros gate"""
    info = bntx.load(vdec)
    _need(not info["problems"], "vanilla lint problems %s" % info["problems"])
    _need(len(info["textures"]) == 1, "%d textures" % len(info["textures"]))
    t = info["textures"][0]
    f = family(t["format_name"])
    _need(t["array_count"] == 1 and t["depth"] == 1 and t["format_name"].endswith("SRGB")
          and (f.startswith("ASTC") or f in ("BC1", "BC3", "BC7")), "unexpected texture %s %s"
          % (t["name"], t["format_name"]))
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


def encode_bc(rgba, m):
    """uint8 RGBA (h, w, 4) -> row-major BC1 / BC3 blocks for level m (Pillow DDS DXT1 / DXT5)"""
    from PIL import Image
    f = family(m["format_name"])
    _need(f in BC_PILLOW, "no Pillow encoder for %s" % m["format_name"])
    h, w = rgba.shape[:2]
    pw, ph = m["nbx"] * 4, m["nby"] * 4
    pad = np.zeros((ph, pw, 4), np.uint8)
    pad[:h, :w] = rgba
    if pw > w:
        pad[:h, w:] = pad[:h, w - 1:w]
    if ph > h:
        pad[h:] = pad[h - 1:h]
    buf = io.BytesIO()
    Image.fromarray(pad, "RGBA").save(buf, "DDS", pixel_format=BC_PILLOW[f])
    raw = buf.getvalue()
    _need(raw[:4] == b"DDS " and _u32(raw, 4) == 124, "Pillow wrote no plain DDS header")
    comp = raw[128:]
    _need(len(comp) == m["nbx"] * m["nby"] * m["bpb"], "Pillow gave %d bytes, expected %d at mip %d"
          % (len(comp), m["nbx"] * m["nby"] * m["bpb"], m["level"]))
    return comp


_EXP5 = [(v << 3) | (v >> 2) for v in range(32)]
_EXP6 = [(v << 2) | (v >> 4) for v in range(64)]


def _q(v, table):
    return min(range(len(table)), key=lambda i: (abs(table[i] - v), i))


def solid_bc(rgba, m):
    """BC1 / BC3 blocks that each hold one flat colour (the block's mean, 565-rounded; BC3 alpha the block's mean):
    the fallback for tiny mips, where Pillow's endpoint choice for a one-colour block can lose more than the
    565 rounding"""
    f = family(m["format_name"])
    _need(f in BC_PILLOW, "no solid-block encoder for %s" % m["format_name"])
    h, w = rgba.shape[:2]
    out = bytearray()
    for by in range(m["nby"]):
        for bx in range(m["nbx"]):
            blk = rgba[by * 4:min(h, by * 4 + 4), bx * 4:min(w, bx * 4 + 4)].reshape(-1, 4).astype(np.float64)
            r, g, b, a = (int(round(x)) for x in blk.mean(0))
            c = (_q(r, _EXP5) << 11) | (_q(g, _EXP6) << 5) | _q(b, _EXP5)
            if f == "BC3":
                out += struct.pack("<BB6x", a, a)
            out += struct.pack("<HHI", c, c, 0)
    return bytes(out)


_STEPS = np.array(list(itertools.product((-1, 0, 1), repeat=6)), np.int64)
_HI565 = np.array([31, 63, 31, 31, 63, 31], np.int64)


def _expand(q):
    """(n, 3) 565 fields -> (n, 3) 8-bit colours"""
    e5, e6 = np.array(_EXP5, np.int64), np.array(_EXP6, np.int64)
    return np.stack([e5[q[:, 0]], e6[q[:, 1]], e5[q[:, 2]]], 1)


def _refine_colour(px, wt, blk):
    """one 8-byte BC1 colour block in 4-colour mode (c0 > c1) -> the best block whose 565 endpoints are each within 1
    of the given ones per channel (729 candidates; palette p2 = (2 e0 + e1) // 3, p3 = (e0 + 2 e1) // 3; error the
    squared RGB error of the block's texels weighted by wt, 0 for padding). Other blocks come back unchanged."""
    c0, c1, _ix = struct.unpack("<HHI", blk)
    if c0 <= c1:
        return bytes(blk)
    q = np.array([c0 >> 11 & 31, c0 >> 5 & 63, c0 & 31, c1 >> 11 & 31, c1 >> 5 & 63, c1 & 31], np.int64)
    cand = q + _STEPS
    cand = cand[((cand >= 0) & (cand <= _HI565)).all(1)]
    e0, e1 = _expand(cand[:, :3]), _expand(cand[:, 3:])
    pal = np.stack([e0, e1, (2 * e0 + e1) // 3, (e0 + 2 * e1) // 3], 1)              # (n, 4, 3)
    err = ((px[None, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1)                  # (n, 16, 4)
    i = int((err.min(-1) * wt[None, :]).sum(-1).argmin())
    v0 = int(cand[i, 0] << 11 | cand[i, 1] << 5 | cand[i, 2])
    v1 = int(cand[i, 3] << 11 | cand[i, 4] << 5 | cand[i, 5])
    ix = err[i].argmin(-1)
    if v0 == v1:
        return struct.pack("<HHI", v0, v1, 0)
    if v0 < v1:
        v0, v1, ix = v1, v0, np.array([1, 0, 3, 2])[ix]
    return struct.pack("<HHI", v0, v1, sum(int(v) << (2 * j) for j, v in enumerate(ix)))


def refine_bc(rgba, m, comp):
    """BC1 / BC3 blocks (from encode_bc) -> the same blocks with each 4-colour-mode colour half re-fitted by
    _refine_colour (alpha halves and BC1 3-colour blocks, which carry transparency, unchanged): the fallback for a mip
    that fails the PSNR gate"""
    f = family(m["format_name"])
    _need(f in BC_PILLOW, "no BC refiner for %s" % m["format_name"])
    h, w = rgba.shape[:2]
    pw, ph = m["nbx"] * 4, m["nby"] * 4
    pad = np.zeros((ph, pw, 4), np.int64)
    pad[:h, :w] = rgba
    wt = np.zeros((ph, pw), np.int64)
    wt[:h, :w] = 1
    bpb, co = m["bpb"], (8 if f == "BC3" else 0)
    _need(len(comp) == m["nbx"] * m["nby"] * bpb, "refine_bc: %d bytes for mip %d" % (len(comp), m["level"]))
    out = bytearray(comp)
    for by in range(m["nby"]):
        for bx in range(m["nbx"]):
            o = (by * m["nbx"] + bx) * bpb + co
            px = pad[by * 4:by * 4 + 4, bx * 4:bx * 4 + 4, :3].reshape(16, 3)
            out[o:o + 8] = _refine_colour(px, wt[by * 4:by * 4 + 4, bx * 4:bx * 4 + 4].reshape(16), comp[o:o + 8])
    return bytes(out)


def bc3_keep_alpha(comp, vlin, m):
    """BC3 blocks with the alpha half (first 8 bytes) of every block taken from the vanilla blocks vlin (deswizzled):
    lib/tone keeps alpha, so the vanilla alpha blocks decode to exactly the alpha being encoded, where Pillow's DXT5
    alpha fit loses up to several dB"""
    _need(family(m["format_name"]) == "BC3" and len(comp) == len(vlin) == m["nbx"] * m["nby"] * 16,
          "bc3_keep_alpha: not BC3 blocks of mip %d" % m["level"])
    out = bytearray(comp)
    for o in range(0, len(out), 16):
        out[o:o + 8] = vlin[o:o + 8]
    return bytes(out)


def encode(rgba, m):
    f = family(m["format_name"])
    if f.startswith("ASTC"):
        return tex.encode(rgba, m)
    return encode_bc(rgba, m)


def rename_patch(vdec, info, old, new):
    """the str_patch renaming the one name string of a single-texture BNTX (file name, dict key, BRTI name)"""
    t = info["textures"][0]
    d0 = t["mip_offsets"][0]
    _need(info["file_name"] == old and t["name"] == old, "texture/file name %r/%r, expected %r"
          % (info["file_name"], t["name"], old))
    _need(len(old) == len(new), "rename %s -> %s changes the length" % (old, new))
    _need(new.encode() not in vdec, "%r already occurs" % new)
    so = _u32(vdec, 0x10) - 2
    _need(bfres.pool_string(vdec, so) == old, "file name string")
    dic = info["header"]["texture_dict"]
    _need(_i32(vdec, dic + 4) == 1 and _u64(vdec, dic + 8 + 16 + 8) == so, "texture dict")
    _need(_i32(vdec, dic + 8 + 16) == bfres.ref_bit(old) == bfres.ref_bit(new), "dict bit %d, %d, %d"
          % (_i32(vdec, dic + 8 + 16), bfres.ref_bit(old), bfres.ref_bit(new)))
    _need(bfres.slots_u64(vdec, so, d0) == {dic + 8 + 16 + 8, t["brti_offset"] + 0x60}, "name slots")
    _need(old.encode() not in vdec[so + 2 + len(old):d0] and old.encode() not in vdec[:so], "the name occurs elsewhere")
    return bfres.str_patch(vdec, so, old, new), so


def dark_tex(vdec, k_want, label, target=tone.TARGET, tint=tone.TINT, rename=None, swap=False, tiny_keep=False,
             min_psnr=tone.MIN_PSNR):
    """-> (new bytes, report). rename = (old, new) or None; swap: BC7_SRGB -> ASTC_4x4_SRGB first."""
    info, t, mips, imgs = mips_of(vdec)
    d0, d1 = t["mip_offsets"][0], t["mip_offsets"][0] + t["image_size"]
    allowed = np.zeros(d0, bool)
    base = bytes(vdec)
    if rename:
        p, so = rename_patch(vdec, info, rename[0], rename[1])
        base = bfres.apply(base, [p])
        allowed[so + 2:so + 2 + len(rename[0])] = True
    fo = t["brti_offset"] + 0x1C
    if swap:
        fmt = _u32(vdec, fo)
        _need(fmt == t["format"] and family(t["format_name"]) == "BC7" and fmt & 0xFF == 6,
              "format swap: %s is not BC7_SRGB" % t["format_name"])
        nb = bytearray(base)
        struct.pack_into("<I", nb, fo, ASTC_4x4_SRGB)
        base = bytes(nb)
        allowed[fo:fo + 4] = True
        info_s = bntx.load(base)
        mips_w = tex.mip_layout(info_s["textures"][0])
        _need([(a["start"], a["size"], a["bpb"]) for a in mips] == [(b["start"], b["size"], b["bpb"]) for b in mips_w],
              "format swap changes the mip layout")
    else:
        _need(encodable(t["format_name"]), "no encoder for %s" % t["format_name"])
        mips_w = mips
    k = tone.solve_k(tone.grey_lin(imgs[0]), tint, target)
    tone.check_k(label, k, k_want)
    new = bytearray(base)
    per, kept, solid, refined = [], [], [], []
    for m, mw, vimg in zip(mips, mips_w, imgs):
        pre = tone.recolour(vimg, k, tint)
        vb = bytes(vdec[m["start"]:m["start"] + m["size"]])
        comp = encode(pre, mw)
        if family(mw["format_name"]) == "BC3":
            comp = bc3_keep_alpha(comp, tex.deswizzle(vb, m), mw)
        dec = tex.decode_lin(comp, mw)
        p_rgb, p_a = tone.psnr(dec[..., :3], pre[..., :3]), tone.psnr(dec[..., 3], pre[..., 3])
        ok = p_rgb >= min_psnr and p_a >= min_psnr
        if not ok and family(mw["format_name"]) in BC_PILLOW:
            comp2 = refine_bc(pre, mw, comp)
            dec2 = tex.decode_lin(comp2, mw)
            q_rgb, q_a = tone.psnr(dec2[..., :3], pre[..., :3]), tone.psnr(dec2[..., 3], pre[..., 3])
            if min(q_rgb, q_a) > min(p_rgb, p_a):
                comp, p_rgb, p_a = comp2, q_rgb, q_a
                ok = p_rgb >= min_psnr and p_a >= min_psnr
                refined.append(m["level"])
        if not ok and family(mw["format_name"]) in BC_PILLOW and (m["w"] < TINY or m["h"] < TINY):
            comp2 = solid_bc(pre, mw)
            dec2 = tex.decode_lin(comp2, mw)
            q_rgb, q_a = tone.psnr(dec2[..., :3], pre[..., :3]), tone.psnr(dec2[..., 3], pre[..., 3])
            if min(q_rgb, q_a) > min(p_rgb, p_a):
                comp, p_rgb, p_a = comp2, q_rgb, q_a
                ok = p_rgb >= min_psnr and p_a >= min_psnr
                solid.append(m["level"])
        if not ok:
            tiny = m["w"] < TINY or m["h"] < TINY
            _need(tiny_keep and tiny and not swap, "mip %d (%dx%d): PSNR rgb %.2f alpha %.2f below %.1f"
                  % (m["level"], m["w"], m["h"], p_rgb, p_a, min_psnr))
            kept.append(m["level"])
            new[m["start"]:m["start"] + m["size"]] = vb
        else:
            sw = tex.reswizzle(comp, mw, vb)
            _need(tex.deswizzle(sw, mw) == comp, "mip %d: swizzle round trip failed" % m["level"])
            new[m["start"]:m["start"] + m["size"]] = sw
        per.append({"level": m["level"], "psnr_rgb": round(float(p_rgb), 2),
                    "psnr_alpha": "inf" if p_a == float("inf") else round(float(p_a), 2)})
    new = bytes(new)
    # checks
    _need(len(new) == len(vdec), "length changed")
    diff = np.flatnonzero(np.frombuffer(new[:d0], np.uint8) != np.frombuffer(vdec[:d0], np.uint8))
    _need(bool(allowed[diff].all()) if len(diff) else True, "bytes outside the mip data changed")
    _need(new[d1:] == vdec[d1:], "bytes after the mip data changed")
    _need(tone.padding_same(new, vdec, mips), "mip padding bytes changed")
    info2 = bntx.load(new)
    _need(not info2["problems"], "lint problems %s" % info2["problems"])
    err, warn = bntx.lint(info, info2)
    want_err = ["texture names %s -> %s" % ([rename[0]], [rename[1]])] if rename else []
    _need(err == want_err, "lint errors %s" % err)
    want_warn = []
    if rename:
        want_warn.append("BNTX file name %r -> %r" % (rename[0], rename[1]))
    if swap:
        want_warn.append("%s: format %s -> ASTC_4x4_SRGB" % (info["textures"][0]["name"], t["format_name"]))
    _need(sorted(warn) == sorted(want_warn), "lint warnings %s" % warn)
    m0 = mips_w[0]
    after = tex.decode_lin(tex.deswizzle(new[m0["start"]:m0["start"] + m0["size"]], m0), m0)
    rep = {"k": round(k, 6), "format": info2["textures"][0]["format_name"], "mips": len(per),
           "min_psnr_rgb": min(x["psnr_rgb"] for x in per), "kept_vanilla_mips": kept, "solid_block_mips": solid,
           "refined_mips": refined,
           "luma_before": round(tone.luma_mean(imgs[0]), 4), "luma_after": round(tone.luma_mean(after), 4)}
    return new, rep


def tex_ref_patches(vdec, texmap, rel=""):
    """same-length renames of texture references in the material texture lists of a one-model BFRES v10.4; every
    pointer slot to a renamed string must be one of those list entries. Only the names in texmap that the file
    references are renamed: -> (patches, [renamed old names])"""
    h = bfres.header(vdec)
    _need(vdec[:4] == b"FRES" and h["version"] == 0x000A0400, "%s: not a BFRES v10.4" % rel)
    _need(h["file_size"] == len(vdec) and h["num_model"] == 1, "%s: size/model count" % rel)
    end = h["reloc_table_offset"]
    fm = _u64(vdec, 0x28)
    _need(vdec[fm:fm + 4] == b"FMDL", "%s: no FMDL" % rel)
    nmat, mat_arr = _u16(vdec, fm + 0x6C), _u64(vdec, fm + 0x38)
    found, at = {}, {}
    for i in range(nmat):
        p = mat_arr + 0xB0 * i
        _need(vdec[p:p + 4] == b"FMAT", "%s: no FMAT %d" % (rel, i))
        ntex, arr = vdec[p + 0xA3], _u64(vdec, p + 0x20)
        for k in range(ntex):
            so = _u64(vdec, arr + 8 * k)
            if so >= len(vdec):
                continue             # an external string ID, never one of ours
            s = bfres.pool_string(vdec, so)
            if s in texmap:
                found.setdefault(s, set()).add(arr + 8 * k)
                _need(at.get(s, so) == so, "%s: %s has two pool strings" % (rel, s))
                at[s] = so
    patches = []
    for oldt in sorted(found):
        newt = texmap[oldt]
        _need(len(oldt) == len(newt), "%s: rename %s -> %s changes the length" % (rel, oldt, newt))
        _need(newt.encode() not in vdec, "%s: %r already occurs" % (rel, newt))
        _need(bfres.slots_u64(vdec, at[oldt], end) == found[oldt], "%s: %s has slots outside material texture lists"
              % (rel, oldt))
        patches.append(bfres.str_patch(vdec, at[oldt], oldt, newt))
    return patches, sorted(found)


def check_tex_renamed(vdec, ndec, renames, rel=""):
    """the model reads back with only the texture references in renames changed (lint and material lists)"""
    orig, mod = bfres.load(vdec), bfres.load(ndec)
    _need(not mod["problems"], "%s: problems %s" % (rel, mod["problems"]))
    want = [[renames.get(x, x) for x in m["textures"]] for m in orig["models"][0]["materials"]]
    _need([m["textures"] for m in mod["models"][0]["materials"]] == want, "%s: texture lists" % rel)
    err, _warn = bfres.lint(orig, mod)
    _need(not err, "%s: lint errors %s" % (rel, err))
    diff = np.flatnonzero(np.frombuffer(ndec, np.uint8) != np.frombuffer(vdec, np.uint8))
    return int(len(diff))
