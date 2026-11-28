# Navi colour presets: builds Navi's changed game files from the player's own romfs. Part of OoT Remake Mods.
"""Navi colour presets for the Switch 2 Ocarina of Time remake (0400486024DEC000, v1.1.1).

Three levers, the same ones the red Navi of Dark Link v4.2 proved in game:
  ELink2   colour multipliers (asset params Red/Green/Blue) on Navi's idle glow (Wait_00 field, Wait_01 cutscene),
           trail (Trail_00), talk (Talk_00) and attention (Attention_Gimmick_00, Attention_Enemy_00/01) effects.
           New records are appended and only Navi's call tables point at them; lock-on, Trail_01, Talk_01,
           WaterSplash and every other user keep their records. Values come from the file's own direct value table.
  body     Model/Npc_Navi.Npc_NavR.bfres.zs, a copy of Navi's model that only Navi uses (model and file name renamed,
           ns_param_color1 and ns_emission_intensity of Mt_Body / Mt_Body_AlphaMask set). FmdbName points at it in
           the Npc_Navi pack's ModelInfo and in the RSDB ActorInfo row Npc_Navi (healing fairies keep Npc_Navi).
  wings    Tex/Npc_Navi_Wings_Gn0.00 and _Emc.00 (Navi's frame of the shared wing animation; the fairies use .01),
           recoloured on every mip and re-encoded at their own ASTC block size. Wings_Alb.00 is never touched.

apply(files, preset) edits {romfs path: decompressed bytes} in place and returns the changed or added paths.
The ELink2 and RSDB files are shared with other mods (Dark Link): pass the already edited bytes, apply() only adds.

CLI:  python -m ootmods.look.navi --romfs <game romfs> --preset NAME --out <folder> [--cutscene-body]
writes the changed files (zstd like the game's own) in romfs layout plus MANIFEST.tsv and SIZES.tsv, so the
folder packs with ootmod's 'pack' command.
"""
import argparse
import hashlib
import os
import struct
import sys

import numpy as np

from .lib import bfres, byml, estimate, sarc, tex, xlink2, zs
from .lib.restbl import Restbl


class NaviError(Exception):
    pass


def _need(cond, msg):
    if not cond:
        raise NaviError(msg)


# ------------------------------------------------------------------ paths
ELINK = "ELink2/elink2.Product.110.belnk.zs"
MODEL = "Model/Npc_Navi.Npc_Navi.bfres.zs"
MODEL_NEW = "Model/Npc_Navi.Npc_NavR.bfres.zs"
PACK = "Pack/Actor/Npc_Navi.pack.zs"
MODELINFO = "Component/ModelInfo/Npc_Navi.engine__component__ModelInfo.bgyml"
RSDB = "RSDB/ActorInfo.Product.111.rstbl.byml.zs"
WING_GN0 = "Tex/Npc_Navi_Wings_Gn0.00.bntx.zs"
WING_EMC = "Tex/Npc_Navi_Wings_Emc.00.bntx.zs"
WING_GN3 = "Tex/Npc_Navi_Wings_Gn3.bntx.zs"
EXT_STRINGS = bfres.EXTERNAL_STRINGS_REL
VSETB_STATIC = "Effect/static.Nin_Ounce_NVN2.vsetb.byml.zs"       # field Navi's idle eset Npc_Navi_Wait_00
VSETB_DM = "Effect/Dm_Npc_Navi.Nin_Ounce_NVN2.vsetb.byml.zs"       # cutscene Navi's Npc_Navi_Wait_01
TABLE_REL = "System/Resource/ResourceSizeTable.Product.111.Nin_Ounce_NVN2.rsizetable.zs"

PROJECT, OLD, NEW = "Npc_Navi", "Npc_Navi", "Npc_NavR"     # ModelProjectName (kept), FmdbName old/new
ROW_FIELD, ROW_CUTSCENE = "Npc_Navi", "Dm_Npc_Navi"
USERS = ("Npc_Navi", "Dm_Npc_Navi")                        # ELink users: gameplay and cutscene Navi
BODY_MATERIALS = ("Mt_Body", "Mt_Body_AlphaMask")
WING_MATERIALS = ("Mt_Wings",)
FUR_MATERIALS = ("Mt_Body_AlphaMask",)    # Body_Fur_1: the alpha-tested fur shell around the body sphere
CHANNELS = ("Red", "Green", "Blue")

# ELink effects that take the preset: (RuntimeAssetName suffix, colour group). The call tables are found by the
# effect name, never by offset; EXPECT_CALLS is how many call tables (both users) name each effect in v1.1.1.
# Groups: core = the idle glow centred on her body (preset "core", else "glow"), glow = trail.
EFFECTS = [("Wait_00", "core"), ("Wait_01", "core"), ("Trail_00", "glow"), ("Talk_00", "talk"),
           ("Attention_Gimmick_00", "attention"), ("Attention_Enemy_01", "attention"),
           ("Attention_Enemy_00", "attention")]
EXPECT_CALLS = {"Wait_00": 1, "Wait_01": 1, "Trail_00": 10, "Talk_00": 2, "Attention_Gimmick_00": 4,
                "Attention_Enemy_01": 4, "Attention_Enemy_00": 4}
LEAVE_EFFECTS = ("LockOn_", "Trail_01", "Talk_01", "WaterSplash")   # for reference: never matched by EFFECTS


# ------------------------------------------------------------------ presets
def _preset(label, glow, attention, color1, emission, wings, talk=None):
    return {"label": label, "glow": dict(zip(CHANNELS, glow)), "talk": dict(zip(CHANNELS, talk or glow)),
            "attention": dict(zip(CHANNELS, attention)), "body": {"color1": color1, "emission": emission},
            "wings": wings}


def _hsv(hue, span, sat_min, val_mul, sat_mul=1.6):
    return {"mode": "hsv", "hue": float(hue), "span": float(span), "sat_mul": sat_mul, "sat_min": sat_min,
            "val_mul": val_mul, "grey_hue": float(hue)}


DARK_WINGS = {"mode": "flat", "val": 0.08}          # evenly dark grey wings (Gn0.00 emission and Emc.00), alpha kept
WHITE = (1.3, 1.1, 1.0)                              # near-white multipliers (the research's black halo values)
# White rim on the dark body (and wings): the gohst edge emission (already white, made stronger and switched on with
# p_gohst_efficiency_ratio) and the fuzz rim. Untested levers: compare the variants in game.
RIM_GOHST = {"p_gohst_efficiency_ratio": (1.0,), "p_gohst_edge_emission_color": (2.0, 2.0, 2.0)}
RIM_FUZZ = {"ns_curve_fuzz_rim_intensity": (3.0,)}


RIM_STRONG = {"p_gohst_efficiency_ratio": (1.0,), "p_gohst_edge_emission_color": (8.0, 8.0, 8.0),
              "ns_curve_fuzz_rim_intensity": (8.0,), "ns_curve_fuzz_rim_power": (2.0,)}
