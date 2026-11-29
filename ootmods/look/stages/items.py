# Look stage items: Dark Link's other items, masks and child gear in dark grey. Part of OoT Remake Mods.
"""Look 2.1: every held, used or worn item that no earlier stage
darkens gets the gear_tex treatment (lib/tone: grey * k * tint, mean sRGB luminance 0.16, k shipped as asserts,
every mip at least tone.MIN_PSNR; lib/darken does the texture work). Emissive maps (_Emm/_Emc) are never touched.
Three routes, picked by who else uses the texture (research share.json / texindex_models.json):
  A  in place: the texture is used only by Link's item models (and their shop / pouch copies of the same model):
     Tex/<name>.bntx.zs recoloured under its own name. ASTC through astc_encoder; BC1 through Pillow (DXT1).
  B  a dark copy: an NPC or a scene model shares the texture, Link's item model does not share its MODEL file:
     Tex/Dk_<name>.bntx.zs (same-length name, the BNTX name renamed too) plus same-length texture-reference
     renames in Link's item models only. The NPC / shop / scenery models keep the vanilla texture.
  C  a dark model: the model file itself is shared (the Deku Shield: shop, chest, NPC rows): a copy
     Model/Weapon_Shield_Deku.Weapon_Shield_Dark.bfres.zs (same project, the fracture model stays where it is),
     a NEW ModelInfo in Link's shield pack (the inner path is shared by other packs), its ActorParam ModelInfoRef and
     the ActorInfo row's FmdbName. The new ModelInfo is the game's own Deku Shield ModelInfo with FmdbName
     Weapon_Shield_Dark; FmdbName and ModelProjectName are no longer one shared string, so it has 208 bytes (the
     game's has 184). Its pack-inner size-table entry follows the game's rule for ModelInfo files, ceil32(size) +
     5192 = 5416; apply() checks that the rule gives the game's own 5384 for the 184-byte file. A short entry crashes
     the game when the shield loads: the ocarina's 5320 (96 bytes short) did.
Bottle glass keeps its alpha (the recolour never changes alpha), so it stays see-through, only smoky.
Mt_Item_EyeDrop_Alb: its 4x4 mips (levels 7+) fail the alpha PSNR gate after ASTC_10x8 encoding (34.3 dB), so those
mips keep their vanilla bytes (the original alpha); every mip of 8x8 texels or more passes the gate.
"""
import importlib
import struct

from ..entries import TABLE_REL
from ..lib import bfres, bntx, byml, darken, rsdb, sarc, tex, tone
from ..lib.restbl import Restbl
from ..stage import ACTORINFO, LookError, MissingDependency
from . import ocarina

NAME = "items"
NEEDS = ("numpy", "PIL", "astc_encoder", "texture2ddecoder")
MI = ocarina.MI
AP = ocarina.AP
# the game's size-table rule for actor-pack ModelInfo files (fitted on every vanilla actor pack: 93% follow it, the
# others carry more content and have a higher constant): entry = ceil32(decompressed size) + MI_CONST
MI_CONST = 5192
# the new Deku Shield ModelInfo's pack-inner entry by that rule (208 bytes); apply() checks that the rule gives the
# game's own entry (5384) for the 184-byte ModelInfo it copies, and that the new file still comes to EXTRA_ENTRY
EXTRA_ENTRY = 5416
EXTRA_RULE = ("new actor-pack ModelInfo: the game's rule for ModelInfo entries, ceil32(size) + 5192 (5416 for its "
              "208 bytes; the game's 184-byte Deku Shield ModelInfo has 5384)")


def mi_entry(n):
    """the game's size-table entry for an actor-pack ModelInfo of n decompressed bytes"""
    return ((n + 31) & ~31) + MI_CONST



