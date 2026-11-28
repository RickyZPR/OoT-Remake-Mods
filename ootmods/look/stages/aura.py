# Look stage aura: Dark Link's berserk aura on adult Link (ELink2, EffectFileInfo, effect file). Part of OoT Remake Mods.
"""Stage 6 (design sections 2.1 and 6.3).

v2 part (recipe aura/add_aura_always + the EffectFileInfo / effect-file part of build2/build_all):
  * ELink2 user Player_Adult gets a plain Blend "DarkAura" with the boss's (Enemy_MiddleBoss_DarkLink) aura calls
    (point light + 6 body parts) and, with the look on, his two eye glows; the new call tables point at the boss's
    own asset-param records. One always trigger plays the Blend.
  * EffectFileInfo lists "Player_Adult", whose effect file is a copy of the boss's (so the boss emitter sets play
    on Link).
v4 part (recipe v4/aura/build_aura, when upto >= v4): denser constant smoke: 8 new asset-param records (the 6 smoke
calls with EmissionRate 1.8 and LifeScale 1.25, plus DarkAura_Chest on Spine_2 and DarkAura_Hips on Waist).

The boss calls are found by name; the call-table indexes of game v1.1.1 are only asserted.
"""
import bisect
import struct

from ..lib import byml
from ..lib.xlink2 import XLink2
from ..lib import xlink2_edit as xe
from ..lib.xlink2_edit import need, EditError
from ..stage import ELINK2, LookError

NAME = "aura"
EFFECT_INFO = "Effect/EffectFileInfo.Product.110.Nin_Ounce_NVN2.byml.zs"
BOSS_VSETB = "Effect/Enemy_MiddleBoss_DarkLink.Nin_Ounce_NVN2.vsetb.byml.zs"
PLAYER_VSETB = "Effect/Player_Adult.Nin_Ounce_NVN2.vsetb.byml.zs"
INPUTS = (ELINK2, EFFECT_INFO, BOSS_VSETB)
NEEDS = ()

USER = "Player_Adult"
BOSS = "Enemy_MiddleBoss_DarkLink"
EFFECT_KEY = "Player_Adult"
ROOT = "DarkAura"
SEED = "DarkAuraMod/"
# the boss's plain Blend "aura while enraged" and its children (boss call-table name -> our name), in child order
BOSS_BLEND = "激化中のオーラ"
BOSS_PARTS = (("ポイントライト", "DarkAura_Light"), ("胴体", "DarkAura_Body"), ("頭", "DarkAura_Head"),
              ("左腕", "DarkAura_ArmL"), ("右腕", "DarkAura_ArmR"), ("右太もも", "DarkAura_LegR"),
              ("左太もも", "DarkAura_LegL"))
BOSS_EYES = (("右眼", "DarkAura_EyeGlowR"), ("左眼", "DarkAura_EyeGlowL"))
EYE_ASSET = "Enm_DarkLink_Glow_Eye_00"
V111_INDEX = {"blend": 102, "parts": tuple(range(156, 163)), "eyes": (78, 79)}   # game v1.1.1, asserted only
EFFECT_NEIGHBOURS = ("PhantomGanon_Bullet_Thunder_Shockwave", "PlayOcarinaForSkullKidSession")
EFFECT_ORDER_BREAKS = [("SharpFlatSpiritTalk_EraseObject", "SharpFlatSpiritTalk2_EraseObject")]

# v4 smoke
EMISSION_RATE = 1.8
LIFE_SCALE = 1.25
BIT_ER, BIT_LS, BIT_BONE = 24, 28, 12        # asset-param bits EmissionRate, LifeScale, Bone
SMOKE = ("DarkAura_Body", "DarkAura_Head", "DarkAura_ArmL", "DarkAura_ArmR", "DarkAura_LegR", "DarkAura_LegL")
EXTRA = (("DarkAura_Chest", "Spine_2"), ("DarkAura_Hips", "Waist"))
EXTRA_TEMPLATE = "DarkAura_Head"


def inputs(opts):
    return list(INPUTS)