# Idle eset literals (Glow_Inside c0/c1, PointLight) for black-light: dark sprite, white light.
LIGHT_EDIT = {"glow_inside_c0": (0.0, 0.0, 0.0), "glow_inside_c1": (0.0, 0.0, 0.0), "point_light": (1.0, 1.0, 1.0)}


FUR_GLOW = {"ns_param_color1": (1.0, 1.0, 1.0), "ns_emission_intensity": (4.0,)}
FUR_SOFT = {"ns_param_color1": (1.0, 1.0, 1.0), "ns_emission_intensity": (2.0,), "gsys_alpha_test_ref_value": (0.3,)}
# round 5: the fur shell as an inverted-hull outline. Shell radius (LOD0 vertices, from the body's middle): 0.0430 -
# 0.0483, median 0.0456; body sphere 0.0402 - 0.0455, median 0.0430: the shell is only ~6% larger.
FUR_SHAPE, BODY_SHAPE = "Body_Fur_1__Mt_Body_AlphaMask", "Body_1__Mt_Body"
FUR_SOLID = dict(FUR_GLOW, gsys_alpha_test_ref_value=(0.0,))     # alpha test passes everywhere: a solid shell
HULL = {"alpha_value": {"Mt_Body_AlphaMask": 0.0}, "flip": (FUR_SHAPE,)}
HULL_BIG = dict(HULL, scale=(FUR_SHAPE, 1.12, BODY_SHAPE))
SHELL_BOTH = {"alpha_value": {"Mt_Body_AlphaMask": 0.0}, "face": {"Mt_Body_AlphaMask": "both"}}
WHITE_WINGS = {"mode": "flat", "val": 1.0}          # white wing textures (Gn0.00 and Emc.00), alpha kept


def _ring_light(k, centre, fringe, light):
    """idle literals giving Glow_Inside centre / fringe and PointLight these grey levels after the ELink Wait x k"""
    return {"glow_inside_c0": (centre / k,) * 3, "glow_inside_c1": (fringe / k,) * 3, "point_light": (light / k,) * 3}


def _black(label, core, rim, desc, light=False, emc_edges=False, fur=None, body_rim=False, wings=None, geom=None,
           wing_params=None):
    own_wings = wings
    wings = DARK_WINGS
    if own_wings:
        wings = own_wings
    elif light or emc_edges:
        wings = dict(DARK_WINGS, per={WING_EMC: {"mode": "black_edges", "cell_val": 0.08, "edge_val": 1.0,
                                                  "edge_px_mip0": 3}})
    p = _preset(label, WHITE, WHITE, (0.03, 0.03, 0.03), 0.0, wings)
    if light:
        p["light"] = light if isinstance(light, dict) else LIGHT_EDIT
    p["core"] = dict(zip(CHANNELS, core))
    # NB: up to round 3 the wing entries below replaced the body entries (same keys), so the rim levers only ever
    # reached Mt_Wings. Kept as is for the earlier presets (byte-identical builds); body_rim=True writes them to the
    # body materials and the wings in one entry.
    if body_rim:
        p["body"]["params"] = {k: (BODY_MATERIALS + WING_MATERIALS, v) for k, v in rim.items()}
    else:
        p["body"]["params"] = {k: (BODY_MATERIALS, v) for k, v in rim.items()}
        p["body"]["params"].update({k: (WING_MATERIALS, v) for k, v in rim.items()})
    if fur:                                 # the fur shell's own values (written after the body's, so they win there)
        p["body"]["params"].update({k: (FUR_MATERIALS, v) for k, v in fur.items()})
    if wing_params:                         # the wings' own values (after the rim, so they win there)
        p["body"]["params"].update({k: (WING_MATERIALS, v) for k, v in wing_params.items()})
    if geom:
        p["body"]["geom"] = geom
    p["desc"] = desc
    return p

# Research table (2.0 research, Navi): glow = Wait/Trail, talk = Talk_00, attention = Attention_*;
# body = Npc_NavR ns_param_color1 (RGB) and ns_emission_intensity; wings = HSV recolour of the .00 wing textures.
PRESETS = {
    "game": None,
    "red": _preset("Red", (1.0, 0.25, 0.2), (1.0, 0.3, 0.15), (0.85, 0.18, 0.15), 2.0, _hsv(355, 25, 0.55, 0.95)),
    "blue": _preset("Blue", (0.25, 0.5, 1.2), (0.25, 0.5, 1.2), (0.12, 0.32, 0.95), 2.0, _hsv(222, 24, 0.60, 0.85)),
    "purple": _preset("Purple", (0.85, 0.2, 1.1), (0.85, 0.2, 1.1), (0.55, 0.12, 0.85), 2.0,
                      _hsv(282, 24, 0.55, 0.85)),
    "yellow": _preset("Yellow", (1.3, 1.0, 0.15), (1.3, 1.0, 0.15), (0.95, 0.80, 0.12), 1.6, _hsv(50, 16, 0.55, 1.0)),
    "green": _preset("Green", (0.35, 1.1, 0.3), (0.35, 1.1, 0.3), (0.18, 0.85, 0.22), 2.0, _hsv(125, 24, 0.55, 0.9)),
    # "black" is set after BLACK_TRIALS below
}

