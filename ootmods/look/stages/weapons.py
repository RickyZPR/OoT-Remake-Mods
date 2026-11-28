# Look stage weapons: the Master Sword, Hylian Shield and their sheath use the Water Temple boss's dark models.
"""Port of the Dark Link recipe build3/tier1.py (design section 6.4). Part of OoT Remake Mods.

  Pack/Actor/Weapon_Sword_Master.pack.zs           + the boss sword's ModelInfo (bytes from its own pack);
                                                   ActorParam ModelInfoRef -> it  (shared pack: glow edits it too)
  Pack/Actor/Weapon_Shield_Hylian.pack.zs          + the boss shield's ModelInfo; ActorParam ModelInfoRef -> it
  Pack/Actor/Weapon_Shield_DarkLinkShield.pack.zs  the identical edited Hylian ActorParam (the path is shared)
  Pack/Actor/Weapon_Sheath_070.pack.zs             its ModelInfo names -> the boss sheath's model
  RSDB/ActorInfo                                   3 rows: dark names; sword Aabb from the boss sword's row;
                                                   sheath Aabb + InstanceHeapSize from the boss sheath's row
All names and values are read from the player's files.
"""
from ..lib import byml, rsdb, sarc
from ..stage import ACTORINFO, PACK_SWORD_MASTER, LookError

NAME = "weapons"
MI = "Component/ModelInfo/%s.engine__component__ModelInfo.bgyml"
AP = "Actor/%s.engine__actor__ActorParam.bgyml"
SWORD, SHIELD, BOSS_SHIELD, SHEATH = ("Weapon_Sword_Master", "Weapon_Shield_Hylian",
                                      "Weapon_Shield_DarkLinkShield", "Weapon_Sheath_070")
BOSS_SWORD, BOSS_SHEATH = "Weapon_Sword_DarkLinkSword", "Weapon_Sheath_DarkLinkSword"
EDITED = (SWORD, SHIELD, BOSS_SHIELD, SHEATH)


def pack_rel(name):
    return "Pack/Actor/%s.pack.zs" % name


assert pack_rel(SWORD) == PACK_SWORD_MASTER
INPUTS = tuple(pack_rel(n) for n in EDITED + (BOSS_SWORD, BOSS_SHEATH)) + (ACTORINFO,)
NEEDS = ()


def _fail(rel, msg):
    raise LookError("%s: %s: %s" % (NAME, rel, msg))


def _need(cond, rel, msg):
    if not cond:
        _fail(rel, msg)


def _parse(blob, rel, inner):
    try:
        return byml.parse(blob)
    except byml.BymlError as e:
        _fail(rel, "%s: %s" % (inner, e))


def _files(dec, rel, gate=None):
    try:
        f = rsdb.read_pack(dec)
    except (rsdb.RsdbError, sarc.SarcError) as e:
        _fail(rel, e)
    if gate is not None:
        gate[rel] = True
    return f


def _edit(ctx, name, edits, added, gate):
    rel = pack_rel(name)
    dec = ctx.load(rel)
    _files(dec, rel, gate)
    try:
        new, rep = rsdb.edit_pack(dec, edits)
    except (rsdb.RsdbError, byml.BymlError, sarc.SarcError) as e:
        _fail(rel, e)
    _need(rep["added"] == ([added] if added else []) and not rep["kept"], rel, "unexpected edit result %s" % rep)
    ctx.put(rel, new, NAME)
    return rel, new