# ---------------------------------------------------------------- route A: (texture, k)
INPLACE = (
    # the Kokiri Sword, its sheath and young Link's gear
    ("Mt_Weapon_Sword_Kokiri_Alb", 0.158414),
    ("Mt_Weapon_Sheath_Kokiri_Alb", 0.335746),
    ("Mt_Weapon_Range_SlingShot_Alb", 0.131298),
    ("Mt_Item_DekuSeed_Alb", 0.091295),
    ("Mt_Item_Boomerang_Alb", 0.146312),
    ("Mt_Item_Ocarina_Fairy_Alb.00", 0.158392),
    ("Mt_Body_Item_OcarinaHolder_Fairy_Alb", 0.351675),
    ("Mt_Item_Gauntlet_Goron_Alb", 0.057420),
    # masks without an NPC copy of their texture
    ("Mt_Mask_Armor_Child_Mask_Goron_Alb", 0.105933),
    ("Mt_Mask_Armor_Child_Mask_Zora_Alb", 0.078662),
    ("Mt_Mask_Armor_Child_Mask_Truth_Alb", 0.100510),
    ("Mt_Body_Armor_Child_Mask_Gerudo_Alb", 0.175948),
    ("Armor_Child_Mask_Amiibo0_Alb", 0.098865),
    ("Armor_Child_Mask_Amiibo1_Alb", 0.078623),
    # bow, arrows, quiver
    ("Mt_Weapon_Range_Bow_Alb", 0.183535),
    ("Mt_Item_Arrow_Normal_Alb", 0.160930),
    ("Mt_Item_Arrow_Fire_Alb", 0.116032),
    ("Mt_Item_Arrow_Ice_Alb", 0.081923),
    ("Mt_Item_Arrow_Light_Alb", 0.061080),
    ("Quiver_001_Arrow_Alb", 0.122544),
    ("Quiver_001_Leather_Alb", 0.496268),
    # tools
    ("Mt_Body_Item_Hookshot_Alb", 0.140015),
    ("Mt_Chain_Transparent_Alb", 0.090316),
    ("Mt_Item_Hammer_Alb", 0.119084),
    ("Mt_GlassTruth_Item_GlassTruth_Alb", 0.126878),
    ("Mt_Obj_DekuNut_Alb", 0.203921),
    ("Mt_Item_DekuStick_Alb", 0.226262),
    ("Mt_Item_MagicBean_Alb", 0.065511),
    ("Mt_Item_FishingRod_Alb", 0.155404),
    ("Mt_Item_Lure_Alb", 0.109450),
    ("Mt_Item_Lure_Sinking_Alb", 0.088395),
    ("Mt_Item_AgonyStone_Alb", 0.103841),
    ("Mt_Item_Scale_Silver_Alb", 0.094798),
    ("Mt_Item_Scale_Gold_Alb", 0.081471),
    # trade and quest items
    ("Mt_Item_WeirdEgg_Alb", 0.052524),
    ("Mt_Item_ZeldaLetter_Alb", 0.048054),
    ("Mt_Item_PocketCucco_Body_Alb.00", 0.079677),
    ("Mt_Item_OddMushroom_Alb", 0.166625),
    ("Mt_Item_OddPowder_Alb", 0.095592),
    ("Mt_Item_PoacherSaw_Alb", 0.171692),
    ("Mt_Item_Prescription_Alb", 0.061016),
    ("Mt_Item_EyeballFrog_Alb", 0.100730),
    ("Mt_Item_EyeDrop_Alb", 0.123220),
    ("Mt_Item_ClaimCheck_Alb", 0.234173),
    ("Mt_Item_Bottle_Letter_Alb", 0.106610),
)
TINY_KEEP = frozenset({"Mt_Item_EyeDrop_Alb"})

# ---------------------------------------------------------------- route B: (texture, dark copy, k, Link's models)
_BOTTLES = ("Item_Bottle.Item_Bottle", "Item_Bottle.Item_Bottle_Pouch", "Item_Bottle_Bug.Item_Bottle_Bug",
            "Item_Bottle_Fairy.Item_Bottle_Fairy", "Item_Bottle_Fairy.Item_Bottle_Fairy_Pouch",
            "Item_Bottle_Fish.Item_Bottle_Fish", "Item_Bottle_HalfMilk.Item_Bottle_HalfMilk",
            "Item_Bottle_Letter.Item_Bottle_Letter", "Item_Bottle_Poe.Item_Bottle_Poe",
            "Item_Bottle_Poe.Item_Bottle_Poe_Pouch", "Item_Bottle_RedPotion.Item_Bottle_RedPotion")