# The black Navi's in-game rounds (a Longshot test copy, one picture sheet per round). No white
# outline around her dark body ever showed: the rim levers, the halo rings and the fur shell as an inverted hull
# all stayed invisible (round 5's black-shell-both: even the solid white shell drawn both ways left her body dark).
# What reads at night is round 5's black-glow-wings: black body, glowing white wings, a faint white light. It is
# PRESETS["black"]; the other trials stay here for tests (get_preset finds them, the window does not offer them).
BLACK_TRIALS = {
    # round 1: dark body (color1 0.03, no emission), evenly dark wings, white rim on body and wings; the idle glow on
    # her body (Wait_00/01) dimmed so it no longer covers her; trail, talk and attention stay near white.
    "black-v1": _black("Black (white outlines)", (0.15, 0.15, 0.15), dict(RIM_GOHST, **RIM_FUZZ),
                       "dark body and wings, white rim (gohst edge + fuzz rim), faint grey idle halo (Wait x0.15)"),
    "black-noglow": _black("Black, no halo", (0.0, 0.0, 0.0), dict(RIM_GOHST, **RIM_FUZZ),
                           "as black but the idle glow is off (Wait x0): only the rim, trail, talk and attention glow"),
    "black-fuzz": _black("Black, fuzz rim only", (0.15, 0.15, 0.15), RIM_FUZZ,
                         "as black but the rim comes from the fuzz rim alone (gohst left off), in case gohst "
                         "washes the body out"),
    # round 2: the rim only showed with the idle light on, and that light's eset also lays Glow_Inside over the body
    "black-light": _black("Black, white light", (2.0, 2.0, 2.0), dict(RIM_GOHST, **RIM_FUZZ),
                          "idle eset edited: Glow_Inside (the sprite over her body) off, PointLight white, Wait x2; "
                          "rim levers as black; dark Gn0, white cell edges in Emc.00", light=True),
    "black-rim": _black("Black, strong rim", (0.0, 0.0, 0.0), RIM_STRONG,
                        "as black-noglow with much stronger rim values (fuzz rim 8, rim power 2, gohst edge 8): is "
                        "there a self-lit rim at all; dark Gn0, white cell edges in Emc.00", emc_edges=True),
    # round 3: a white ring AROUND a black body. The ELink Wait multiplier k scales all three idle emitters; only
    # Glow_Inside (c0 = centre colour, c1 = fringe colour, read from vanilla: warm-white core, blue fringe; red lock-on
    # pairs) and PointLight are literals, Glow_Outside (the big halo) is not. So k sets Glow_Outside, and the
    # literals are divided by k to give Glow_Inside and the light their own strength. Body and wings as black-rim.
    "black-ring-a": _black("Black, white fringe", (0.05, 0.05, 0.05), RIM_STRONG,
                           "Wait x0.05 (Glow_Outside halo ~off); Glow_Inside centre 0, fringe 20 (= white 1.0 after "
                           "x0.05); PointLight 20 (= 1.0); body + wings as black-rim",
                           light=_ring_light(0.05, 0.0, 1.0, 1.0)),
    "black-ring-b": _black("Black, halo with dark hole", (1.0, 1.0, 1.0), RIM_STRONG,
                           "Wait x1 (Glow_Outside halo at full white); Glow_Inside centre -4 (negative: subtracts "
                           "light where it sits over the body), fringe 0; PointLight 1; body + wings as black-rim",
                           light=_ring_light(1.0, -4.0, 0.0, 1.0)),
    "black-ring-c": _black("Black, soft halo + fringe", (0.25, 0.25, 0.25), RIM_STRONG,
                           "Wait x0.25 (Glow_Outside at a quarter); Glow_Inside centre -4 (= -1 after x0.25), fringe "
                           "4 (= 1.0); PointLight 4 (= 1.0); body + wings as black-rim",
                           light=_ring_light(0.25, -1.0, 1.0, 1.0)),
    # round 4: the halo greys the body in proportion to its strength (drawn over it), the strong rim never showed.
    # Mt_Body_AlphaMask is not a second body material but the fur shell (shape Body_Fur_1, Ph_Fur_1_* bones) around
    # the sphere: lit white and emissive while Mt_Body stays black, it should read as a fuzzy white outline, densest
    # at the silhouette where the eye looks along the shell.
    "black-ring-d": _black("Black, glowing fur + body rim", (0.0, 0.0, 0.0), RIM_STRONG,
                           "black-rim (halo, Glow_Inside, light all 0), with the strong rim levers now really on the "
                           "body (gohst ratio 1, edge 8, fuzz rim 8, rim power 2) and the fur shell white and "
                           "emissive (Mt_Body_AlphaMask colour1 1.0, emission 4); the body sphere stays colour1 0.03, "
                           "emission 0", emc_edges=True, fur=FUR_GLOW, body_rim=True),
    "black-ring-e": _black("Black, bright fringe", (0.01, 0.01, 0.01), RIM_STRONG,
                           "Wait x0.01 (halo ~off); Glow_Inside centre 0, fringe 10 (literal 1000); PointLight 0; "
                           "body + wings as black-rim", light=_ring_light(0.01, 0.0, 10.0, 0.0)),
    "black-ring-f": _black("Black, glowing fur + soft halo", (0.125, 0.125, 0.125), RIM_STRONG,
                           "Wait x0.125 (half of c's halo); Glow_Inside centre 0, fringe 1 (literal 8); PointLight 0; "
                           "fur shell white, emission 2, alpha-test ref 0.5 -> 0.3 (fuller fur); rim levers on the body as d",
                           light=_ring_light(0.125, 0.0, 1.0, 0.0), fur=FUR_SOFT, body_rim=True),
    # round 5: d/e/f showed no outline (the alpha test cuts the fur to specks). The fur shell made solid (alpha test
    # value 0.5 -> 0 in the shader param and the render info) and turned inside out (every triangle's winding
    # swapped; display face stays 'front'), so only its far side is drawn and the body hides all but the rim.
    "black-hull": _black("Black, inverted-hull outline", (0.0, 0.0, 0.0), RIM_STRONG,
                         "black-rim (halo, Glow_Inside, light 0; wings as black-rim) with the fur shell solid white "
                         "(colour1 1.0, emission 4, alpha test 0) and inside out: a white outline as wide as the "
                         "shell's ~6% margin", emc_edges=True, fur=FUR_SOLID, geom=HULL),
    "black-hull-big": _black("Black, wide inverted-hull outline", (0.0, 0.0, 0.0), RIM_STRONG,
                             "as black-hull with the shell's vertices scaled x1.12 around the body's middle (shell "
                             "~1.19x the body radius; its bounding boxes/spheres grown to match)", emc_edges=True,
                             fur=FUR_SOLID, geom=HULL_BIG),
    "black-shell-both": _black("Black, solid white shell (test)", (0.0, 0.0, 0.0), RIM_STRONG,
                               "diagnostic: the solid white fur shell drawn with both faces, winding kept: if all "
                               "of Navi turns white, the shell covers the body and the hull idea holds",
                               emc_edges=True, fur=FUR_SOLID, geom=SHELL_BOTH),
    "black-glow-wings": _black("Black, glowing white wings", (0.01, 0.01, 0.01), RIM_STRONG,
                               "black-rim with white wings (Gn0.00 and Emc.00 flat white, Mt_Wings emission 0.8 -> "
                               "4) and a faint white PointLight 0.3 (literal 30 x Wait 0.01); Glow_Inside 0, halo "
                               "~off; body stays black", light=_ring_light(0.01, 0.0, 0.0, 0.3), wings=WHITE_WINGS,
                               wing_params={"ns_emission_intensity": (4.0,)}),
}
PRESETS["black"] = dict(BLACK_TRIALS["black-glow-wings"], label="Black (white glow)")

# Test only: Dark Link v4.2's red Navi with its exact numbers (only some channels set, old wing formula
# hue = 350 + 25 w, grey -> 355, S' = max(1.15 S, 0.10), V kept). Rebuilds the v4.2 files byte for byte.
TEST_PRESETS = {
    "red-v42": {"label": "Red (Dark Link v4.2)", "glow": {"Green": 0.25, "Blue": 0.2},
                "talk": {"Red": 1.0, "Green": 0.25, "Blue": 0.2}, "attention": {"Green": 0.3, "Blue": 0.15},
                "body": {"color1": (0.85, 0.18, 0.15), "emission": 2.0},
                "wings": {"mode": "hsv", "hue": 362.5, "span": 25.0, "sat_mul": 1.15, "sat_min": 0.10,
                          "val_mul": 1.0, "grey_hue": 355.0}},
}