# ------------------------------------------------------------------------------------------------ v2: the Blend
def boss_picks(x, eyes=True):
    """(boss user, [(boss call-table index, our name)]): the 7 aura calls (children of the boss Blend, in order),
    then the 2 eye glows when eyes"""
    bi = x.user_index(BOSS)
    need(bi is not None, "no user %s", BOSS)
    boss = x.read_user(bi)
    bcts = boss["callTables"]
    blends = [c for c in bcts if c["name"] == BOSS_BLEND and "container" in c]
    need(len(blends) == 1, "boss Blend %s found %d times", BOSS_BLEND, len(blends))
    bl = blends[0]
    co = bl["container"]
    need(co["type"] == "Blend" and not co["isBlendByProperty"], "boss %s is not a plain Blend", BOSS_BLEND)
    kids = list(range(co["childStart"], co["childEnd"] + 1))
    need([bcts[k]["name"] for k in kids] == [b for b, _ in BOSS_PARTS],
         "boss Blend children are %s", [bcts[k]["name"] for k in kids])
    need(bl["index"] == V111_INDEX["blend"] and tuple(kids) == V111_INDEX["parts"],
         "boss Blend at %d with children %s (game v1.1.1: %d, %s)", bl["index"], kids, V111_INDEX["blend"],
         V111_INDEX["parts"])
    pick = [(k, nm) for k, (_, nm) in zip(kids, BOSS_PARTS)]
    if eyes:
        for (bn, nm), want in zip(BOSS_EYES, V111_INDEX["eyes"]):
            ks = [c["index"] for c in bcts if c["name"] == bn and "params" in c
                  and c["params"].get("RuntimeAssetName") == EYE_ASSET]
            need(ks == [want], "boss eye glow %s (%s) at %s, game v1.1.1 has %d", bn, EYE_ASSET, ks, want)
            pick.append((ks[0], nm))
    for k, _ in pick:
        need("params" in bcts[k], "boss call table %d has no asset params", k)
    return boss, pick


def add_blend(src, eyes=True):
    """v2: Player_Adult gets the DarkAura Blend + one always trigger (recipe aura/add_aura_always)"""
    x = XLink2(src)
    h = x.h
    boss, pick = boss_picks(x, eyes)
    bcts = boss["callTables"]
    ui = x.user_index(USER)
    need(ui is not None, "no user %s", USER)
    u = x.read_user(ui)
    B, L, hd = u["offset"], u["_layout"], u["header"]
    nct, nasset = hd["numCallTable"], hd["numAsset"]
    need(hd["numAlwaysTrigger"] == 0, "%s already has always triggers (aura applied twice?)", USER)
    need(L["end"] == L["nextUser"], "%s does not end at the next user", USER)
    need(L["containersEnd"] == L["actionSlots"], "%s has a gap after its containers", USER)
    existing = {c["name"] for c in u["callTables"]}
    for nm in [ROOT] + [n for _, n in pick]:
        need(nm not in existing, "%s already has a call table %s", USER, nm)

    names = xe.NameTable(x)
    bl = [c for c in bcts if c["name"] == BOSS_BLEND][0]
    co = boss["_layout"]["containers"] + bl["_paramOff"]
    cont = bytearray(src[co:co + 0x10])
    need(cont[0] == 3 and cont[1] == 0, "boss Blend container is not a plain Blend")
    alw_tmpl = None
    for i in range(h["numUser"]):
        uu = x.read_user(i)
        if uu["alwaysTriggers"]:
            o = uu["_layout"]["alwaysTriggers"]
            if x.u64(o + 0x10) == 0xFFFFFFFF:
                alw_tmpl = bytearray(src[o:o + 0x18])
                break
    need(alw_tmpl is not None, "no always trigger without overwrite to copy")

    guids = xe.Guids(SEED, {c["guid"] for c in u["callTables"]})

    def calltable(name, asset_index, flags, parent, param_off):
        return struct.pack("<QhHiiIIIQQ", names.noff(name), asset_index, flags, 1, parent, guids.new(name),
                           xe.key_hash(name), 0, param_off, 0xFFFFFFFF)

    root_idx = nct
    new_cts = [calltable(ROOT, -1, 1, -1, L["containersEnd"] - L["containers"])]
    for j, (k, nm) in enumerate(pick):
        new_cts.append(calltable(nm, nasset + j, 0, root_idx, bcts[k]["_paramOff"]))
    struct.pack_into("<ii", cont, 4, nct + 1, nct + len(pick))
    struct.pack_into("<I", alw_tmpl, 0, guids.new("always"))
    struct.pack_into("<Q", alw_tmpl, 8, root_idx * xe.CT_SIZE)

    all_names = [c["name"] for c in u["callTables"]] + [ROOT] + [n for _, n in pick]
    order = xe.sorted_insert(u["sortedCallTableIdx"], all_names, range(nct, len(all_names)))
    pre = xe.user_prefix(src[B:xe.header_end(x, u)], B, order)
    body = bytearray(src[L["callTables"]:L["containers"]]) + b"".join(new_cts)
    body += src[L["containers"]:L["containersEnd"]] + cont
    trig_rel = len(pre) + len(body)
    body += src[L["actionSlots"]:L["end"]] + alw_tmpl
    newuser = bytearray(pre + body)
    struct.pack_into("<I", newuser, xe.UH_NUM_CALL_TABLE, nct + len(new_cts))
    struct.pack_into("<I", newuser, xe.UH_NUM_ASSET, nasset + len(pick))
    struct.pack_into("<I", newuser, xe.UH_NUM_ALWAYS, 1)
    struct.pack_into("<Q", newuser, xe.UH_TRIGGER_TABLE, trig_rel)
    delta = len(newuser) - (L["end"] - B)
    pad = (-delta) % 8
    newuser += b"\0" * pad
    delta += pad
    out = bytearray(src[:B]) + newuser + src[L["end"]:h["nameTablePos"]] + names.blob
    xe.fix_file(out, x, B, delta)
    return bytes(out)


