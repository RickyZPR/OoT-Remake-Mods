# Look stage dl_child: young Link becomes a young Dark Link. Part of OoT Remake Mods.
"""Look 2.1. There is no dark child model and
the boss's materials cannot be copied onto the child (other shader option tables), so the child gets the look the
same way as the gear: dark grey albedo (lib/tone, tint (0.93, 0.96, 1.00), k shipped as asserts; lib/darken).
  1. in place, young Link's own textures (each also shows on the hat / shoes cutscene props, the tunic object and
     Armor_Child_Default_Head that share them): tights, vest, leather, tunic trim, feather at 0.16, skin 0.22, the
     hair highlight LUT (Gn0) 0.45, the pants parts 0.12 (BC1 through Pillow DXT1)
  2. the face (BC7_SRGB: no BC7 encoder) has its BRTI format set to ASTC_4x4_SRGB (the same 16-byte 4x4 blocks, so
     every mip keeps its layout) and is recoloured to 0.22. FACE_VANILLA = True leaves the face vanilla-toned.
  3. three new textures for the shared ones: the tunic tile Angin_Tile_A_Alb (Mido and the tunic objects use it)
     -> Tex/Angin_Tile_K_Alb (BC3 through Pillow DXT5, 0.16); the hair Mt_Hairs_Player_Adult_Alb (adult Link's,
     the child's Player_Child_Hairs_Alb is a UnifyTex alias of it) -> Tex/Player_Child_Hairz_Alb (BC7 swapped to
     ASTC_4x4, 0.12; its BNTX name becomes Dk_Hairs_Player_Adult_Alb, unique, since the file name has another
     length); the iris (61 models) -> Tex/Eye_Inner_Iris_CmnTex_Chara_Eyd_Alb, red (tint (1.0, 0.04, 0.03), 0.10)
  4. same-length texture-reference renames to those three in Player_Child and Player_Child_Op only
  5. PARAMS: shader params found by name (lib/bfres.find_params): the hair colours become neutral greys of the same
     luminance (Rec. 709 weights), the eye's emission 1.0 -> 4.0 with colour1 red, the tunic cloth tint
     (1, 1, 0.8) -> white. The models keep their length, so their size-table entries stay valid.
No ActorInfo, ModelInfo or UnifyTex edit.
"""
import importlib
import struct

import numpy as np

from ..lib import bfres, bntx, darken, tex, tone
from ..stage import LookError, MissingDependency

NAME = "dl_child"
NEEDS = ("numpy", "PIL", "astc_encoder", "texture2ddecoder")
EXT_REL = "Shader/ExternalBinaryString.bfres.zs"
RED = (1.0, 0.04, 0.03)
FACE_VANILLA = False      # True: young Link's face keeps its vanilla tone (the rest is still dark)
PARAMS = True             # False: no shader-param edits (step 5)

# 1. in place: (texture, target, k)
INPLACE = (
    ("Angin_Tile_A_Dark_Alb", 0.16, 0.481604),
    ("Mt_Vest_Player_Child_Alb", 0.16, 0.479465),
    ("Mt_Leather_Player_Child_Alb", 0.16, 0.41642),
    ("Mt_Cloth_Parts_Player_Child_Alb", 0.16, 0.270302),
    ("Mt_Feather_Player_Child_Alb", 0.16, 0.295432),
    ("Player_Child_Skin_Alb", 0.22, 0.154162),
    ("Player_Child_Hairs_Gn0", 0.45, 0.260406),
    ("Mt_PantsParts_Player_Child_Alb", 0.12, 0.602396),
)
# 2. the face: (texture, target, k), BC7 -> ASTC_4x4 swap
FACE = ("Player_Child_Face_Alb", 0.22, 0.172323)
# 3. new textures: (source texture, new file name, new BNTX name, target, tint, k, BC7 swap)
NEW = (
    ("Angin_Tile_A_Alb", "Angin_Tile_K_Alb", "Angin_Tile_K_Alb", 0.16, tone.TINT, 0.316027, False),
    ("Mt_Hairs_Player_Adult_Alb", "Player_Child_Hairz_Alb", "Dk_Hairs_Player_Adult_Alb", 0.12, tone.TINT, 0.060721,
     True),
    ("Eye_Inner_Iris_CmnTex_Chara_Eye_Alb", "Eye_Inner_Iris_CmnTex_Chara_Eyd_Alb", "Eye_Inner_Iris_CmnTex_Chara_Eyd_Alb",
     0.10, RED, 2.327596, False),
)
# 4. texture references in the child models
RENAMES = {"Angin_Tile_A_Alb": "Angin_Tile_K_Alb", "Player_Child_Hairs_Alb": "Player_Child_Hairz_Alb",
           "Eye_Inner_Iris_CmnTex_Chara_Eye_Alb": "Eye_Inner_Iris_CmnTex_Chara_Eyd_Alb"}
