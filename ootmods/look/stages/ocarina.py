# Look stage ocarina: a dark Ocarina of Time (and leather holder) on Dark Link's body. Part of OoT Remake Mods.
"""Port of the Dark Link recipe v4/ocarina/build.py + spec.py (+ the geometry reader's layout checks), design 6.4.

For each part (the ocarina, its holder):
  - a new model: the vanilla model with same-length renames of its file name, model name (FMDL +8 and the model
    dictionary key) and albedo texture reference, plus the dictionary reference bit when it changes
  - a new albedo texture: the vanilla one with its name renamed (the dictionary bit must stay) and every mip
    recoloured dark (lib/tone, target 0.16; the k values are asserts within 1e-6)
  - the actor pack: the ocarina's ModelInfo path is shared by other packs, so a NEW ModelInfo file is added and only
    its own ActorParam points at it; the holder's ModelInfo is its own and is edited in place
  - its ActorInfo row: FmdbName and ModelProjectName -> the dark model
The new ModelInfo inside the pack gets a pack-inner size-table entry of 5320 (our estimate, the same as the game's
actor-pack ModelInfo entries). No Pillow here: the recipe used it only for previews.
"""
import importlib
import struct

import numpy as np

from ..lib import bfres, bntx, byml, rsdb, sarc, tex, tone
from ..stage import ACTORINFO, LookError, MissingDependency

NAME = "ocarina"
NEEDS = ("numpy", "astc_encoder", "texture2ddecoder")
MI = "Component/ModelInfo/%s.engine__component__ModelInfo.bgyml"
AP = "Actor/%s.engine__actor__ActorParam.bgyml"
EXTRA_ENTRY = 5320
EXTRA_RULE = "new actor-pack ModelInfo: the game's own ModelInfo entry (5320)"
PARTS = (
    {"key": "ocarina", "actor": "Item_Ocarina_Time", "model": "Item_Ocarina_Time", "dark": "Item_Ocarina_Dark",
     "tex": ("Mt_Item_Ocarina_Time_Alb", "Mt_Item_Ocarina_Dark_Alb"), "k": 0.218345,
     "mode": "new_modelinfo", "mi_old": MI % "Item_Ocarina_Time", "mi_new": MI % "Item_Ocarina_Dark",
     "ap": AP % "Item_Ocarina_Time", "row": "Item_Ocarina_Time"},
    {"key": "holder", "actor": "Item_Ocarina_Time_Holder", "model": "Item_OcarinaHolder_Time",
     "dark": "Item_OcarinaHolder_Dark", "tex": ("Mt_Body_Item_OcarinaHolder_Time_Alb",
                                                "Mt_Body_Item_OcarinaHolder_Dark_Alb"), "k": 0.386119,
     "mode": "edit_modelinfo", "mi_old": MI % "Item_Ocarina_Time_Holder",
     "ap": AP % "Item_Ocarina_Time_Holder", "row": "Item_Ocarina_Time_Holder"},
)


def model_rel(name):
    return "Model/%s.%s.bfres.zs" % (name, name)


def tex_rel(name):
    return "Tex/%s.bntx.zs" % name


def pack_rel(actor):
    return "Pack/Actor/%s.pack.zs" % actor


INPUTS = tuple(r for p in PARTS for r in (model_rel(p["model"]), tex_rel(p["tex"][0]), pack_rel(p["actor"]))) \
    + (ACTORINFO,)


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


def _u16(b, o): return struct.unpack_from("<H", b, o)[0]
def _u32(b, o): return struct.unpack_from("<I", b, o)[0]
def _i32(b, o): return struct.unpack_from("<i", b, o)[0]
def _u64(b, o): return struct.unpack_from("<Q", b, o)[0]


