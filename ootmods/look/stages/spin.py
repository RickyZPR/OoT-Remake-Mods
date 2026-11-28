# Look stage spin: adult Link's spin attack plays Dark Link's own charge / spin effects. Part of OoT Remake Mods.
"""Stage 7 (design sections 2.1 and 6.3; recipe v4/spin/build_spin). ELink2 only, same size, in place.

Inside user Player_Adult, found by name:
  E1  In the trees Charge, ChargeFull, RotationCut_Charge and RotationCut_ChargeFull every asset-param record that
      plays one of Link's charge / spin emitter sets gets its RuntimeAssetName (one u32 string reference) pointed
      at the boss's set (the reference the boss's own records use). A record is only edited when every call table
      in the whole file that uses it is one of these Player_Adult spin entries.
  E2  The 4 "point light" call tables of the one-handed sword in RotationCut_Charge / RotationCut_ChargeFull get
      their param offset pointed at the boss's own spin-aura record (Enm_DarkLink_Attack_RotationAura_00).
The boss sets must be listed in Player_Adult's effect file (stage aura puts the boss's copy there).
"""
import struct

from ..lib.xlink2 import XLink2
from ..lib.vsetb import Vsetb, VsetbError
from ..lib.xlink2_edit import need, EditError
from ..stage import ELINK2, LookError

NAME = "spin"
INPUTS = (ELINK2,)
NEEDS = ()
PLAYER_VSETB = "Effect/Player_Adult.Nin_Ounce_NVN2.vsetb.byml.zs"

USER = "Player_Adult"
BOSS = "Enemy_MiddleBoss_DarkLink"
ROOTS = ("Charge", "ChargeFull", "RotationCut_Charge", "RotationCut_ChargeFull")
LIGHT_ROOTS = ("RotationCut_Charge", "RotationCut_ChargeFull")
ONE_HANDED = "片手剣"
MAP = {   # Link's set -> the boss's set (the boss has no "Omen" tip sparkle; his charge-start flash stands in)
    "Ply_ChargeLv2_Omen_00": "Enm_DarkLink_ChargeLv2_Start_00",
    "Ply_ChargeLv2_Start_00": "Enm_DarkLink_ChargeLv2_Start_00",
    "Ply_ChargeLv2_Loop_01": "Enm_DarkLink_ChargeLv2_Loop_00",
    "Ply_ChargeLv2_Loop_02": "Enm_DarkLink_ChargeLv2_Loop_00",
    "Ply_ChargeLv3_Omen_00": "Enm_DarkLink_ChargeLv2_Start_00",
    "Ply_ChargeLv3_Loop_01": "Enm_DarkLinkChargeLv3_Loop_00",
    "Ply_ChargeLv3_Loop_02": "Enm_DarkLinkChargeLv3_Loop_00",
    "Ply_ChargeLv3_Loop_03": "Enm_DarkLinkChargeLv3_Loop_00",
    "Ply_Attack_Rotation_00": "Enm_DarkLink_Attack_Rotation_00",
    "Ply_Attack_Rotation_01": "Enm_DarkLink_Attack_Rotation_00",
}
LIGHTS = {"Ply_Attack_Rotation_Light_00", "Ply_Attack_Rotation_Light_01"}
AURA = "Enm_DarkLink_Attack_RotationAura_00"
KEEP = {"Env_2dVolumeInteraction_RotationCut_00", "Env_WaterSurfaceInteraction_RotationCut_00"}
NEEDED_SETS = sorted(set(MAP.values()) | {AURA})
N_LIGHTS = 4
I_RUNTIME, I_ESET = 1, 2           # asset-param bits RuntimeAssetName, Eset


def runtime_slot(x, off):
    """file position of the RuntimeAssetName u32 inside the asset-param record at region offset off"""
    o = x.asset_param_pos + off
    mask = x.u64(o)
    need(mask >> I_RUNTIME & 1, "record %#x has no RuntimeAssetName", off)
    need(not mask >> I_ESET & 1, "record %#x carries an Eset value", off)
    return o + 8 + 4 * bin(mask & ((1 << I_RUNTIME) - 1)).count("1")


def _subtree(cts, k, out, path):
    c = cts[k]
    p = path + [k]
    if "container" in c:
        need(c["container"]["type"] != "Jump", "jump container inside a spin tree: %d %s", k, c["name"])
        for ch in range(c["container"]["childStart"], c["container"]["childEnd"] + 1):
            _subtree(cts, ch, out, p)
    else:
        out.append((k, p))