COPIES = (
    ("Mt_Body_Armor_Child_Mask_Keaton_Alb", "Dk_Body_Armor_Child_Mask_Keaton_Alb", 0.205836,
     ("Armor_Child_Mask_Keaton.Armor_Child_Mask_Keaton",)),
    ("Mt_Mask_Armor_Child_Mask_Skull_Alb", "Dk_Mask_Armor_Child_Mask_Skull_Alb", 0.078740,
     ("Armor_Child_Mask_Skull.Armor_Child_Mask_Skull",)),
    ("Mt_Body_Armor_Child_Mask_Spooky_Alb", "Dk_Body_Armor_Child_Mask_Spooky_Alb", 0.397391,
     ("Armor_Child_Mask_Spooky.Armor_Child_Mask_Spooky",)),
    ("Mt_Body_Armor_Child_Mask_Bunny_Alb", "Dk_Body_Armor_Child_Mask_Bunny_Alb", 0.080399,
     ("Armor_Child_Mask_Bunny.Armor_Child_Mask_Bunny",)),
    ("Mt_Item_Bombchu_Alb", "Dk_Item_Bombchu_Alb", 0.149915, ("Item_Bombchu.Item_Bombchu",)),
    ("Mt_Item_Bottle_Alb", "Dk_Item_Bottle_Alb", 0.124908, _BOTTLES),
    ("Mt_Obj_Bomb_Alb", "Dk_Obj_Bomb_Alb", 0.297015, ("Item_BombBag_Small.Item_BombBag_Small",)),
)

# ---------------------------------------------------------------- route C: the Deku Shield
DEKU = {"actor": "Weapon_Shield_Deku", "project": "Weapon_Shield_Deku", "model": "Weapon_Shield_Deku",
        "dark": "Weapon_Shield_Dark", "tex": ("Mt_Body_Weapon_Shield_Deku_Alb", "Dk_Body_Weapon_Shield_Deku_Alb"),
        "k": 0.219051, "mi_old": MI % "Weapon_Shield_Deku", "mi_new": MI % "Weapon_Shield_Dark",
        "ap": AP % "Weapon_Shield_Deku", "row": "Weapon_Shield_Deku"}

# what stays vanilla on purpose (the report lists it)
LEFT_VANILLA = (
    "Mt_Item_Bottle_Label_Alb: the milk label, shared with the NPC milk bottle (Npc_Equipment_017)",
    "Item_Bottle_Milk.Item_Bottle_Milk: the full milk bottle model, shared with Npc_Equipment_017",
    "Item_Bottle.Item_Bottle_Zora: the Zora NPC's bottle (Npc_Equipment_020)",
    "Obj_Bomb.Obj_Bomb / Mt_Obj_Bomb_Alb on the bomb itself: shared with Npc_Hylia_ImperialSoldier_Bomb",
    "Angin_Tile_A_Alb on the fairy ocarina holder strap: shared with Mido and the tunic objects",
    "Weapon_Shield_Deku.Weapon_Shield_Deku_fracture: the burning Deku Shield's pieces",
    "the _NPC and _Shop mask models of Keaton, Skull, Spooky and Bunny",
    "bottle contents (fairy, fish, bug, poe, potions, milk) and every emissive map",
)


def model_rel(name):
    return "Model/%s.bfres.zs" % name


def tex_rel(name):
    return "Tex/%s.bntx.zs" % name


def pack_rel(actor):
    return "Pack/Actor/%s.pack.zs" % actor


def _deku_vanilla_model():
    return model_rel("%s.%s" % (DEKU["project"], DEKU["model"]))


def _deku_dark_model():
    return model_rel("%s.%s" % (DEKU["project"], DEKU["dark"]))


INPUTS = tuple(tex_rel(n) for n, _k in INPLACE) \
    + tuple(r for old, _new, _k, models in COPIES for r in (tex_rel(old),) + tuple(model_rel(m) for m in models)) \
    + (_deku_vanilla_model(), tex_rel(DEKU["tex"][0]), pack_rel(DEKU["actor"]), ACTORINFO, TABLE_REL)

# every file this stage writes (tests and the owners check)
OUTPUTS = tuple(tex_rel(n) for n, _k in INPLACE) \
    + tuple(r for _old, new, _k, models in COPIES for r in (tex_rel(new),) + tuple(model_rel(m) for m in models)) \
    + (_deku_dark_model(), tex_rel(DEKU["tex"][1]), pack_rel(DEKU["actor"]), ACTORINFO)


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