def get_preset(preset):
    """name (PRESETS, TEST_PRESETS or BLACK_TRIALS) or a preset dict -> preset dict, None for 'game'"""
    if isinstance(preset, dict) or preset is None:
        return preset
    key = str(preset).strip().lower()
    if key in PRESETS:
        return PRESETS[key]
    if key in TEST_PRESETS:
        return TEST_PRESETS[key]
    if key in BLACK_TRIALS:
        return BLACK_TRIALS[key]
    raise NaviError("unknown Navi preset %r (choose from %s)" % (preset, ", ".join(PRESETS)))


def inputs(preset):
    """romfs paths apply() reads for this preset"""
    p = get_preset(preset)
    if p is None:
        return []
    out = [ELINK, MODEL, EXT_STRINGS, PACK, RSDB, WING_GN0, WING_EMC]
    if any(wing_cfg(p, r)["mode"] == "black_edges" for r in (WING_GN0, WING_EMC)):
        out.append(WING_GN3)
    if p.get("light"):
        out += [VSETB_STATIC, VSETB_DM]
    return out


def wing_cfg(p, rel):
    """the wing recolour settings a preset gives one wing texture"""
    return p["wings"].get("per", {}).get(rel, p["wings"])


def _get(files, rel):
    _need(rel in files, "Navi preset needs %s (not in the given files)" % rel)
    return files[rel]


# ------------------------------------------------------------------ ELink
def elink_targets(x):
    """[(effect, group, user index, call table index, paramOff)] of Navi's call tables that take the preset"""
    uis = {}
    for u in USERS:
        i = x.user_index(u)
        _need(i is not None, "the ELink file has no user %s" % u)
        uis[u] = i
    found = []
    counts = {e: 0 for e, _ in EFFECTS}
    groups = dict(EFFECTS)
    for u in USERS:
        user = x.read_user(uis[u])
        for c in user["callTables"]:
            if "params" not in c:
                continue
            ran = c["params"].get("RuntimeAssetName")
            if not isinstance(ran, str) or not ran.startswith("Npc_Navi_"):
                continue
            eff = ran[len("Npc_Navi_"):]
            if eff in groups:
                found.append((eff, groups[eff], uis[u], c["index"], c["_paramOff"]))
                counts[eff] += 1
    bad = {e: (n, EXPECT_CALLS[e]) for e, n in counts.items() if n != EXPECT_CALLS[e]}
    _need(not bad, "Navi's ELink effects are not laid out as in game v1.1.1 (found / expected call tables: %s); "
          "this game version is not supported" % bad)
    order = {e: k for k, (e, _) in enumerate(EFFECTS)}
    upos = {uis[u]: k for k, u in enumerate(USERS)}
    found.sort(key=lambda t: (order[t[0]], upos[t[2]], t[3]))      # effect order, field Navi before cutscene, ct
    return found


def group_values(p, grp):
    """{channel: value} a preset gives an ELink group ('core' falls back to 'glow')"""
    return p.get("core", p["glow"]) if grp == "core" else p[grp]


def build_elink(src, p):
    """decompressed ELink2 bytes + preset -> new bytes (records appended, Navi's call tables repointed)"""
    x = xlink2.XLink2(src)
    bits = {}
    for ch in CHANNELS:
        b = xlink2.asset_bit(x, ch)
        _need(x.asset_param_defs[b]["type"] == "Float", "asset param %s is not a Float" % ch)
        bits[ch] = b
    packed = {}
    for grp in ("core", "glow", "talk", "attention"):
        packed[grp] = {bits[ch]: (xlink2.REF_DIRECT << 24) | xlink2.direct_index(x, float(v))
                       for ch, v in group_values(p, grp).items()}
    targets = elink_targets(x)
    records, index, repoint = [], {}, {}
    for eff, grp, ui, k, off in targets:
        key = (off, tuple(sorted(packed[grp].items())))
        if key not in index:
            m, vals = xlink2.record_at(x, off)
            index[key] = len(records)
            records.append(xlink2.build_record(m, vals, packed[grp]))
        repoint[(ui, k)] = index[key]
    if sum(map(len, records)) % 8:
        # The appended block must stay a multiple of 8 bytes (the tables after it are 8-aligned) and the game packs
        # records with no gaps, so give one call table of a shared record with an odd value count its own copy:
        # every record stays in use and reads the same, only the block size parity changes.
        for r, rec in enumerate(records):
            users_of = [t for t, rr in sorted(repoint.items()) if rr == r]
            if (len(rec) - 8) // 4 % 2 and len(users_of) > 1:
                records.append(rec)
                repoint[users_of[-1]] = len(records) - 1
                break
        _need(sum(map(len, records)) % 8 == 0, "cannot keep the new ELink records a multiple of 8 bytes")
    return xlink2.append_records(src, records, repoint)


# ------------------------------------------------------------------ body
def build_navr(vdec, ext, color1, emission, params=None, geom=None):
    """vanilla Npc_Navi.Npc_Navi model -> Npc_Navi.Npc_NavR copy with the body colour.
    params: optional {param name: (materials, values)} further float writes (the first len(values) floats).
    geom: optional render-state / geometry edits (apply_geom)"""
    h = bfres.header(vdec)
    _need(h["version"] >> 16 & 255 == 10 and h["num_model"] == 1, "Navi's model is not a one-model BFRES v10")
    _need(NEW.encode() not in vdec, "%r already occurs in Navi's model" % NEW)
    end = h["reloc_table_offset"]
    fm = h["model_array"]
    _need(vdec[fm:fm + 4] == b"FMDL", "no FMDL at the model array")
    md = h["model_dict"]
    _need(struct.unpack_from("<i", vdec, md + 4)[0] == 1, "model dict does not hold one entry")
    node1 = md + 8 + 16
    mn_off = struct.unpack_from("<Q", vdec, fm + 8)[0]
    fn_off = struct.unpack_from("<Q", vdec, 0x20)[0]
    _need(bfres.pool_string(vdec, mn_off) == OLD, "model name is not %r" % OLD)
    _need(bfres.slots_u64(vdec, mn_off, end) == {fm + 8, node1 + 8},
          "fields other than the model name and its dictionary key point at %r" % OLD)
    _need(struct.unpack_from("<i", vdec, node1)[0] == bfres.ref_bit(OLD), "model dict ref bit is not the rule's")
    patches = [bfres.str_patch(vdec, mn_off, OLD, NEW)]
    if bfres.ref_bit(NEW) != bfres.ref_bit(OLD):
        patches.append({"offset": node1, "new_bytes": struct.pack("<i", bfres.ref_bit(NEW))})
    fo, fnew = "%s.%s" % (PROJECT, OLD), "%s.%s" % (PROJECT, NEW)
    _need(bfres.pool_string(vdec, fn_off) == fo, "model file name is not %r" % fo)
    _need(struct.unpack_from("<I", vdec, 0x10)[0] == fn_off + 2 and bfres.slots_u64(vdec, fn_off, end) == {0x20},
          "file name pointers are not exactly header 0x10 and 0x20")
    patches.append(bfres.str_patch(vdec, fn_off, fo, fnew))
    nb = bytearray(bfres.apply(vdec, patches))
    writes = [("ns_param_color1", BODY_MATERIALS, tuple(color1)[:3]), ("ns_emission_intensity", BODY_MATERIALS,
                                                                        (emission,))]
    writes += [(k, tuple(m), tuple(v)) for k, (m, v) in (params or {}).items()]
    for pname, mats, vals in writes:
        got = bfres.find_params(vdec, pname, ext, mats)
        _need(sorted(got) == sorted(mats), "%s not found in %s (found in %s)" % (pname, mats, sorted(got)))
        for mat, e in got.items():
            _need(e["type"].startswith("Float") and 4 * len(vals) <= e["size"], "%s %s is %s" % (mat, pname, e["type"]))
            struct.pack_into("<%df" % len(vals), nb, e["offset"], *vals)
    if geom:
        apply_geom(nb, bfres.Names(bytes(nb), ext), geom)
    out = bytes(nb)
    r = bfres.load(out, ext)
    _need(not r["problems"] and [m["name"] for m in r["models"]] == [NEW] and r["name"] == fnew,
          "the Npc_NavR copy does not read back cleanly: %s" % r["problems"])
    return out


