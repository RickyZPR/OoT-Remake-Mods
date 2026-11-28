# Look stage armor: the armor Dark Link wears shows nothing over his own body. Part of OoT Remake Mods.
"""Port of the armor part of the Dark Link recipe build2/build_all.py (design section 6.4).

Six packs Pack/Actor/Armor_Adult_{Goron,Zora,HeavyBoot,HoverBoot,Gauntlet_Silver,Gauntlet_Gold}.pack.zs:
  - ActorParam: ModelInfoRef and PhysicsRef -> the plain tunic's empty Armor_Normal model and physics
  - tunics (Goron, Zora): SameBoneModelBindRef -> ArmorCommon (like the plain tunic), and their ArmorParam's
    HiddenMaterialGroupList / HideMaterialGroupNameList = Armor_Normal's
  - boots and gauntlets: their ArmorParam's HideMaterialGroupNameList is removed
  - Armor_Normal's ModelInfo, PhysicsParam and ControllerSetParam copied in byte for byte from Armor_Adult_Normal
ActorInfo: the 6 rows take Armor_Adult_Normal's FmdbName, ModelProjectName and ModelAabbMax/Min.
Abilities (ArmorEffect, GameParameterTable, ELink/AI, PouchContent) stay untouched. All values are read from the
player's own files; the names are identifiers.
"""
from ..lib import byml, rsdb, sarc
from ..stage import ACTORINFO, LookError

NAME = "armor"
NORMAL_PACK = "Pack/Actor/Armor_Adult_Normal.pack.zs"
NORMAL_FILES = ("Component/ModelInfo/Armor_Normal.engine__component__ModelInfo.bgyml",
                "Component/Physics/Armor_Normal.engine__component__PhysicsParam.bgyml",
                "Phive/ControllerSetParam/Armor_Normal.phive__ControllerSetParam.bgyml")
NORMAL_ARMOR = "Component/ArmorParam/Armor_Normal.game__component__ArmorParam.bgyml"
NORMAL_ACTOR = "Actor/Armor_Adult_Normal.engine__actor__ActorParam.bgyml"
MODELINFO = "?" + NORMAL_FILES[0]
PHYSICS = "?" + NORMAL_FILES[1]
BIND_COMMON = "?Component/SameBoneModelBindParam/ArmorCommon.game__component__SameBoneModelBindParam.bgyml"
BIND_OLD_END = "ArmorWolrdMtxBind.game__component__SameBoneModelBindParam.bgyml"   # the game's spelling
TUNICS = ("Armor_Adult_Goron", "Armor_Adult_Zora")
OTHERS = ("Armor_Adult_HeavyBoot", "Armor_Adult_HoverBoot", "Armor_Adult_Gauntlet_Silver", "Armor_Adult_Gauntlet_Gold")
ACTORS = TUNICS + OTHERS
ROW_FIELDS = ("ModelAabbMax", "ModelAabbMin")


def pack_rel(name):
    return "Pack/Actor/%s.pack.zs" % name


INPUTS = (NORMAL_PACK,) + tuple(pack_rel(n) for n in ACTORS) + (ACTORINFO,)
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


def _plain(v):
    """BYML value -> plain JSON types (the recipe went through json.dumps/loads)"""
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_plain(x) for x in v]
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return v
    if isinstance(v, int):
        return int(v)
    if isinstance(v, float):
        return float(v)
    return str(v)


def _read_pack(ctx, rel, gate):
    """{inner: bytes} of the pack's current bytes; gate: it must re-serialize exactly (recorded)"""
    dec = ctx.load(rel)
    try:
        files = rsdb.read_pack(dec)
    except (rsdb.RsdbError, sarc.SarcError) as e:
        _fail(rel, e)
    gate[rel] = True
    return files