def apply(ctx, opts):
    gate = {}
    V = {n: _files(ctx.vanilla(pack_rel(n)), pack_rel(n)) for n in (BOSS_SWORD, BOSS_SHIELD, BOSS_SHEATH, SHEATH)}
    for n, k in ((BOSS_SWORD, MI % BOSS_SWORD), (BOSS_SWORD, AP % BOSS_SWORD), (BOSS_SHIELD, MI % BOSS_SHIELD),
                 (BOSS_SHIELD, AP % BOSS_SHIELD), (BOSS_SHEATH, MI % BOSS_SHEATH), (SHEATH, MI % SHEATH)):
        _need(k in V[n], pack_rel(n), "has no %s" % k)
    ref_sword = _parse(V[BOSS_SWORD][AP % BOSS_SWORD], pack_rel(BOSS_SWORD), AP % BOSS_SWORD)["Components"]["ModelInfoRef"]
    ref_shield = _parse(V[BOSS_SHIELD][AP % BOSS_SHIELD], pack_rel(BOSS_SHIELD), AP % BOSS_SHIELD)["Components"]["ModelInfoRef"]
    _need(ref_sword == "?" + MI % BOSS_SWORD, pack_rel(BOSS_SWORD), "ModelInfoRef %r" % ref_sword)
    _need(ref_shield == "?" + MI % BOSS_SHIELD, pack_rel(BOSS_SHIELD), "ModelInfoRef %r" % ref_shield)
    sh_mi = _parse(V[SHEATH][MI % SHEATH], pack_rel(SHEATH), MI % SHEATH)
    _need(sh_mi.get("FmdbName") == sh_mi.get("ModelProjectName") == "Weapon_Sheath_Master", pack_rel(SHEATH),
          "ModelInfo %r" % sh_mi)
    dark = {SWORD: _parse(V[BOSS_SWORD][MI % BOSS_SWORD], pack_rel(BOSS_SWORD), MI % BOSS_SWORD)["FmdbName"],
            SHIELD: _parse(V[BOSS_SHIELD][MI % BOSS_SHIELD], pack_rel(BOSS_SHIELD), MI % BOSS_SHIELD)["FmdbName"],
            SHEATH: _parse(V[BOSS_SHEATH][MI % BOSS_SHEATH], pack_rel(BOSS_SHEATH), MI % BOSS_SHEATH)["FmdbName"]}
    for n in (SWORD, SHIELD):
        _need(dark[n] == n + "_Dark", pack_rel(n), "boss model name %r" % dark[n])
    _need(dark[SHEATH] == "Weapon_Sheath_Master_Dark", pack_rel(SHEATH), "boss sheath model %r" % dark[SHEATH])

    out = []
    # 1. packs (the sword pack is shared with glow: edit its current bytes)
    for n, want in ((SWORD, "?" + MI % SWORD), (SHIELD, "?" + MI % SHIELD)):
        cur = _files(ctx.load(pack_rel(n)), pack_rel(n))
        _need(AP % n in cur and MI % (BOSS_SWORD if n == SWORD else BOSS_SHIELD) not in cur, pack_rel(n),
              "unexpected inner files")
        got = _parse(cur[AP % n], pack_rel(n), AP % n)["Components"]["ModelInfoRef"]
        _need(got == want, pack_rel(n), "ModelInfoRef %r" % got)
    rel, _ = _edit(ctx, SWORD, {MI % BOSS_SWORD: {"$file": V[BOSS_SWORD][MI % BOSS_SWORD]},
                                AP % SWORD: {"$ops": [{"op": "set", "path": "/Components/ModelInfoRef",
                                                       "value": ref_sword}]}}, MI % BOSS_SWORD, gate)
    out.append(rel)
    rel, shield_dec = _edit(ctx, SHIELD, {MI % BOSS_SHIELD: {"$file": V[BOSS_SHIELD][MI % BOSS_SHIELD]},
                                          AP % SHIELD: {"$ops": [{"op": "set", "path": "/Components/ModelInfoRef",
                                                                  "value": ref_shield}]}}, MI % BOSS_SHIELD, gate)
    out.append(rel)
    rel, _ = _edit(ctx, SHEATH, {MI % SHEATH: {"$ops": [{"op": "set", "path": "/FmdbName", "value": dark[SHEATH]},
                                                        {"op": "set", "path": "/ModelProjectName",
                                                         "value": dark[SHEATH]}]}}, None, gate)
    out.append(rel)
    hyl_ap = _files(shield_dec, pack_rel(SHIELD))[AP % SHIELD]
    _need(AP % SHIELD in _files(ctx.load(pack_rel(BOSS_SHIELD)), pack_rel(BOSS_SHIELD)), pack_rel(BOSS_SHIELD),
          "has no %s" % (AP % SHIELD))
    rel, _ = _edit(ctx, BOSS_SHIELD, {AP % SHIELD: {"$file": hyl_ap}}, None, gate)
    out.append(rel)

    # 2. ActorInfo rows
    try:
        vrows = rsdb.Rows(ctx.vanilla(ACTORINFO))
        rows = rsdb.Rows(ctx.load(ACTORINFO))
        for k in (SWORD, SHIELD, SHEATH):
            _need(byml.same(rows.row(k), vrows.row(k)), ACTORINFO, "row %s is not vanilla before this stage" % k)
        s = rows.row(SWORD)
        _need(s["FmdbName"] == s["ModelProjectName"] == SWORD, ACTORINFO, "sword row names")
        rows.set_names(SWORD, dark[SWORD])
        rows.copy_fields(SWORD, BOSS_SWORD, ("ModelAabbMax", "ModelAabbMin"))
        h, dh = rows.row(SHIELD), rows.row(BOSS_SHIELD)
        _need(h["FmdbName"] == h["ModelProjectName"] == SHIELD, ACTORINFO, "shield row names")
        _need(byml.same(h["ModelAabbMax"], dh["ModelAabbMax"]) and byml.same(h["ModelAabbMin"], dh["ModelAabbMin"]),
              ACTORINFO, "shield Aabb differs from the boss shield's")
        rows.set_names(SHIELD, dark[SHIELD])
        t = rows.row(SHEATH)
        _need(t["FmdbName"] == t["ModelProjectName"] == "Weapon_Sheath_Master", ACTORINFO, "sheath row names")
        _need("InstanceHeapSize" in t and "InstanceHeapSize" in rows.row(BOSS_SHEATH), ACTORINFO, "sheath heap sizes")
        rows.set_names(SHEATH, dark[SHEATH])
        rows.copy_fields(SHEATH, BOSS_SHEATH, ("ModelAabbMax", "ModelAabbMin", "InstanceHeapSize"))
        before = rsdb.Rows(ctx.files[ACTORINFO])
        new = rows.write()
        chk = rsdb.Rows(new)
    except rsdb.RsdbError as e:
        _fail(ACTORINFO, e)
    keys = {SWORD: {"FmdbName", "ModelProjectName", "ModelAabbMax", "ModelAabbMin"},
            SHIELD: {"FmdbName", "ModelProjectName"},
            SHEATH: {"FmdbName", "ModelProjectName", "ModelAabbMax", "ModelAabbMin", "InstanceHeapSize"}}
    for k, r0 in before.byid.items():
        diff = rsdb.changed_keys(r0, chk.byid[k])
        _need(diff == keys.get(k, set()), ACTORINFO, "row %s changed keys %s" % (k, sorted(diff)))
    ctx.put(ACTORINFO, new, NAME)
    out.append(ACTORINFO)
    ctx.report[NAME] = {"dark": dark, "repack_gate": gate}
    return out