MODELS = ("Player_Child.Player_Child", "Player_Child_Op.Player_Child_Op")
# 5. (material, param, vanilla value, rule): "grey" keeps the luminance and alpha, else the new value
PARAM_EDITS = (
    ("Mt_Hairs", "ns_param_color0", (0.5, 0.169, 0.0174, 1.0), "grey"),
    ("Mt_Hairs", "ns_param_color1", (0.4024, 0.1564, 0.0272, 1.0), "grey"),
    ("Mt_Hairs", "ns_param_color3", (1.0, 0.6, 0.1, 1.0), "grey"),
    ("Mt_Eye_Inner", "ns_emission_intensity", (1.0,), (4.0,)),
    ("Mt_Eye_Inner", "ns_param_color1", (1.0, 0.8194, 0.4995, 1.0), (1.0, 0.03, 0.01, 1.0)),
    ("Mt_Cloth", "ns_param_color0", (1.0, 1.0, 0.8, 1.0), (1.0, 1.0, 1.0, 1.0)),
    ("Mt_Cloth_Pants", "ns_param_color0", (1.0, 1.0, 0.8, 1.0), (1.0, 1.0, 1.0, 1.0)),
)
# vanilla values that differ in one model: {(model, material, param): value}
VANILLA_OVERRIDE = {("Player_Child_Op.Player_Child_Op", "Mt_Eye_Inner", "ns_param_color1"): (1.0, 0.8276, 0.6038, 1.0)}
LUMA709 = (0.2126, 0.7152, 0.0722)
PARAM_TOL = 1e-4


def model_rel(name):
    return "Model/%s.bfres.zs" % name


def tex_rel(name):
    return "Tex/%s.bntx.zs" % name


INPUTS = tuple(tex_rel(n) for n, _t, _k in INPLACE) + (tex_rel(FACE[0]),) \
    + tuple(tex_rel(s) for s, *_r in NEW) + tuple(model_rel(m) for m in MODELS) + (EXT_REL,)
OUTPUTS = tuple(tex_rel(n) for n, _t, _k in INPLACE) + (tex_rel(FACE[0]),) \
    + tuple(tex_rel(n) for _s, n, *_r in NEW) + tuple(model_rel(m) for m in MODELS)


def precheck():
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


_ERRORS = (darken.DarkError, tone.ToneError, tex.TexError, bntx.BntxError, bfres.BfresError, UnicodeDecodeError,
           IndexError, struct.error)


def _fresh(ctx, rel):
    _need(rel not in ctx.files, rel, "already edited by %s" % ", ".join(ctx.owners.get(rel, ["?"])))


def grey(v):
    """a colour -> the neutral grey of the same Rec. 709 luminance, alpha kept"""
    y = sum(a * b for a, b in zip(v[:3], LUMA709))
    return (y, y, y) + tuple(v[3:])