# ------------------------------------------------------------------ model render state and geometry (round 5)
# FMAT/FSHP/FVTX/FMSH v10 offsets read from Navi's model (layouts as in bfres.py's sources): material render info
# names + types in the shader assign's list (sa+0x10, 0x10-byte entries, type byte at +8: 0 int, 1 float, 2 string,
# count u16 sa+0x48); values at *(mat+0x40), u16 value count per entry at *(mat+0x48), u16 value offset at
# *(mat+0x50); a string value is a u64 pointing at a u16 length in the string pool. Shape: mesh array +0x18 (0x38-byte
# FMSH: buffer offset u32 +0x20, primitive +0x24 (3 = triangle list), index format +0x28 (1 = u16), index count +0x2C,
# base vertex +0x30, submesh count u16 +0x34), bounding boxes +0x38 (centre, extent float3), spheres +0x40 (centre,
# radius), one per submesh plus one per mesh. FVTX 0x58 bytes: attributes +0x08 (0x10 each: name, format, offset
# u16 +0x0C, buffer u8 +0x0E), stride array +0x38, buffer offset u32 +0x48, attribute count +0x4C, buffer count
# +0x4D, vertex count u32 +0x50. Buffer data: header buffer info u32 size +4, u64 file offset +8.
def _q(b, o): return struct.unpack_from("<Q", b, o)[0]
def _u16(b, o): return struct.unpack_from("<H", b, o)[0]
def _u32(b, o): return struct.unpack_from("<I", b, o)[0]


def _model_items(b, nm, arr_off, cnt_off, size):
    fm = bfres.header(b)["model_array"]
    arr, n = _q(b, fm + arr_off), _u16(b, fm + cnt_off)
    return {nm.field(arr + size * i + 8): arr + size * i for i in range(n)}


def render_info(b, nm, mat):
    """{render info name: (type, absolute offset of the first value, value count)} of one material"""
    mats = _model_items(b, nm, 0x38, 0x6C, 0xB0)
    _need(mat in mats, "material %s not in Navi's model" % mat)
    p = mats[mat]
    sa = _q(b, _q(b, p + 0x10))
    lst, n = _q(b, sa + 0x10), _u16(b, sa + 0x48)
    vals, cnts, offs = _q(b, p + 0x40), _q(b, p + 0x48), _q(b, p + 0x50)
    return {nm.field(lst + 0x10 * k): (b[lst + 0x10 * k + 8], vals + _u16(b, offs + 2 * k), _u16(b, cnts + 2 * k))
            for k in range(n)}


def pool_ref(b, s):
    """pointer value of the string-pool entry s (offset of its u16 length)"""
    h = bfres.header(b)
    lo = h["string_pool"]
    pat = struct.pack("<H", len(s)) + s.encode() + b"\0"
    hits = [lo + i for i in _find_all(bytes(b[lo:lo + h["string_pool_size"]]), pat)]
    _need(len(hits) == 1, "string %r is %d times in the model's string pool (need exactly once)" % (s, len(hits)))
    return hits[0]


def _shape(b, nm, name):
    shapes = _model_items(b, nm, 0x28, 0x6A, 0x60)
    _need(name in shapes, "shape %s not in Navi's model" % name)
    return shapes[name]


def _buffer(b):
    bi = bfres.header(b)["buffer_info"]
    return _q(b, bi + 8), _u32(b, bi + 4)


def _meshes(b, p):
    arr = _q(b, p + 0x18)
    return [arr + 0x38 * k for k in range(b[p + 0x5B])]


def flip_winding(nb, nm, shape):
    """swap the 2nd and 3rd index of every triangle of every mesh (LOD) of a shape: what was a back face is now the
    front face, so with display_face 'front' only the inside of the shell is drawn"""
    base, size = _buffer(nb)
    p = _shape(nb, nm, shape)
    for m in _meshes(nb, p):
        off, prim, fmt, cnt = struct.unpack_from("<4I", nb, m + 0x20)
        _need(prim == 3 and fmt == 1 and cnt % 3 == 0 and off + 2 * cnt <= size,
              "%s mesh at 0x%x is not a u16 triangle list inside the buffer" % (shape, m))
        a = np.frombuffer(bytes(nb[base + off:base + off + 2 * cnt]), dtype="<u2").reshape(-1, 3)[:, [0, 2, 1]]
        nb[base + off:base + off + 2 * cnt] = a.astype("<u2").tobytes()


def _positions(b, nm, p):
    """(absolute offset of vertex 0's position, stride, vertex count) of a shape's float3 _p0"""
    vb = _u16(b, p + 0x56)
    v = _q(b, bfres.header(b)["model_array"] + 0x20) + 0x58 * vb
    _need(b[v:v + 4] == b"FVTX" and b[v + 0x4D] == 1, "vertex buffer %d is not a one-buffer FVTX" % vb)
    attrs = {nm.field(_q(b, v + 8) + 0x10 * k): _q(b, v + 8) + 0x10 * k for k in range(b[v + 0x4C])}
    _need("_p0" in attrs, "vertex buffer %d has no _p0" % vb)
    a = attrs["_p0"]
    _need(bytes(b[a + 8:a + 10]) == b"\x05\x18" and b[a + 0x0E] == 0, "vertex buffer %d _p0 is not float3" % vb)
    base, size = _buffer(b)
    off, stride, n = _u32(b, v + 0x48), _u32(b, _q(b, v + 0x38)), _u32(b, v + 0x50)
    _need(stride >= 12 and off + stride * n <= size, "vertex buffer %d lies outside the buffer" % vb)
    return base + off + _u16(b, a + 0x0C), stride, n