# ------------------------------------------------------------------------------------------------ v4: dense smoke
def add_smoke(src):
    """v4: 8 new asset-param records (6 denser smoke calls + Chest + Hips), 2 new call tables (recipe build_aura)"""
    x = XLink2(src)
    h = x.h
    ui = x.user_index(USER)
    need(ui is not None, "no user %s", USER)
    u = x.read_user(ui)
    B, L, hd = u["offset"], u["_layout"], u["header"]
    cts = u["callTables"]
    by = {c["name"]: c for c in cts if c["name"].startswith(ROOT)}
    for nm in SMOKE + (ROOT, "DarkAura_Light", EXTRA_TEMPLATE):
        need(nm in by, "%s has no call table %s (v2 aura missing?)", USER, nm)
    for nm, _ in EXTRA:
        need(nm not in {c["name"] for c in cts}, "%s already has %s (smoke applied twice?)", USER, nm)
    root = by[ROOT]
    rc = root["container"]
    nct, nasset = hd["numCallTable"], hd["numAsset"]
    need(rc["type"] == "Blend" and not rc["isBlendByProperty"], "DarkAura is not a plain Blend")
    need(rc["childEnd"] == nct - 1, "DarkAura's children are not the last call tables")
    need(L["containersEnd"] == L["actionSlots"] and L["end"] <= L["nextUser"], "%s layout has gaps", USER)
    for nm in SMOKE:
        p = by[nm].get("params", {})
        need(p.get("EmissionRate") is None and p.get("LifeScale") is None, "%s already sets EmissionRate/LifeScale", nm)

    names = xe.NameTable(x)
    add = {BIT_ER: xe.direct_index(x, EMISSION_RATE), BIT_LS: xe.direct_index(x, LIFE_SCALE)}
    P = h["triggerOverwriteParamTablePos"]
    region_len = P - x.asset_param_pos
    recs = bytearray()
    new_off = {}
    nvals = 0
    for nm in SMOKE:
        m, v = xe.record_values(x, by[nm]["_paramOff"])
        rec = xe.build_record_add(m, v, add)
        new_off[nm] = region_len + len(recs)
        recs += rec
        nvals += (len(rec) - 8) // 4
    tm, tv = xe.record_values(x, by[EXTRA_TEMPLATE]["_paramOff"])
    bone_pos = bin(tm & ((1 << BIT_BONE) - 1)).count("1")
    need(tm >> BIT_BONE & 1 and tv[bone_pos] >> 24 == 1, "%s record has no string Bone", EXTRA_TEMPLATE)
    for nm, bone in EXTRA:
        v = list(tv)
        v[bone_pos] = (1 << 24) | names.noff(bone)
        rec = xe.build_record_add(tm, v, add)
        new_off[nm] = region_len + len(recs)
        recs += rec
        nvals += (len(rec) - 8) // 4
    S = len(recs)
    need(S % 8 == 0, "new records are %d bytes, not a multiple of 8", S)
    need(min(x.user_offsets) > P, "a user starts before the asset-param region end")
    for key in ("triggerOverwriteParamTablePos", "localPropertyNameRefTablePos", "exRegionPos"):
        need(h[key] >= P, "%s lies before the asset-param region end", key)

    ct_bytes = bytearray(src[L["callTables"]:L["containers"]])
    for nm in SMOKE:
        struct.pack_into("<Q", ct_bytes, xe.CT_SIZE * by[nm]["index"] + 0x20, new_off[nm])
    guids = xe.Guids(SEED, {c["guid"] for c in cts})
    t0 = L["callTables"] + xe.CT_SIZE * by[EXTRA_TEMPLATE]["index"]
    tmpl = src[t0:t0 + xe.CT_SIZE]
    added = bytearray()
    for j, (nm, _) in enumerate(EXTRA):
        c = bytearray(tmpl)
        struct.pack_into("<Q", c, 0, names.noff(nm))
        struct.pack_into("<h", c, 8, nasset + j)
        struct.pack_into("<I", c, 0x14, guids.new(nm))
        struct.pack_into("<I", c, 0x18, xe.key_hash(nm))
        struct.pack_into("<Q", c, 0x20, new_off[nm])
        added += c
    cont = bytearray(src[L["containers"]:L["containersEnd"]])
    co = root["_paramOff"]
    need(struct.unpack_from("<i", cont, co + 8)[0] == nct - 1, "DarkAura childEnd moved")
    struct.pack_into("<i", cont, co + 8, nct - 1 + len(EXTRA))

    all_names = [c["name"] for c in cts] + [nm for nm, _ in EXTRA]
    order = xe.sorted_insert(u["sortedCallTableIdx"], all_names, range(nct, len(all_names)))
    pre = xe.user_prefix(src[B:xe.header_end(x, u)], B, order)
    body = ct_bytes + added + cont
    trig_rel = len(pre) + len(body)
    body += src[L["actionSlots"]:L["end"]]
    newuser = bytearray(pre + body)
    struct.pack_into("<I", newuser, xe.UH_NUM_CALL_TABLE, nct + len(EXTRA))
    struct.pack_into("<I", newuser, xe.UH_NUM_ASSET, nasset + len(EXTRA))
    struct.pack_into("<Q", newuser, xe.UH_TRIGGER_TABLE, trig_rel)
    newuser, du = xe.pad_user(newuser, L["nextUser"] - B)

    tail = names.padded(h["nameTablePos"] + S + du)
    out = bytearray(src[:P]) + recs + src[P:B] + newuser + src[L["nextUser"]:h["nameTablePos"]] + tail
    struct.pack_into("<I", out, xe.FH_NUM_RES_PARAM, h["numResParam"] + nvals)
    struct.pack_into("<I", out, xe.FH_NUM_RES_ASSET_PARAM, h["numResAssetParam"] + len(SMOKE) + len(EXTRA))
    xe.fix_file(out, x, B, du, S, ("triggerOverwriteParamTablePos", "localPropertyNameRefTablePos", "exRegionPos"))
    return bytes(out)