def _dark(ctx, rel, k, label, **kw):
    try:
        return darken.dark_tex(ctx.vanilla(rel), k, label, **kw)
    except _ERRORS as e:
        _fail(rel, e)


def _retex_model(ctx, name, texmap):
    """Link's model `name` with its references to texmap's keys moved to the dark copies"""
    rel = model_rel(name)
    _fresh(ctx, rel)
    vdec = ctx.vanilla(rel)
    try:
        patches, found = darken.tex_ref_patches(vdec, texmap, rel)
        _need(found == sorted(texmap), rel, "references %s, expected %s" % (found, sorted(texmap)))
        ndec = bfres.apply(vdec, patches)
        nbytes = darken.check_tex_renamed(vdec, ndec, texmap, rel)
    except _ERRORS as e:
        _fail(rel, e)
    return rel, ndec, nbytes


def _deku_model(ctx):
    vrel, nrel = _deku_vanilla_model(), _deku_dark_model()
    vdec = ctx.vanilla(vrel)
    texmap = {DEKU["tex"][0]: DEKU["tex"][1]}
    try:
        patches = ocarina.model_patches(vdec, DEKU["model"], DEKU["dark"], texmap, vrel, project=DEKU["project"])
        ndec = bfres.apply(vdec, patches)
        orig, mod = bfres.load(vdec), bfres.load(ndec)
        err, _warn = bfres.lint(orig, mod)
    except (LookError,) + _ERRORS as e:
        _fail(vrel, e)
    _need(not mod["problems"], nrel, "problems %s" % mod["problems"])
    _need([m["name"] for m in mod["models"]] == [DEKU["dark"]], nrel, "model name not renamed")
    want_tex = [[texmap.get(x, x) for x in m["textures"]] for m in orig["models"][0]["materials"]]
    _need([m["textures"] for m in mod["models"][0]["materials"]] == want_tex, nrel, "texture list")
    _need(err == ["model names %s -> %s" % ([DEKU["model"]], [DEKU["dark"]])], nrel, "lint errors %s" % err)
    return nrel, ndec, len(patches)


def _deku_pack(ctx):
    rel = pack_rel(DEKU["actor"])
    _fresh(ctx, rel)
    dec = ctx.vanilla(rel)
    try:
        files = rsdb.read_pack(dec)
        _need(DEKU["ap"] in files and DEKU["mi_old"] in files, rel, "expected inner files missing")
        _need(DEKU["mi_new"] not in files, rel, "the new ModelInfo path is already in the pack")
        old_mi = byml.parse(files[DEKU["mi_old"]])
        _need(isinstance(old_mi, dict) and old_mi.get("FmdbName") == DEKU["model"]
              and old_mi.get("ModelProjectName") == DEKU["project"]
              and set(old_mi) == {"FmdbName", "ModelProjectName", "DebugModelScale"}, rel, "ModelInfo %r" % old_mi)
        old_ref = byml.parse(files[DEKU["ap"]])["Components"].get("ModelInfoRef")
        _need(old_ref == "?" + DEKU["mi_old"], rel, "ModelInfoRef %r" % old_ref)
        inf = byml.info(files[DEKU["mi_old"]])
        value = dict(old_mi, FmdbName=DEKU["dark"])
        mi_bytes = byml.write(value, inf["version"], inf["endian"])
        _need(byml.parse(mi_bytes) == value, rel, "new ModelInfo")
        sizes = (len(files[DEKU["mi_old"]]), len(mi_bytes))
        edits ={DEKU["mi_new"]: {"$file": mi_bytes},
                 DEKU["ap"]: {"$ops": [{"op": "set", "path": "/Components/ModelInfoRef",
                                        "value": "?" + DEKU["mi_new"]}]}}
        new, rep = rsdb.edit_pack(dec, edits)
        back = rsdb.read_pack(new)
    except (rsdb.RsdbError, byml.BymlError, sarc.SarcError, KeyError, TypeError) as e:
        _fail(rel, e)
    _need(rep == {"added": [DEKU["mi_new"]], "edited": [DEKU["ap"]], "kept": []}, rel, "edit result %s" % rep)
    _need(all(back[n] == files[n] for n in files if n != DEKU["ap"]), rel, "other inner files changed")
    return rel, new, sizes