# ---------------------------------------------------------------------------------------------- model copy
def model_patches(vdec, old, new, texmap, rel, project=None):
    """patches turning model `old` into `new` with the albedo references renamed; every pointer slot to each
    renamed string must be one we know about. project: the model project when it is not the model's own name
    (file name project.old -> project.new; default old.old -> new.new)"""
    h = bfres.header(vdec)
    _need(vdec[:4] == b"FRES" and h["version"] == 0x000A0400, rel, "not a BFRES v10.4")
    _need(h["file_size"] == len(vdec) and h["num_model"] == 1, rel, "size/model count")
    end = h["reloc_table_offset"]
    _need(new.encode() not in vdec, rel, "%r already occurs" % new)
    for nt in texmap.values():
        _need(nt.encode() not in vdec, rel, "%r already occurs" % nt)
    patches = []
    fn_off = _u64(vdec, 0x20)
    _need(_u32(vdec, 0x10) == fn_off + 2, rel, "header 0x10 does not point at the file name")
    _need(bfres.slots_u64(vdec, fn_off, end) == {0x20}, rel, "file name slots")
    pj_old, pj_new = (old, new) if project is None else (project, project)
    patches.append(bfres.str_patch(vdec, fn_off, "%s.%s" % (pj_old, old), "%s.%s" % (pj_new, new)))
    fm = _u64(vdec, 0x28)
    _need(vdec[fm:fm + 4] == b"FMDL", rel, "no FMDL")
    mn_off = _u64(vdec, fm + 8)
    md = _u64(vdec, 0x30)
    _need(_i32(vdec, md + 4) == 1, rel, "model dict count %d" % _i32(vdec, md + 4))
    node1 = md + 8 + 16
    _need(_u64(vdec, node1 + 8) == mn_off, rel, "dict key is not the model name")
    _need(_i32(vdec, node1) == bfres.ref_bit(old), rel, "dict bit %d != %d" % (_i32(vdec, node1), bfres.ref_bit(old)))
    _need(bfres.slots_u64(vdec, mn_off, end) == {fm + 8, node1 + 8}, rel, "model name slots")
    patches.append(bfres.str_patch(vdec, mn_off, old, new))
    if bfres.ref_bit(new) != bfres.ref_bit(old):
        patches.append({"offset": node1, "new_bytes": struct.pack("<i", bfres.ref_bit(new))})
    nmat, mat_arr = _u16(vdec, fm + 0x6C), _u64(vdec, fm + 0x38)
    found, at = {}, {}
    for i in range(nmat):
        p = mat_arr + 0xB0 * i
        _need(vdec[p:p + 4] == b"FMAT", rel, "no FMAT %d" % i)
        ntex, arr = vdec[p + 0xA3], _u64(vdec, p + 0x20)
        for k in range(ntex):
            so = _u64(vdec, arr + 8 * k)
            s = bfres.pool_string(vdec, so)
            if s in texmap:
                found.setdefault(s, set()).add(arr + 8 * k)
                at[s] = so
    for oldt, newt in texmap.items():
        _need(oldt in found, rel, "texture %s not referenced" % oldt)
        _need(bfres.slots_u64(vdec, at[oldt], end) == found[oldt], rel, "%s has slots outside material texture lists"
              % oldt)
        patches.append(bfres.str_patch(vdec, at[oldt], oldt, newt))
    return patches


def _model_copy(ctx, p):
    vrel, nrel = model_rel(p["model"]), model_rel(p["dark"])
    vdec = ctx.vanilla(vrel)
    texmap = {p["tex"][0]: p["tex"][1]}
    try:
        patches = model_patches(vdec, p["model"], p["dark"], texmap, vrel)
        ndec = bfres.apply(vdec, patches)
        orig, mod = bfres.load(vdec), bfres.load(ndec)
        err, warn = bfres.lint(orig, mod)
    except (bfres.BfresError, UnicodeDecodeError, IndexError, struct.error) as e:
        _fail(vrel, e)
    _need(not mod["problems"], nrel, "problems %s" % mod["problems"])
    _need([m["name"] for m in mod["models"]] == [p["dark"]], nrel, "model name not renamed")
    want_tex = [[texmap.get(x, x) for x in m["textures"]] for m in orig["models"][0]["materials"]]
    _need([m["textures"] for m in mod["models"][0]["materials"]] == want_tex, nrel, "texture list")
    _need(err == ["model names %s -> %s" % ([p["model"]], [p["dark"]])], nrel, "lint errors %s" % err)
    return nrel, ndec, patches


# ---------------------------------------------------------------------------------------------- texture copy
def _tex_copy(ctx, p):
    old, new = p["tex"]
    vrel, nrel = tex_rel(old), tex_rel(new)
    vdec = ctx.vanilla(vrel)
    try:
        info, t, mips, imgs = tone.vanilla_mips(vdec)
        _need(info["file_name"] == old and t["name"] == old, vrel, "texture/file name")
        d0, d1 = t["mip_offsets"][0], t["mip_offsets"][0] + t["image_size"]
        _need(new.encode() not in vdec, vrel, "%r already occurs" % new)
        # one name string: the BNTX file name (u32 0x10), the texture dict key and the BRTI name
        so = _u32(vdec, 0x10) - 2
        _need(bfres.pool_string(vdec, so) == old, vrel, "file name string")
        dic = info["header"]["texture_dict"]
        _need(_i32(vdec, dic + 4) == 1 and _u64(vdec, dic + 8 + 16 + 8) == so, vrel, "texture dict")
        _need(_i32(vdec, dic + 8 + 16) == bfres.ref_bit(old) == bfres.ref_bit(new), vrel, "dict bit %d, %d, %d"
              % (_i32(vdec, dic + 8 + 16), bfres.ref_bit(old), bfres.ref_bit(new)))
        _need(bfres.slots_u64(vdec, so, d0) == {dic + 8 + 16 + 8, t["brti_offset"] + 0x60}, vrel, "name slots")
        _need(old.encode() not in vdec[so + 2 + len(old):d0] and old.encode() not in vdec[:so], vrel,
              "the name occurs elsewhere")
        renamed = bfres.apply(vdec, [bfres.str_patch(vdec, so, old, new)])
        k = tone.solve_k(tone.grey_lin(imgs[0]), tone.TINT, tone.TARGET)
        tone.check_k(p["key"], k, p["k"])
        new_b, per_mip = tone.recolour_mips(renamed, vdec, mips, imgs, k, tone.TINT, tone.MIN_PSNR)
        _need(len(new_b) == len(vdec), nrel, "length changed")
        diff = np.flatnonzero(np.frombuffer(new_b[:d0], np.uint8) != np.frombuffer(vdec[:d0], np.uint8))
        _need(all(so + 2 <= x < so + 2 + len(old) for x in diff.tolist()) and new_b[d1:] == vdec[d1:], nrel,
              "bytes outside the mip data and name changed")
        _need(tone.padding_same(new_b, vdec, mips), nrel, "mip padding bytes changed")
        info2 = bntx.load(new_b)
        err, _warn = bntx.lint(info, info2)
    except (tone.ToneError, tex.TexError, bntx.BntxError, bfres.BfresError) as e:
        _fail(vrel, e)
    _need(not info2["problems"], nrel, "lint problems %s" % info2["problems"])
    _need(all("texture names" in e for e in err) and info2["textures"][0]["name"] == new and info2["file_name"] == new,
          nrel, "lint %s" % err)
    return nrel, new_b, {"k": k, "mips": len(per_mip), "min_psnr_rgb": min(x["psnr_rgb"] for x in per_mip)}