def apply(ctx, opts):
    gate = {}
    # 1. the plain tunic: its 3 empty-model files and its look lists
    try:
        normal = rsdb.read_pack(ctx.vanilla(NORMAL_PACK))
    except (rsdb.RsdbError, sarc.SarcError) as e:
        _fail(NORMAL_PACK, e)
    for k in NORMAL_FILES + (NORMAL_ARMOR, NORMAL_ACTOR):
        _need(k in normal, NORMAL_PACK, "has no %s" % k)
    nap = _plain(_parse(normal[NORMAL_ARMOR], NORMAL_PACK, NORMAL_ARMOR))
    _need(isinstance(nap.get("HideMaterialGroupNameList"), list) and isinstance(nap.get("HiddenMaterialGroupList"), list),
          NORMAL_PACK, "Armor_Normal has no look lists")
    nact = _plain(_parse(normal[NORMAL_ACTOR], NORMAL_PACK, NORMAL_ACTOR))["Components"]
    _need((nact.get("ModelInfoRef"), nact.get("PhysicsRef"), nact.get("SameBoneModelBindRef")) ==
          (MODELINFO, PHYSICS, BIND_COMMON), NORMAL_PACK, "Armor_Normal's refs are not the expected ones")

    # 2. the 6 armor packs
    out, packs = [], {}
    for name in ACTORS:
        rel = pack_rel(name)
        files = _read_pack(ctx, rel, gate)
        actor_key = "Actor/%s.engine__actor__ActorParam.bgyml" % name
        _need(actor_key in files, rel, "has no %s" % actor_key)
        act = _plain(_parse(files[actor_key], rel, actor_key))["Components"]
        armor_key = str(act.get("ArmorRef", "")).lstrip("?")
        _need(armor_key in files, rel, "ArmorRef %r is not in the pack" % armor_key)
        ap = _plain(_parse(files[armor_key], rel, armor_key))
        for k in NORMAL_FILES:
            _need(k not in files, rel, "already has %s" % k)
        ops = [{"op": "set", "path": "/Components/ModelInfoRef", "value": MODELINFO},
               {"op": "set", "path": "/Components/PhysicsRef", "value": PHYSICS}]
        if name in TUNICS:
            _need(str(act.get("SameBoneModelBindRef", "")).endswith(BIND_OLD_END), rel,
                  "SameBoneModelBindRef %r" % act.get("SameBoneModelBindRef"))
            _need(BIND_COMMON.lstrip("?") in files, rel, "has no ArmorCommon bind")
            ops.append({"op": "set", "path": "/Components/SameBoneModelBindRef", "value": BIND_COMMON})
            aops = [{"op": "set", "path": "/HiddenMaterialGroupList", "value": nap["HiddenMaterialGroupList"]},
                    {"op": "set", "path": "/HideMaterialGroupNameList", "value": nap["HideMaterialGroupNameList"]}]
            _need(ap.get("ArmorEffect") and ap.get("HideMaterialGroupNameList", [None])[0] == "G_Body", rel,
                  "%s is not the expected tunic ArmorParam" % armor_key)
        else:
            _need(set(ap) == {"$parent", "HideMaterialGroupNameList"}, rel,
                  "%s keys %s" % (armor_key, sorted(ap)))
            aops = [{"op": "delete", "path": "/HideMaterialGroupNameList"}]
        edits = {actor_key: {"$ops": ops}, armor_key: {"$ops": aops}}
        for k in NORMAL_FILES:
            edits[k] = {"$file": normal[k]}
        try:
            new, rep = rsdb.edit_pack(ctx.files[rel], edits)
        except (rsdb.RsdbError, byml.BymlError, sarc.SarcError) as e:
            _fail(rel, e)
        _need(sorted(rep["added"]) == sorted(NORMAL_FILES) and sorted(rep["edited"]) == sorted([actor_key, armor_key])
              and not rep["kept"], rel, "unexpected edit result %s" % rep)
        ctx.put(rel, new, NAME)
        out.append(rel)
        packs[rel] = {"size": [len(ctx.vanilla(rel)), len(new)], "added": rep["added"], "edited": rep["edited"]}

    # 3. ActorInfo rows
    try:
        rows = rsdb.Rows(ctx.load(ACTORINFO))
        nrow = rows.row("Armor_Adult_Normal")
        for name in ACTORS:
            row = rows.row(name)
            _need(row.get("FmdbName") == name and row.get("ModelProjectName") == name, ACTORINFO,
                  "row %s names %r/%r" % (name, row.get("FmdbName"), row.get("ModelProjectName")))
            row["FmdbName"] = nrow["FmdbName"]
            row["ModelProjectName"] = nrow["ModelProjectName"]
            rows.copy_fields(name, "Armor_Adult_Normal", ROW_FIELDS)
        new = rows.write()
    except rsdb.RsdbError as e:
        _fail(ACTORINFO, e)
    ctx.put(ACTORINFO, new, NAME)
    out.append(ACTORINFO)
    ctx.report[NAME] = {"packs": packs, "repack_gate": gate, "rows": list(ACTORS)}
    return out