def scale_shape(nb, nm, shape, factor, around):
    """scale a shape's vertex positions by factor around the bounding-box middle of shape `around`'s positions;
    its bounding boxes and spheres grow so they still hold every scaled point. -> the centre used"""
    def pos(name):
        o, st, n = _positions(nb, nm, _shape(nb, nm, name))
        return o, st, n, np.array([struct.unpack_from("<3f", nb, o + st * i) for i in range(n)])
    ref = pos(around)[3]
    c = (ref.min(axis=0) + ref.max(axis=0)) / 2
    o, st, n, pts = pos(shape)
    for i, v in enumerate(c + (pts - c) * factor):
        struct.pack_into("<3f", nb, o + st * i, *v)
    p = _shape(nb, nm, shape)
    nbound = sum(_u16(nb, m + 0x34) + 1 for m in _meshes(nb, p))
    box, sph = _q(nb, p + 0x38), _q(nb, p + 0x40)
    _need(sph - box >= 0x18 * nbound, "%s bounding arrays overlap" % shape)
    grow = factor - 1.0
    for k in range(nbound):
        bc = np.array(struct.unpack_from("<3f", nb, box + 0x18 * k))
        be = np.array(struct.unpack_from("<3f", nb, box + 0x18 * k + 12))
        struct.pack_into("<3f", nb, box + 0x18 * k + 12, *(be * factor + grow * np.abs(bc - c)))
        sc = np.array(struct.unpack_from("<3f", nb, sph + 0x10 * k))
        r = struct.unpack_from("<f", nb, sph + 0x10 * k + 12)[0]
        struct.pack_into("<f", nb, sph + 0x10 * k + 12, r * factor + grow * float(np.linalg.norm(sc - c)))
    return tuple(float(x) for x in c)


def apply_geom(nb, nm, geom):
    """geom: {"face": {material: display face string}, "alpha_value": {material: float},
    "flip": [shape], "scale": (shape, factor, around shape)}; same-size writes into nb"""
    for mat, face in geom.get("face", {}).items():
        typ, off, cnt = render_info(nb, nm, mat)["gsys_render_state_display_face"]
        _need(typ == 2 and cnt == 1, "%s display face is not one string" % mat)
        struct.pack_into("<Q", nb, off, pool_ref(nb, face))
    for mat, val in geom.get("alpha_value", {}).items():
        typ, off, cnt = render_info(nb, nm, mat)["gsys_alpha_test_value"]
        _need(typ == 1 and cnt == 1, "%s alpha test value is not one float" % mat)
        struct.pack_into("<f", nb, off, val)
    for shape in geom.get("flip", ()):
        flip_winding(nb, nm, shape)
    if geom.get("scale"):
        scale_shape(nb, nm, *geom["scale"])


def build_pack(vpdec):
    """Npc_Navi actor pack -> ModelInfo FmdbName Npc_NavR (None when it already is)"""
    files = sarc.read(vpdec)
    _need(MODELINFO in files, "%s has no %s" % (PACK, MODELINFO))
    mi_b = files[MODELINFO]
    inf = byml.info(mi_b)
    mi = byml.parse(mi_b)
    _need(isinstance(mi, dict) and mi.get("ModelProjectName") == PROJECT and mi.get("FmdbName") in (OLD, NEW),
          "Navi's ModelInfo names %s / %s" % (mi.get("ModelProjectName"), mi.get("FmdbName")))
    if mi["FmdbName"] == NEW:
        return None
    mi["FmdbName"] = NEW
    files = dict(files)
    files[MODELINFO] = byml.write(mi, inf["version"], inf["endian"])
    return sarc.write(files)


def build_rsdb(d, rows_to_point):
    """ActorInfo RSDB -> the given rows' FmdbName Npc_NavR (None when nothing changes)"""
    inf = byml.info(d)
    rows = byml.parse(d)
    byid = {r.get("__RowId"): r for r in rows if isinstance(r, dict)}
    changed = False
    for rid in rows_to_point:
        r = byid.get(rid)
        _need(r is not None, "the ActorInfo table has no row %s" % rid)
        _need(r.get("ModelProjectName") == PROJECT, "row %s uses model project %r, not %s"
              % (rid, r.get("ModelProjectName"), PROJECT))
        if r.get("FmdbName") != NEW:
            r["FmdbName"] = NEW
            changed = True
    return byml.write(rows, inf["version"], inf["endian"]) if changed else None


# ------------------------------------------------------------------ idle eset (vsetb)
# Npc_Navi_Wait_00 / _01 hold three emitters: PointLight (the light she casts), Glow_Inside (the sprite over her body)
# and Glow_Outside (halo, a texture-ramp colour). The ELink multiplier scales all three, so a dark body under a white
# light needs the literals themselves. Each literal is a record [u64 param hash][u32][u32 type 0x0c0d][3 floats].
IDLE_LITERALS = {"point_light": (0.75, 0.95, 1.0), "glow_inside_c0": (1.0, 0.9, 0.7),
                 "glow_inside_c1": (0.65, 0.62, 1.0)}
FAR_GLOW_C1 = (0.6, 1.0, 0.75)      # Glow_Inside_Far: only the attention esets have it
TYPE_FLOAT3 = struct.pack("<I", 0x0C0D)   # type word before a 3-float literal
CTX = 128                           # bytes of context on each side taken from the Dm (Navi-only) vsetb
FAR_RADIUS = 0x20000


def _find_all(b, pat):
    out, i = [], b.find(pat)
    while i >= 0:
        out.append(i)
        i = b.find(pat, i + 1)
    return out


def idle_literal_offsets(static, dm):
    """{name: (static offset, dm offset)} of the idle eset literals. Dm_Npc_Navi's vsetb holds the idle eset once;
    its bytes around each literal recur in the static vsetb once for Wait_00 and once per attention eset; the
    attention copies are told apart by their Glow_Inside_Far literal nearby."""
    def near(b, o, vals):
        return all(abs(x - y) < 5e-4 for x, y in zip(struct.unpack_from("<3f", b, o), vals))

    lits = [o + 4 for o in _find_all(dm, TYPE_FLOAT3)]                      # the Dm file is small: scan it all
    far = [o + 4 for o in _find_all(static, TYPE_FLOAT3) if near(static, o + 4, FAR_GLOW_C1)]
    out = {}
    for name, vals in IDLE_LITERALS.items():
        dh = [o for o in lits if o + 12 <= len(dm) and near(dm, o, vals)]
        _need(len(dh) == 1, "Dm_Npc_Navi vsetb: %s %s found %d times (expected once)" % (name, vals, len(dh)))
        o = dh[0]
        ctx = dm[o - CTX:o + 12 + CTX]
        hits = [h + CTX for h in _find_all(static, ctx)]
        idle = [h for h in hits if not any(abs(f - h) < FAR_RADIUS for f in far)]
        _need(len(idle) == 1, "static vsetb: Navi's idle %s not found exactly once (%d copies, %d without a far "
              "glow); this game version is not supported" % (name, len(hits), len(idle)))
        out[name] = (idle[0], o)
    return out