# ---------------------------------------------------------------------------------------------- pack
def _pack(ctx, p, gate):
    rel = pack_rel(p["actor"])
    dec = ctx.load(rel)
    try:
        files = rsdb.read_pack(dec)
    except (rsdb.RsdbError, sarc.SarcError) as e:
        _fail(rel, e)
    gate[rel] = True
    _need(p["ap"] in files and p["mi_old"] in files, rel, "expected inner files missing")
    old_mi = byml.parse(files[p["mi_old"]])
    _need(old_mi == {"FmdbName": p["model"], "ModelProjectName": p["model"]}, rel, "ModelInfo %r" % old_mi)
    old_ref = byml.parse(files[p["ap"]])["Components"]["ModelInfoRef"]
    _need(old_ref == "?" + p["mi_old"], rel, "ModelInfoRef %r" % old_ref)
    if p["mode"] == "new_modelinfo":
        _need(p["mi_new"] not in files, rel, "the new ModelInfo path is already in the pack")
        inf = byml.info(files[p["mi_old"]])
        value = {"FmdbName": p["dark"], "ModelProjectName": p["dark"]}
        mi_bytes = byml.write(value, inf["version"], inf["endian"])
        _need(byml.parse(mi_bytes) == value, rel, "new ModelInfo")
        edits = {p["mi_new"]: {"$file": mi_bytes},
                 p["ap"]: {"$ops": [{"op": "set", "path": "/Components/ModelInfoRef", "value": "?" + p["mi_new"]}]}}
        want_added = [p["mi_new"]]
    else:
        edits = {p["mi_old"]: {"$ops": [{"op": "set", "path": "/FmdbName", "value": p["dark"]},
                                        {"op": "set", "path": "/ModelProjectName", "value": p["dark"]}]}}
        want_added = []
    try:
        new, rep = rsdb.edit_pack(dec, edits)
    except (rsdb.RsdbError, byml.BymlError, sarc.SarcError) as e:
        _fail(rel, e)
    _need(rep["added"] == want_added and not rep["kept"], rel, "unexpected edit result %s" % rep)
    return rel, new


def apply(ctx, opts):
    precheck()
    for p in PARTS:
        for rel in (model_rel(p["dark"]), tex_rel(p["tex"][1])):
            _need(not ctx.exists(rel), rel, "the game already has this file")
    gate, out, rep = {}, [], {}
    for p in PARTS:
        nrel, ndec, patches = _model_copy(ctx, p)
        ctx.put(nrel, ndec, NAME)
        out.append(nrel)
        trel, tdec, trep = _tex_copy(ctx, p)
        ctx.put(trel, tdec, NAME)
        out.append(trel)
        prel, pdec = _pack(ctx, p, gate)
        ctx.put(prel, pdec, NAME)
        out.append(prel)
        rep[p["key"]] = {"model": nrel, "patches": len(patches), "texture": trel, "k": trep["k"],
                         "min_psnr_rgb": trep["min_psnr_rgb"], "pack": prel}
    # ActorInfo rows
    try:
        vrows = rsdb.Rows(ctx.vanilla(ACTORINFO))
        rows = rsdb.Rows(ctx.load(ACTORINFO))
        for p in PARTS:
            v = vrows.row(p["row"])
            _need(v.get("FmdbName") == v.get("ModelProjectName") == p["model"], ACTORINFO, "vanilla row names")
            _need(byml.same(rows.row(p["row"]), v), ACTORINFO, "row %s is not vanilla before this stage" % p["row"])
            rows.set_names(p["row"], p["dark"])
        new = rows.write()
    except rsdb.RsdbError as e:
        _fail(ACTORINFO, e)
    ctx.put(ACTORINFO, new, NAME)
    out.append(ACTORINFO)
    ctx.extra(PARTS[0]["mi_new"], EXTRA_ENTRY, EXTRA_RULE, NAME)
    rep["repack_gate"] = gate
    ctx.report[NAME] = rep
    return out