def param_patches(dec, ext, rel, model):
    """[(offset, old floats, new floats, label)] of PARAM_EDITS in one child model"""
    out = []
    for mat, param, want, rule in PARAM_EDITS:
        want = VANILLA_OVERRIDE.get((model, mat, param), want)
        got = bfres.find_params(dec, param, ext, [mat])
        _need(list(got) == [mat], rel, "material %s has no param %s" % (mat, param))
        e = got[mat]
        n = len(want)
        _need(e["size"] == 4 * n, rel, "%s.%s: size %d, expected %d" % (mat, param, e["size"], 4 * n))
        old = struct.unpack_from("<%df" % n, dec, e["offset"])
        _need(all(abs(a - b) <= PARAM_TOL for a, b in zip(old, want)), rel, "%s.%s is %s, expected %s"
              % (mat, param, [round(x, 4) for x in old], list(want)))
        new = grey(old) if rule == "grey" else tuple(rule)
        out.append((e["offset"], old, new, "%s.%s" % (mat, param)))
    return out


def _model(ctx, name, ext):
    rel = model_rel(name)
    _fresh(ctx, rel)
    vdec = ctx.vanilla(rel)
    try:
        patches, found = darken.tex_ref_patches(vdec, RENAMES, rel)
        _need(found == sorted(RENAMES), rel, "references %s, expected %s" % (found, sorted(RENAMES)))
        ndec = bfres.apply(vdec, patches)
        darken.check_tex_renamed(vdec, ndec, RENAMES, rel)
        params = []
        if PARAMS:
            nb = bytearray(ndec)
            for off, old, new, label in param_patches(vdec, ext, rel, name):
                struct.pack_into("<%df" % len(new), nb, off, *new)
                params.append({"param": label, "offset": off, "old": [round(x, 4) for x in old],
                               "new": [round(x, 4) for x in new]})
            ndec = bytes(nb)
            # only the renamed strings and the param values moved
            allowed = np.zeros(len(vdec), bool)
            for p in patches:
                allowed[p["offset"] + 2:p["offset"] + 2 + len(p["new"])] = True
            for q in params:
                allowed[q["offset"]:q["offset"] + 4 * len(q["new"])] = True
            diff = np.flatnonzero(np.frombuffer(ndec, np.uint8) != np.frombuffer(vdec, np.uint8))
            _need(len(ndec) == len(vdec) and bool(allowed[diff].all()), rel, "bytes outside names and params changed")
        mod = bfres.load(ndec, ext)
        _need(not mod["problems"], rel, "problems %s" % mod["problems"])
    except _ERRORS as e:
        _fail(rel, e)
    return rel, ndec, {"renamed": found, "params": params}


def apply(ctx, opts):
    precheck()
    out, rep = [], {"in_place": {}, "new": {}, "models": {}}
    for _s, newn, *_r in NEW:
        rel = tex_rel(newn)
        _need(not ctx.exists(rel), rel, "the game already has this file")
        _fresh(ctx, rel)
    # 1 + 2
    jobs = [(n, t, k, False) for n, t, k in INPLACE]
    if not FACE_VANILLA:
        jobs.append(FACE + (True,))
    for name, target, k, swap in jobs:
        rel = tex_rel(name)
        _fresh(ctx, rel)
        try:
            new, r = darken.dark_tex(ctx.vanilla(rel), k, name, target=target, swap=swap)
        except _ERRORS as e:
            _fail(rel, e)
        ctx.put(rel, new, NAME)
        out.append(rel)
        rep["in_place"][name] = dict(r, target=target)
    # 3
    for src, newn, bname, target, tint, k, swap in NEW:
        rel = tex_rel(src)
        try:
            new, r = darken.dark_tex(ctx.vanilla(rel), k, newn, target=target, tint=tint, swap=swap,
                                     rename=(src, bname))
        except _ERRORS as e:
            _fail(rel, e)
        nrel = tex_rel(newn)
        ctx.put(nrel, new, NAME)
        out.append(nrel)
        rep["new"][newn] = dict(r, source=src, bntx_name=bname, target=target, tint=list(tint))
    # 4 + 5
    try:
        ext = bfres.external_table(ctx.vanilla(EXT_REL))
    except bfres.BfresError as e:
        _fail(EXT_REL, e)
    for m in MODELS:
        rel, ndec, r = _model(ctx, m, ext)
        ctx.put(rel, ndec, NAME)
        out.append(rel)
        rep["models"][m] = r
    rep["face_vanilla"] = FACE_VANILLA
    rep["params"] = PARAMS
    ctx.report[NAME] = rep
    return out