def plan(x):
    """-> (record_edits {off: (old, new, packed_old, packed_new, slot)}, light_edits [(k, ct pos, old, new)],
    leaves [(root, k, path)], user index, aura record offset)"""
    ui = x.user_index(USER)
    bi = x.user_index(BOSS)
    need(ui is not None and bi is not None, "user %s or %s missing", USER, BOSS)
    u = x.read_user(ui)
    cts = u["callTables"]
    boss_packed, aura_offs = {}, set()
    for c in x.read_user(bi)["callTables"]:
        rn = c.get("params", {}).get("RuntimeAssetName")
        if rn in NEEDED_SETS:
            pk = x.u32(runtime_slot(x, c["_paramOff"]))
            need(pk >> 24 == 1 and x.name(pk & 0xFFFFFF) == rn, "boss reference for %s unexpected", rn)
            boss_packed.setdefault(rn, set()).add(pk)
            if rn == AURA:
                aura_offs.add(c["_paramOff"])
    for rn in NEEDED_SETS:
        need(len(boss_packed.get(rn, ())) == 1, "boss reference for %s not found exactly once", rn)
    need(len(aura_offs) == 1, "boss aura record not unique: %s", sorted(aura_offs))
    aura_off = aura_offs.pop()
    leaves = []
    for r in ROOTS:
        ks = [c["index"] for c in cts if c["name"] == r and c["parentIndex"] == -1]
        need(len(ks) == 1, "root %s found %d times", r, len(ks))
        out = []
        _subtree(cts, ks[0], out, [])
        leaves += [(r, k, p) for k, p in out]
    record_edits, light_edits, mapped = {}, [], set()
    for r, k, p in leaves:
        rn = cts[k]["params"].get("RuntimeAssetName")
        off = cts[k]["_paramOff"]
        if rn in MAP:
            new = MAP[rn]
            slot = runtime_slot(x, off)
            pk = x.u32(slot)
            need(pk >> 24 == 1 and x.name(pk & 0xFFFFFF) == rn, "record %#x RuntimeAssetName unexpected", off)
            need(off not in record_edits or record_edits[off][1] == new, "record %#x mapped two ways", off)
            record_edits[off] = (rn, new, pk, next(iter(boss_packed[new])), slot)
            mapped.add(k)
        elif rn in LIGHTS:
            if r in LIGHT_ROOTS and cts[p[1]]["name"] == ONE_HANDED:       # p[0] root, p[1] weapon branch
                pos = u["_layout"]["callTables"] + 0x30 * k
                need(x.u64(pos + 0x20) == off and not x.u16(pos + 0xA) & 1, "light call table %d layout", k)
                light_edits.append((k, pos, off, aura_off))
        elif rn not in KEEP:
            raise EditError("unexpected leaf %d %s plays %s in tree %s" % (k, cts[k]["name"], rn, r))
    need(len(light_edits) == N_LIGHTS, "expected %d one-handed light call tables, found %d", N_LIGHTS,
         len(light_edits))
    for i in range(x.h["numUser"]):
        for c in x.read_user(i)["callTables"]:
            if "params" in c and c["_paramOff"] in record_edits and not (i == ui and c["index"] in mapped):
                raise EditError("record %#x is also used by user %d call table %d %s"
                                % (c["_paramOff"], i, c["index"], c["name"]))
    return record_edits, light_edits, leaves, ui, aura_off


def remap(src):
    x = XLink2(src)
    record_edits, light_edits, leaves, ui, _ = plan(x)
    cts = x.read_user(ui)["callTables"]
    nd = bytearray(src)
    for off, (_, _, _, pn, slot) in sorted(record_edits.items()):
        struct.pack_into("<I", nd, slot, pn)
    for _, pos, _, new in light_edits:
        struct.pack_into("<Q", nd, pos + 0x20, new)
    nd = bytes(nd)
    need(len(nd) == len(src), "size changed")
    y = XLink2(nd)
    yc = y.read_user(ui)["callTables"]
    lights = {e[0] for e in light_edits}
    for _, k, _ in leaves:
        before = cts[k]["params"].get("RuntimeAssetName")
        want = MAP.get(before, AURA if k in lights else before)
        got = yc[k]["params"].get("RuntimeAssetName")
        need(got == want, "call table %d reads %s, wanted %s", k, got, want)
    return nd, len(record_edits), len(light_edits)


def apply(ctx, opts):
    vs = ctx.files.get(PLAYER_VSETB)
    if vs is None:
        raise LookError("%s: %s: not in the working set (stage aura gives Player_Adult the boss's effect file)"
                        % (NAME, PLAYER_VSETB))
    try:
        esets = Vsetb(vs).esets or []
    except (VsetbError, ValueError, IndexError, struct.error) as e:
        raise LookError("%s: %s: %s" % (NAME, PLAYER_VSETB, e)) from None
    missing = [n for n in NEEDED_SETS if n not in esets]
    if missing:
        raise LookError("%s: %s: lacks the boss emitter sets %s" % (NAME, PLAYER_VSETB, ", ".join(missing)))
    try:
        out, nrec, nlight = remap(ctx.load(ELINK2))
    except (EditError, ValueError, KeyError, IndexError, struct.error) as e:
        raise LookError("%s: %s: %s" % (NAME, ELINK2, e)) from None
    ctx.put(ELINK2, out, NAME)
    ctx.report[NAME] = {"records": nrec, "lights": nlight}
    return [ELINK2]