# ------------------------------------------------------------------------------------------------ EffectFileInfo
def add_effect_entry(d):
    """EffectFileInfo with "Player_Adult" in BinaryDict and at its sorted place in EsetbList"""
    inf = byml.info(d)
    root = byml.parse(d)
    need(byml.write(root, inf["version"], inf["endian"]) == d, "EffectFileInfo does not round-trip")
    bd, el = root["BinaryDict"], root["EsetbList"]
    need(all(k == v for k, v in bd.items()), "BinaryDict keys and values differ")
    need(EFFECT_KEY not in bd and EFFECT_KEY not in el, "EffectFileInfo already lists %s", EFFECT_KEY)
    need(BOSS in bd and BOSS in el, "EffectFileInfo does not list %s", BOSS)
    lk = [s.lower() for s in el]
    breaks = [(el[j], el[j + 1]) for j in range(len(lk) - 1) if lk[j] > lk[j + 1]]
    need(breaks == EFFECT_ORDER_BREAKS, "EsetbList order breaks %s", breaks)
    i = bisect.bisect_left(lk, EFFECT_KEY.lower())
    need((el[i - 1], el[i]) == EFFECT_NEIGHBOURS, "EsetbList neighbours %s, %s", el[i - 1], el[i])
    bd[EFFECT_KEY] = EFFECT_KEY
    el.insert(i, EFFECT_KEY)
    new = byml.write(root, inf["version"], inf["endian"])
    r2 = byml.parse(new)
    need(r2["BinaryDict"][EFFECT_KEY] == EFFECT_KEY and r2["EsetbList"][i] == EFFECT_KEY, "EffectFileInfo re-read")
    return new


# ------------------------------------------------------------------------------------------------ stage
def apply(ctx, opts):
    o = opts.resolve()
    eyes = bool(o.look)                 # experimental (look off): no eye glows on Link's own eyes
    smoke = o.at_least("v4")
    rel = ELINK2
    try:
        out = add_blend(ctx.load(ELINK2), eyes)
        if smoke:
            out = add_smoke(out)
        rel = EFFECT_INFO
        efi = add_effect_entry(ctx.load(EFFECT_INFO))
    except (EditError, byml.BymlError, ValueError, KeyError, IndexError, struct.error) as e:
        raise LookError("%s: %s: %s" % (NAME, rel, e)) from None
    if ctx.exists(PLAYER_VSETB):
        raise LookError("%s: %s: the game already has this file" % (NAME, PLAYER_VSETB))
    ctx.put(ELINK2, out, NAME)
    ctx.put(EFFECT_INFO, efi, NAME)
    ctx.put(PLAYER_VSETB, ctx.vanilla(BOSS_VSETB), NAME)
    ctx.report[NAME] = {"eyes": eyes, "smoke": smoke, "elink_size": len(out)}
    return [ELINK2, EFFECT_INFO, PLAYER_VSETB]