def apply(ctx, opts):
    precheck()
    news = [tex_rel(new) for _o, new, _k, _m in COPIES] + [tex_rel(DEKU["tex"][1]), _deku_dark_model()]
    for rel in news:
        _need(not ctx.exists(rel), rel, "the game already has this file")
        _fresh(ctx, rel)
    out, rep_a, rep_b = [], {}, {}
    # A: in place
    for name, k in INPLACE:
        rel = tex_rel(name)
        _fresh(ctx, rel)
        new, r = _dark(ctx, rel, k, name, tiny_keep=name in TINY_KEEP)
        ctx.put(rel, new, NAME)
        out.append(rel)
        rep_a[name] = r
    # B: dark copies + reference renames in Link's models
    for old, newn, k, models in COPIES:
        trel = tex_rel(newn)
        new, r = _dark(ctx, tex_rel(old), k, old, rename=(old, newn))
        ctx.put(trel, new, NAME)
        out.append(trel)
        r["models"] = {}
        for m in models:
            mrel, mdec, nb = _retex_model(ctx, m, {old: newn})
            ctx.put(mrel, mdec, NAME)
            out.append(mrel)
            r["models"][m] = nb
        rep_b[newn] = r
    # C: the Deku Shield
    nrel, ndec, npatch = _deku_model(ctx)
    ctx.put(nrel, ndec, NAME)
    out.append(nrel)
    old, newn = DEKU["tex"]
    trel = tex_rel(newn)
    tdec, trep = _dark(ctx, tex_rel(old), DEKU["k"], old, rename=(old, newn))
    ctx.put(trel, tdec, NAME)
    out.append(trel)
    prel, pdec, (mi_old_len, mi_new_len) = _deku_pack(ctx)
    ctx.put(prel, pdec, NAME)
    out.append(prel)
    try:
        vrows = rsdb.Rows(ctx.vanilla(ACTORINFO))
        rows = rsdb.Rows(ctx.load(ACTORINFO))
        v = vrows.row(DEKU["row"])
        _need(v.get("FmdbName") == DEKU["model"] and v.get("ModelProjectName") == DEKU["project"], ACTORINFO,
              "vanilla row names")
        _need(byml.same(rows.row(DEKU["row"]), v), ACTORINFO, "row %s is not vanilla before this stage" % DEKU["row"])
        rows.row(DEKU["row"])["FmdbName"] = DEKU["dark"]
        new = rows.write()
    except rsdb.RsdbError as e:
        _fail(ACTORINFO, e)
    ctx.put(ACTORINFO, new, NAME)
    out.append(ACTORINFO)
    own = Restbl.parse(ctx.vanilla(TABLE_REL)).get(Restbl.key(DEKU["mi_old"]))
    _need(own == mi_entry(mi_old_len), TABLE_REL, "the game's entry for %s is %r, but the ModelInfo rule gives %d for "
          "its %d bytes" % (DEKU["mi_old"], own, mi_entry(mi_old_len), mi_old_len))
    _need(mi_entry(mi_new_len) == EXTRA_ENTRY, prel, "the new ModelInfo has %d bytes: the rule gives %d, EXTRA_ENTRY "
          "is %d" % (mi_new_len, mi_entry(mi_new_len), EXTRA_ENTRY))
    ctx.extra(DEKU["mi_new"], EXTRA_ENTRY, EXTRA_RULE, NAME)
    ctx.report[NAME] = {
        "in_place": rep_a, "copies": rep_b,
        "deku_shield": {"model": nrel, "patches": npatch, "texture": trel, "k": trep["k"],
                        "min_psnr_rgb": trep["min_psnr_rgb"], "pack": prel, "row": DEKU["row"]},
        "eyedrop": "mips under 8x8 that fail the PSNR gate keep their vanilla bytes (original alpha): levels %s"
                   % rep_a["Mt_Item_EyeDrop_Alb"]["kept_vanilla_mips"],
        "left_vanilla": list(LEFT_VANILLA), "luma_target": tone.TARGET}
    return out