def build_vsetbs(static, dm, light):
    """same-size literal writes in both vsetbs -> (static, dm, {name: (static offset, dm offset)})"""
    offs = idle_literal_offsets(static, dm)
    s2, d2 = bytearray(static), bytearray(dm)
    for name, vals in light.items():
        so, do = offs[name]
        struct.pack_into("<3f", s2, so, *vals)
        struct.pack_into("<3f", d2, do, *vals)
    return bytes(s2), bytes(d2), offs


# ------------------------------------------------------------------ wings
def rgb_to_hsv(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx, mn = rgb.max(-1), rgb.min(-1)
    d = mx - mn
    dd = np.where(d > 0, d, 1.0)
    h = np.where(mx == r, ((g - b) / dd) % 6.0, np.where(mx == g, (b - r) / dd + 2.0, (r - g) / dd + 4.0)) * 60.0
    h = np.where(d > 0, h, 0.0)
    s = np.where(mx > 0, d / np.where(mx > 0, mx, 1.0), 0.0)
    return h, s, mx


def hsv_to_rgb(h, s, v):
    h = (h % 360.0) / 60.0
    i = np.floor(h).astype(np.int64) % 6
    f = h - np.floor(h)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    sel = [(v, t, p), (q, v, p), (p, v, t), (p, q, v), (t, p, v), (v, p, q)]
    out = np.zeros(h.shape + (3,))
    for k, (a, b, c) in enumerate(sel):
        m = i == k
        out[m, 0], out[m, 1], out[m, 2] = a[m], b[m], c[m]
    return out


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


GREEN_C, GREEN_FULL, GREEN_ZERO = 105.0, 60.0, 110.0     # vanilla wings: green cells (w = 1) vs pink/blue (w = 0)
GREY_LO, GREY_HI = 0.05, 0.15                           # near-grey texels take grey_hue (their hue is noise)


def green_weight(h):
    dist = np.abs((h - GREEN_C + 180.0) % 360.0 - 180.0)
    return smoothstep((GREEN_ZERO - dist) / (GREEN_ZERO - GREEN_FULL))


def recolour_hsv(rgba, w):
    """uint8 RGBA -> uint8 RGBA: hue' = (hue - span/2) + span * green weight, S' = min(1, max(sat_mul S, sat_min)),
    V' = V * val_mul; alpha kept"""
    rgb = rgba[..., :3].astype(np.float64) / 255.0
    h, s, v = rgb_to_hsv(rgb)
    hue = (w["hue"] - w["span"] / 2.0) + w["span"] * green_weight(h)
    g = 1.0 - smoothstep((s - GREY_LO) / (GREY_HI - GREY_LO))
    hue = hue * (1 - g) + w["grey_hue"] * g
    s2 = np.minimum(1.0, np.maximum(s * w["sat_mul"], w["sat_min"]))
    if w["val_mul"] != 1.0:
        v = np.minimum(1.0, v * w["val_mul"])
    out = rgba.copy()
    out[..., :3] = np.clip(np.rint(hsv_to_rgb(hue % 360.0, s2, v) * 255.0), 0, 255).astype(np.uint8)
    return out


def edge_band(gn3_dec, width, height, edge_px_mip0):
    """bool (height, width): a band about edge_px_mip0 * width / gn3_width px wide on the edges of the wing cells
    (Gn3 red channel > 128), dilate xor erode at the texture's top-mip size"""
    from PIL import Image, ImageFilter
    info = bntx_load(gn3_dec)
    m0 = tex.mip_layout(info["textures"][0])[0]
    r = tex.decode_level(gn3_dec, m0)[..., 0]
    if r.shape != (height, width):
        r = np.asarray(Image.fromarray(r, "L").resize((width, height), Image.BILINEAR))
    cells = r > 128
    e = max(1, int(round(edge_px_mip0 * width / m0["w"])))
    ra, rb = (e + 1) // 2, e // 2
    im = Image.fromarray(cells.astype(np.uint8) * 255)
    dil = np.asarray(im.filter(ImageFilter.MaxFilter(2 * ra + 1))) > 127
    ero = np.asarray(im.filter(ImageFilter.MinFilter(2 * rb + 1))) > 127 if rb else cells
    return dil & ~ero, cells


def bntx_load(data):
    from .lib import bntx
    info = bntx.load(data)
    _need(not info["problems"] and len(info["textures"]) == 1, "texture problems: %s" % info["problems"])
    return info


def recolour_black(rgba, band_frac, w):
    """uint8 RGBA -> grey: cell_val everywhere, edge_val on the edge band (band_frac: share of band per texel)"""
    v = w["cell_val"] + (w["edge_val"] - w["cell_val"]) * band_frac
    out = rgba.copy()
    out[..., :3] = np.clip(np.rint(v * 255.0), 0, 255).astype(np.uint8)[..., None]
    return out


def build_wing(vdec, w, gn3_dec=None, report=None):
    """decompressed wing BNTX -> recoloured BNTX (every mip)"""
    from PIL import Image
    if w["mode"] == "hsv":
        def fn(level, img):
            return recolour_hsv(img, w)
    elif w["mode"] == "flat":
        def fn(level, img):
            out = img.copy()
            out[..., :3] = int(round(w["val"] * 255))
            return out
    elif w["mode"] == "black_edges":                 # first black try: speckles in game (Gn0 is no wing shape)
        _need(gn3_dec is not None, "the black wings need %s" % WING_GN3)
        t = bntx_load(vdec)["textures"][0]
        band, _ = edge_band(gn3_dec, t["width"], t["height"], w["edge_px_mip0"])
        band_f = Image.fromarray(band.astype(np.float32), "F")

        def fn(level, img):
            hh, ww = img.shape[:2]
            frac = np.asarray(band_f if (ww, hh) == band_f.size else band_f.resize((ww, hh), Image.BOX),
                              dtype=np.float64)
            return recolour_black(img, np.clip(frac, 0.0, 1.0), w)
    else:
        raise NaviError("unknown wing mode %r" % w["mode"])
    new, rep = tex.recolour_texture(vdec, fn)
    if report is not None:
        report.extend(rep)
    return new


# ------------------------------------------------------------------ apply
def apply(files, preset, cutscene_body=False, report=None):
    """files: {romfs path (as in the romfs, with .zs): decompressed bytes}; edited in place.
    preset: a PRESETS/TEST_PRESETS name or a preset dict. cutscene_body: also point the Dm_Npc_Navi ActorInfo row
    at Npc_NavR (untested in game): cutscene Navi then shows the coloured gameplay body instead of her own detailed
    cutscene model (Npc_Navi.Dm_Npc_Navi, same skeleton, hair materials); her wings take the preset either way. report: optional dict, filled with details. -> changed or added paths."""
    p = get_preset(preset)
    if p is None:
        return []
    missing = [r for r in inputs(p) if r not in files]
    _need(not missing, "Navi preset needs these romfs files: %s" % ", ".join(missing))
    rep = report if report is not None else {}
    changed = []
    # ELink
    files[ELINK] = build_elink(files[ELINK], p)
    changed.append(ELINK)
    # body
    ext = bfres.external_table(files[EXT_STRINGS])
    files[MODEL_NEW] = build_navr(files[MODEL], ext, p["body"]["color1"], p["body"]["emission"],
                                  p["body"].get("params"), p["body"].get("geom"))
    changed.append(MODEL_NEW)
    npack = build_pack(files[PACK])
    if npack is not None:
        files[PACK] = npack
        changed.append(PACK)
    nrsdb = build_rsdb(files[RSDB], [ROW_FIELD] + ([ROW_CUTSCENE] if cutscene_body else []))
    if nrsdb is not None:
        files[RSDB] = nrsdb
        changed.append(RSDB)
    # wings
    for rel in (WING_GN0, WING_EMC):
        lv = []
        files[rel] = build_wing(files[rel], wing_cfg(p, rel), files.get(WING_GN3), lv)
        rep.setdefault("wings", {})[rel] = lv
        changed.append(rel)
    # idle eset literals (black-light)
    if p.get("light"):
        files[VSETB_STATIC], files[VSETB_DM], rep["light"] = build_vsetbs(files[VSETB_STATIC], files[VSETB_DM],
                                                                          p["light"])
        changed += [VSETB_STATIC, VSETB_DM]
    rep["changed"] = list(changed)
    return changed


# ------------------------------------------------------------------ CLI
def read_romfs(romfs, rels, dicts):
    out, raw = {}, {}
    for rel in rels:
        p = os.path.join(romfs, *rel.split("/"))
        _need(os.path.isfile(p), "%s not found in %s" % (rel, romfs))
        with open(p, "rb") as f:
            raw[rel] = f.read()
        out[rel] = zs.decompress(raw[rel], dicts)
    return out, raw


def size_entries(romfs, results, vanilla_dec):
    """{key: (entry, rule)} for the shipped files (ootmod computes its own when packing; these are for reference)"""
    tbl = Restbl.load(os.path.join(romfs, *TABLE_REL.split("/")))
    out = {}
    for rel, (dec_len, _raw) in results.items():
        key = Restbl.key(rel)
        ve = tbl.get(rel)
        vd = vanilla_dec.get(rel)
        if vd is None:
            e = estimate.estimate(key, dec_len)
            rule = "new path: " + estimate.rule_text(key)
        else:
            e = estimate.estimate(key, dec_len, vd, ve)
            rule = estimate.rule_text(key)
        out[key] = (e, rule)
    return out


def build_folder(romfs, preset, out_dir, cutscene_body=False, overwrite=False, log=print):
    p = get_preset(preset)
    if p is None:
        log("preset game: Navi stays as in the game, nothing to write")
        return {}
    dicts = zs.load_dicts(romfs)
    need_rels = inputs(p)
    files, raw = read_romfs(romfs, need_rels, dicts)
    vanilla_dec = {r: len(d) for r, d in files.items()}
    if os.path.isdir(out_dir) and os.listdir(out_dir) and not overwrite:
        raise NaviError("%s is not empty (pass --overwrite to replace the files this tool writes)" % out_dir)
    rep = {}
    changed = apply(files, p, cutscene_body=cutscene_body, report=rep)
    results = {}
    manifest = []
    for rel in changed:
        ref = raw.get(rel) or raw[MODEL]            # a new file follows the frame of the file it was copied from
        comp = zs.compress_like(files[rel], ref, dicts)
        _need(zs.frame_ok(comp, ref) and zs.decompress(comp, dicts) == files[rel], "%s: zstd frame check failed" % rel)
        dst = os.path.join(out_dir, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(comp)
        results[rel] = (len(files[rel]), comp)
        if rel in raw:
            manifest.append((rel, len(raw[rel]), hashlib.sha256(raw[rel]).hexdigest()))
        log("  wrote %-45s %9d B (decompressed %d B)" % (rel, len(comp), len(files[rel])))
    entries = size_entries(romfs, results, vanilla_dec)
    with open(os.path.join(out_dir, "MANIFEST.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("path\tbytes\tsha256 (copied from the game romfs, unchanged)\n")
        for rel, n, h in manifest:
            f.write("%s\t%d\t%s\n" % (rel, n, h))
    with open(os.path.join(out_dir, "SIZES.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("key\tentry\n")
        f.write("# Navi preset %s: no in-pack file changes size, so ootmod needs no extra entry here.\n" % p["label"])
        f.write("# Size-table entries of the shipped files (ootmod pack computes these itself; listed for reference,\n")
        f.write("# as comments because a key that has its own file must not be listed):\n")
        for key, (e, rule) in sorted(entries.items()):
            f.write("# %s\t%d\t(%s)\n" % (key, e, rule))
    for key, (e, rule) in sorted(entries.items()):
        log("  size-table entry %-60s %9d  (%s)" % (key, e, rule))
    return {"changed": changed, "entries": entries, "report": rep}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m ootmods.look.navi", description="Build Navi's colour files.")
    ap.add_argument("--romfs", required=True, help="the game's own romfs folder (read only)")
    ap.add_argument("--preset", required=True, help="one of: " + ", ".join(PRESETS))
    ap.add_argument("--out", required=True, help="output folder (romfs layout, packs with 'ootmod pack')")
    ap.add_argument("--cutscene-body", action="store_true",
                    help="also give cutscene Navi (Dm_Npc_Navi) the coloured body (untested in game)")
    ap.add_argument("--overwrite", action="store_true", help="write into a folder that already holds files")
    a = ap.parse_args(argv)
    if a.preset.strip().lower() not in PRESETS:
        ap.error("unknown preset %r (choose from %s)" % (a.preset, ", ".join(PRESETS)))
    try:
        build_folder(a.romfs, a.preset, a.out, a.cutscene_body, a.overwrite)
    except (NaviError, zs.ZsError, xlink2.XLinkWriteError, bfres.BfresError, tex.TexError) as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
