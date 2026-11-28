# Look stage gear_tex: dark albedo for the adult gear that has no dark version. Part of OoT Remake Mods.
"""Port of the Dark Link recipe build3/tex/tex.py (design section 6.4).

Six textures Tex/<name>.bntx.zs (Biggoron's Sword .00/.01, the broken one .00/.01, its sheath, the Mirror Shield):
every mip is recoloured in linear light (lib/tone: grey * k * tint, one k per family so the family's primary texture
reaches a mean sRGB luminance of 0.16), re-encoded at the texture's own ASTC block size and written back into its
exact byte range. The Mirror Shield's mirror face (the UV island of one shape of its model) gets a lighter k
(target 0.35), masked with Pillow exactly as the recipe did, which makes Pillow a dependency of this stage.
The k values are our grading numbers, shipped as asserts: the bisection is re-run and must land within 1e-6.
"""
import importlib

import numpy as np
from PIL import Image, ImageFilter  # noqa: F401  (Pillow: the face-mask filters in lib/tone)

from ..lib import bntx, tex, tone
from ..stage import LookError, MissingDependency

NAME = "gear_tex"
NEEDS = ("numpy", "PIL", "astc_encoder", "texture2ddecoder")
FAMILIES = (  # (family, primary texture, members, k)
    ("Biggoron", "Mt_Weapon_Sword_Biggoron_Alb.00",
     ("Mt_Weapon_Sword_Biggoron_Alb.00", "Mt_Weapon_Sword_Biggoron_Alb.01"), 0.077721),
    ("BrokenBiggoron", "Mt_Weapon_Sword_BrokenBiggoron_Alb.00",
     ("Mt_Weapon_Sword_BrokenBiggoron_Alb.00", "Mt_Weapon_Sword_BrokenBiggoron_Alb.01"), 0.094053),
    ("SheathBiggoron", "Mt_Weapon_Sheath_Biggoron_Alb", ("Mt_Weapon_Sheath_Biggoron_Alb",), 0.208335),
    ("ShieldMirror", "Mt_Weapon_Shield_Mirror_Alb", ("Mt_Weapon_Shield_Mirror_Alb",), 0.182238),
)
K_FACE = 0.216842
MIRROR = "Mt_Weapon_Shield_Mirror_Alb"
MIRROR_MODEL = "Model/Weapon_Shield_Mirror.Weapon_Shield_Mirror.bfres.zs"
FACE_SHAPE = "Shield_Mirror__Mt_Wespon_Shield_Mirror_Parts"   # the game's spelling


def tex_rel(name):
    return "Tex/%s.bntx.zs" % name


MEMBERS = tuple(n for _f, _p, members, _k in FAMILIES for n in members)
INPUTS = tuple(tex_rel(n) for n in MEMBERS) + (MIRROR_MODEL,)


def precheck():
    """raise MissingDependency naming this stage when a NEEDS package cannot be imported"""
    missing = []
    for p in NEEDS:
        try:
            importlib.import_module(p)
        except ImportError:
            missing.append(p)
    if missing:
        raise MissingDependency(missing, (NAME,))


def _fail(rel, msg):
    raise LookError("%s: %s: %s" % (NAME, rel, msg))


def _need(cond, rel, msg):
    if not cond:
        _fail(rel, msg)


_ERRORS = (tone.ToneError, tex.TexError, bntx.BntxError)


def apply(ctx, opts):
    precheck()
    tint = tone.TINT
    # 1. vanilla textures: gate + decode every mip
    T = {}
    for name in MEMBERS:
        rel = tex_rel(name)
        _need(rel not in ctx.files, rel, "already edited by %s" % ctx.owners.get(rel))
        vdec = ctx.vanilla(rel)
        try:
            T[name] = (vdec,) + tone.vanilla_mips(vdec)
        except _ERRORS as e:
            _fail(rel, e)
    # 2. the mirror face mask
    try:
        uv, tris = tone.face_uv_triangles(ctx.vanilla(MIRROR_MODEL), FACE_SHAPE)
    except _ERRORS + (ValueError, IndexError) as e:
        _fail(MIRROR_MODEL, e)
    _vd, _info, mt, mmips, mimgs = T[MIRROR]
    face_raw = tone.raster_mask(uv, tris, mt["width"], mt["height"])
    face0 = tone.dilate(face_raw, tone.DILATE)
    face_masks = [tone.mip_mask(face0, m["w"], m["h"]) for m in mmips]
    # 3. k per family, checked against the shipped constants
    ks, rep_k = {}, {}
    try:
        for fam, prim, members, want in FAMILIES:
            k = tone.solve_k(tone.grey_lin(T[prim][4][0]), tint, tone.TARGET)
            tone.check_k(fam, k, want)
            rep_k[fam] = k
            for n in members:
                ks[n] = k
        k_face = tone.solve_k(tone.grey_lin(mimgs[0])[face0], tint, tone.FACE_TARGET)
        tone.check_k("mirror face", k_face, K_FACE)
    except tone.ToneError as e:
        _fail(tex_rel(MIRROR), e)
    rep_k["face"] = k_face
    # 4. recolour, encode, write back, check
    out, rep_t = [], {}
    for name in MEMBERS:
        rel = tex_rel(name)
        vdec, info, t, mips, imgs = T[name]
        is_m = name == MIRROR
        try:
            new, per_mip = tone.recolour_mips(vdec, vdec, mips, imgs, ks[name], tint, tone.MIN_PSNR,
                                              face_masks if is_m else None, k_face if is_m else None)
            d0, d1 = t["mip_offsets"][0], t["mip_offsets"][0] + t["image_size"]
            _need(len(new) == len(vdec), rel, "length changed")
            _need(new[:d0] == vdec[:d0] and new[d1:] == vdec[d1:], rel, "bytes outside the mip data changed")
            _need(tone.padding_same(new, vdec, mips), rel, "mip padding bytes changed")
            err, warn = bntx.lint(info, bntx.load(new))
        except _ERRORS as e:
            _fail(rel, e)
        _need(not err and not warn, rel, "lint %s %s" % (err, warn))
        ctx.put(rel, new, NAME)
        out.append(rel)
        rep_t[rel] = {"k": round(ks[name], 6), "min_psnr_rgb": min(x["psnr_rgb"] for x in per_mip)}
    ctx.report[NAME] = {"k": rep_k, "face_texels": [int(face_raw.sum()), int(face0.sum())],
                        "face_triangles": int(len(tris)), "textures": rep_t, "luma_target": tone.TARGET,
                        "mirror_face_luma_before": round(tone.luma_mean(mimgs[0][face0]), 4) if np.any(face0) else None}
    return out
