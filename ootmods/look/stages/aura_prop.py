# Look stage aura_prop: the aura smoke follows a property the game code sets (aura off / low). Part of OoT Remake Mods.
"""Stage 10 (design sections 2.1 and 6.3; recipe probe/build_probe S3 + S4).

S3, ELink2 (decompressed, grows by 8 + du bytes):
  * the file-level local property name list gets "OotModsAura" (sorted insert at k); every stored file-level local
    property index >= k (local curves, local Switch / BlendBy containers of every user, both Grid properties) +1
  * user Player_Adult: "OotModsAura" joins its local property list and becomes property record 0 with one property
    trigger (S32 == 1, the condition record the game's own triggers use) that plays the DarkAura Blend; the eye
    glows move into their own Blend "DarkAura_Eyes", which the always trigger now plays (the eyes stay on)
  * no eye glows (aura with experimental and the look off): the property trigger plays DarkAura and the always
    trigger is dropped
S4, RSDB: XLinkPropertyTable gets the row "OotMods" (one S32 property OotModsAura, 0..10, a copy of a plain S32
property of the Player row) and the Player list of XLinkPropertyTableList names it.
The value is set at run time by the game code: off = 0, low = 1 at low hearts.
"""
import copy
import struct

from ..lib import byml
from ..lib.xlink2 import XLink2
from ..lib.xlink2_edit import (need, EditError, NameTable, Guids, key_hash, sorted_insert, user_prefix, pad_user,
                               fix_file, u64, NONE_OFF, CT_SIZE, FH_NUM_LOCAL_PROP_NAMES)
from ..stage import ELINK2, LookError

NAME = "aura_prop"
PT = "RSDB/XLinkPropertyTable.Product.111.rstbl.byml.zs"
PTL = "RSDB/XLinkPropertyTableList.Product.111.rstbl.byml.zs"
INPUTS = (ELINK2, PT, PTL)
NEEDS = ()

USER = "Player_Adult"
PROP = "OotModsAura"
ROOT = "DarkAura"
EYES_BLEND = "DarkAura_Eyes"
EYES = ("DarkAura_EyeGlowR", "DarkAura_EyeGlowL")
SEED = "OotModsProbe/"
# condition record: parent 0, S32, ==, unsolved, local, -1, value 1
COND_S32_EQ1 = bytes.fromhex("0000000001000000ffffffff01000000")
PTRIG_UNKNOWN = 0x4C8D            # flags 0 / unknown of the property trigger the new one is copied from
S32_HASH = 1959857890             # PropertyType of an S32 property in the RSDB tables
TABLE_ROW = "Work/XLink/PropertyTableParam/OotMods.engine__xlink__PropertyTableParam.gyml"
LIST_ROW = "Work/XLink/PropertyTableListParam/Player.engine__xlink__PropertyTableListParam.gyml"
TEMPLATE_ROW = "Work/XLink/PropertyTableParam/Player.engine__xlink__PropertyTableParam.gyml"
PROP_RANGE = (0.0, 10.0)


# ------------------------------------------------------------------------------------------------ S3 ELink
def _bump_indexes(x, users, dm, lpn, k, ui):
    """stored file-level local property indexes >= k: +1 in dm (original coordinates) -> counts"""
    src = x.d
    cnt = {"curve": 0, "switch": 0, "grid": 0, "player_adult": 0, "checked": 0}

    def bump(pos, kind, nm, i):
        v = struct.unpack_from("<h", src, pos)[0]
        need(0 <= v < len(lpn) and lpn[v] == nm, "stored local property index %d at %#x does not name %s", v, pos, nm)
        cnt["checked"] += 1
        if v >= k:
            struct.pack_into("<h", dm, pos, v + 1)
            cnt[kind] += 1
            if i == ui:
                cnt["player_adult"] += 1

    for j in range(x.h["numCurveTable"]):
        o = x.curve_pos + 0x18 * j
        if struct.unpack_from("<H", src, o + 6)[0]:          # global curve: by name, index -1
            need(struct.unpack_from("<h", src, o + 0x14)[0] == -1, "global curve %d carries an index", j)
            continue
        bump(o + 0x14, "curve", x.name(u64(src, o + 8)), None)
    for i, u in enumerate(users):
        base = u["_layout"]["containers"]
        for c in u["callTables"]:
            co = c.get("container")
            if not co:
                continue
            pos = base + c["_paramOff"]
            if "switchVar" in co:
                if co["isGlobal"] or co["isAction"] or co["propertyIndex"] < 0:
                    continue
                bump(pos + 0x1C, "switch", co["switchVar"], i)
            elif co["type"] == "Grid":
                bump(pos + 0x20, "grid", co["prop1"], i)
                bump(pos + 0x22, "grid", co["prop2"], i)
    cnt["bumped"] = cnt["curve"] + cnt["switch"] + cnt["grid"]
    return cnt


def _condition(x, users, van):
    """offset of the S32 == 1 local condition record a game property trigger uses (the lowest one)"""
    src, cpos = x.d, x.h["conditionTablePos"]
    cand = set()
    for u in users:
        at = u["_layout"]["propertyTriggers"]
        for q in range(u["header"]["numPropertyTrigger"]):
            off = u64(src, at + 0x20 * q + 0x10)
            if off not in NONE_OFF and src[cpos + off:cpos + off + 16] == COND_S32_EQ1:
                cand.add(off)
    need(cand, "no property trigger uses an S32 == 1 local condition")
    vx = XLink2(van)
    need(van[vx.h["conditionTablePos"]:vx.h["nameTablePos"]] == src[cpos:x.h["nameTablePos"]],
         "the condition table differs from the game's")
    return min(cand)


def add_property(src, van):
    """S3 on the decompressed ELink (src); van = the game's ELink (its condition table must be unchanged)
    -> (new bytes, report)"""
    x = XLink2(src)
    h = x.h
    lpn = list(x.local_prop_names)
    enc = [s.encode() for s in lpn]
    need(enc == sorted(enc) and len(set(enc)) == len(enc), "file-level local property names not sorted / unique")
    need(PROP not in lpn, "%s is already a local property", PROP)
    k = sum(1 for e in enc if e < PROP.encode())
    new_lpn = lpn[:k] + [PROP] + lpn[k:]
    names_t = NameTable(x)
    need(PROP not in names_t and EYES_BLEND not in names_t, "%s or %s already in the name table", PROP, EYES_BLEND)

    users = [x.read_user(i) for i in range(h["numUser"])]
    ui = x.user_index(USER)
    need(ui is not None, "user %s missing", USER)
    dm = bytearray(src)
    bumps = _bump_indexes(x, users, dm, lpn, k, ui)
    cond_off = _condition(x, users, van)

    u = users[ui]
    B, L, hd = u["offset"], u["_layout"], u["header"]
    cts = u["callTables"]
    nct, nasset, nlp = hd["numCallTable"], hd["numAsset"], hd["numLocalProperty"]
    nactt, nprop, npropt, nalw = (hd["numActionTrigger"], hd["numProperty"], hd["numPropertyTrigger"],
                                  hd["numAlwaysTrigger"])
    names = [c["name"] for c in cts]
    need(names.count(ROOT) == 1 and EYES_BLEND not in names, "%s not unique or %s present", ROOT, EYES_BLEND)
    ri = names.index(ROOT)
    root = cts[ri]
    rc = root.get("container")
    need(rc and rc["type"] == "Blend" and not rc["isBlendByProperty"], "%s is not a plain Blend", ROOT)
    need(rc["childStart"] == ri + 1 and rc["childEnd"] == nct - 1, "%s's children are not the last call tables", ROOT)
    kids = names[ri + 1:]
    need(len(set(kids)) == len(kids), "%s's children names repeat", ROOT)
    eyes = [n for n in EYES if n in kids]
    need(len(eyes) in (0, len(EYES)), "only some eye glows under %s", ROOT)
    smoke = [n for n in kids if n not in EYES]
    need(smoke, "%s has no smoke calls", ROOT)
    need(L["containersEnd"] == L["actionSlots"] and 0 <= L["nextUser"] - L["end"] < 8
         and not any(src[L["end"]:L["nextUser"]]), "%s user layout unexpected", USER)
    cont_len_old = L["containersEnd"] - L["containers"]
    need(root["_paramOff"] + 0x10 == cont_len_old, "%s's container is not the last one", ROOT)
    need(nalw == 1 and u64(src, L["alwaysTriggers"] + 8) == ri * CT_SIZE, "the always trigger does not play %s", ROOT)
    need(npropt >= 1, "%s has no property trigger to copy", USER)
    tail = set(range(ri, nct))
    for t in range(nactt):
        off = u64(src, L["actionTriggers"] + 0x28 * t + 8)
        need(off in NONE_OFF or off // CT_SIZE not in tail, "action trigger %d reaches the aura block", t)
    for q in range(npropt):
        off = u64(src, L["propertyTriggers"] + 0x20 * q + 8)
        need(off in NONE_OFF or off // CT_SIZE not in tail, "property trigger %d reaches the aura block", q)
    for c in cts:
        co = c.get("container")
        if co and c["index"] != ri:
            if co["type"] == "Jump":
                need(co["childStart"] < ri, "jump %d reaches the aura block", c["index"])
            elif co["childEnd"] >= co["childStart"]:
                need(co["childEnd"] < ri, "container %d reaches the aura block", c["index"])
    sidx_old = u["sortedCallTableIdx"]
    need([names[i].encode() for i in sidx_old] == sorted(n.encode() for n in names),
         "%s's sorted call-table index does not sort", USER)
    inv = all([c["assetIndex"] for c in uu["callTables"] if not c["flags"] & 1] == list(range(uu["header"]["numAsset"]))
              for uu in users)
    used = {c["guid"] for c in cts}
    used |= {struct.unpack_from("<I", src, L["actionTriggers"] + 0x28 * t)[0] for t in range(nactt)}
    used |= {struct.unpack_from("<I", src, L["propertyTriggers"] + 0x20 * q)[0] for q in range(npropt)}
    used |= {struct.unpack_from("<I", src, L["alwaysTriggers"] + 0x18 * q)[0] for q in range(nalw)}
    guids = Guids(SEED, used)

    p_name = names_t.noff(PROP)
    idx = {n: names.index(n) for n in kids}
    new_tail = smoke + ([EYES_BLEND] + eyes if eyes else [])
    order_old = list(range(ri + 1)) + [idx[n] if n != EYES_BLEND else None for n in new_tail]
    need(len(order_old) == nct + (1 if eyes else 0), "call-table order length")
    old2new = {o: n for n, o in enumerate(order_old) if o is not None}
    eyes_new = order_old.index(None) if eyes else None
    names_new = [names[o] if o is not None else EYES_BLEND for o in order_old]

    ctb = bytearray()
    next_asset = 0
    eyes_guid = None
    ct0 = L["callTables"]
    for n, o in enumerate(order_old):
        if o is None:
            e_name = names_t.noff(EYES_BLEND)
            eyes_guid = guids.new(EYES_BLEND)
            rec = bytearray(dm[ct0 + CT_SIZE * ri:ct0 + CT_SIZE * ri + CT_SIZE])
            need(struct.unpack_from("<hHii", rec, 8) == (-1, 1, 1, -1), "%s's call table record unexpected", ROOT)
            struct.pack_into("<Q", rec, 0, e_name)
            struct.pack_into("<I", rec, 0x14, eyes_guid)
            struct.pack_into("<I", rec, 0x18, key_hash(EYES_BLEND))
            struct.pack_into("<Q", rec, 0x20, cont_len_old)
        else:
            rec = bytearray(dm[ct0 + CT_SIZE * o:ct0 + CT_SIZE * o + CT_SIZE])
            old_rec = bytes(rec)
            par = struct.unpack_from("<i", rec, 0x10)[0]
            newpar = eyes_new if eyes and names[o] in EYES else (old2new[par] if par >= 0 else par)
            struct.pack_into("<i", rec, 0x10, newpar)
            if inv and not cts[o]["flags"] & 1:
                struct.pack_into("<h", rec, 8, next_asset)
            need((bytes(rec) == old_rec and n == o) or o in tail, "call table %d outside the aura block changed", o)
        if not struct.unpack_from("<H", rec, 0xA)[0] & 1:
            next_asset += 1
        ctb += rec
    need(next_asset == nasset, "asset count changed")

    cont = bytearray(dm[L["containers"]:L["containersEnd"]])
    co = root["_paramOff"]
    need(struct.unpack_from("<ii", cont, co + 4) == (ri + 1, nct - 1), "%s's container children", ROOT)
    struct.pack_into("<i", cont, co + 8, ri + len(smoke))
    if eyes:
        newc = bytearray(cont[co:co + 0x10])
        struct.pack_into("<ii", newc, 4, eyes_new + 1, eyes_new + len(eyes))
        cont += newc

    sidx = [old2new[v] for v in sidx_old]
    sidx = sorted_insert(sidx, names_new, [eyes_new] if eyes else [])

    ulp = u["localProperties"]
    ue = [s.encode() for s in ulp]
    need(ue == sorted(ue) and PROP not in ulp, "%s's local property list not sorted or has %s", USER, PROP)
    lj = sum(1 for e in ue if e < PROP.encode())
    lp_offs = [u64(dm, B + 0x38 + 8 * j) for j in range(nlp)]
    lp_offs.insert(lj, p_name)

    hdr = bytearray(dm[B:B + 0x38])
    struct.pack_into("<h", hdr, 4, nlp + 1)
    struct.pack_into("<I", hdr, 8, len(order_old))
    struct.pack_into("<I", hdr, 0x20, nprop + 1)
    struct.pack_into("<I", hdr, 0x24, npropt + 1)
    struct.pack_into("<I", hdr, 0x28, 1 if eyes else 0)
    up0 = B + 0x38 + 8 * nlp
    up_bytes = dm[up0:up0 + 4 * len(x.user_param_defs)]
    pre = user_prefix(hdr + b"".join(struct.pack("<Q", v) for v in lp_offs) + up_bytes, B, sidx)

    slot_act = dm[L["actionSlots"]:L["actionTriggers"]]
    actt = bytearray(dm[L["actionTriggers"]:L["properties"]])
    for t in range(nactt):
        off = u64(actt, 0x28 * t + 8)
        if off not in NONE_OFF:
            struct.pack_into("<Q", actt, 0x28 * t + 8, old2new[off // CT_SIZE] * CT_SIZE)
    need(bytes(actt) == dm[L["actionTriggers"]:L["properties"]], "action triggers moved")
    pnames = [p["name"] for p in u["properties"]]
    sj = [s.encode("cp932") for s in pnames]
    need(sj == sorted(sj), "%s's property records not in Shift-JIS order", USER)
    need(all(PROP.encode("cp932") < s for s in sj), "%s does not sort first among %s's properties", PROP, USER)
    need(all(p["triggerStart"] == q and p["triggerEnd"] == q for q, p in enumerate(u["properties"])),
         "%s's property k does not own trigger k", USER)
    props = bytearray(dm[L["properties"]:L["propertyTriggers"]])
    for q in range(nprop):
        need(struct.unpack_from("<I", props, 0x18 * q + 20)[0] == 0, "property record %d tail", q)
        s, e = struct.unpack_from("<ii", props, 0x18 * q + 12)
        struct.pack_into("<ii", props, 0x18 * q + 12, s + 1, e + 1)
    props = struct.pack("<QIiiI", p_name, 0, 0, 0, 0) + props
    ptr = bytearray(dm[L["propertyTriggers"]:L["alwaysTriggers"]])
    for q in range(npropt):
        off = u64(ptr, 0x20 * q + 8)
        if off not in NONE_OFF:
            struct.pack_into("<Q", ptr, 0x20 * q + 8, old2new[off // CT_SIZE] * CT_SIZE)
    need(bytes(ptr) == dm[L["propertyTriggers"]:L["alwaysTriggers"]], "property triggers moved")
    tmpl = bytearray(ptr[0:0x20])
    need(struct.unpack_from("<HH", tmpl, 4) == (0, PTRIG_UNKNOWN) and u64(tmpl, 0x18) in NONE_OFF,
         "property trigger 0 is not a plain trigger to copy")
    pg = guids.new(PROP)
    struct.pack_into("<I", tmpl, 0, pg)
    struct.pack_into("<Q", tmpl, 8, ri * CT_SIZE)
    struct.pack_into("<Q", tmpl, 0x10, cond_off)
    ptr = tmpl + ptr
    if eyes:
        alw = bytearray(dm[L["alwaysTriggers"]:L["end"]])
        struct.pack_into("<Q", alw, 8, eyes_new * CT_SIZE)
    else:
        alw = b""

    body = ctb + cont
    newuser = bytearray(pre + body + slot_act + actt + props + ptr + alw)
    struct.pack_into("<Q", newuser, 0x30, len(pre) + len(body))
    newuser, du = pad_user(newuser, L["nextUser"] - B)

    LP = h["localPropertyNameRefTablePos"]
    ins = LP + 8 * k
    S = 8
    need(h["triggerOverwriteParamTablePos"] < LP and h["exRegionPos"] >= ins and min(x.user_offsets) >= ins,
         "file layout around the local property names unexpected")
    tail_names = names_t.padded(h["nameTablePos"] + S + du)
    out = (bytearray(dm[:ins]) + struct.pack("<Q", p_name) + dm[ins:B] + newuser + dm[L["nextUser"]:h["nameTablePos"]]
           + tail_names)
    struct.pack_into("<I", out, FH_NUM_LOCAL_PROP_NAMES, h["numLocalPropertyNameRefTable"] + 1)
    fix_file(out, x, B, du, S, ("exRegionPos",))
    out = bytes(out)

    # self-checks
    y = XLink2(out)
    need(y.local_prop_names == new_lpn and y.local_enum_names == x.local_enum_names, "local property names")
    for i in range(y.h["numUser"]):
        if i != ui:
            nu, ou = y.read_user(i), users[i]
            need(out[nu["offset"]:nu["_layout"]["nextUser"]] == dm[ou["offset"]:ou["_layout"]["nextUser"]],
                 "user %d changed beyond its index fields", i)
    nu = y.read_user(ui)
    need(nu["localProperties"][lj] == PROP and nu["properties"][0]["name"] == PROP, "property not in place")
    ncts = nu["callTables"]
    need([c["name"] for c in ncts] == names_new, "call-table names after the edit")
    r2 = ncts[ri]["container"]
    need([ncts[j]["name"] for j in range(r2["childStart"], r2["childEnd"] + 1)] == smoke, "%s's children", ROOT)
    if eyes:
        e2 = ncts[eyes_new]["container"]
        need(e2["type"] == "Blend" and [ncts[j]["name"] for j in range(e2["childStart"], e2["childEnd"] + 1)] == eyes,
             "%s's children", EYES_BLEND)
    pt0 = nu["propertyTriggers"][0]
    c0 = pt0["condition"] or {}
    need(pt0["callTable"]["name"] == ROOT and c0.get("propType") == "S32" and c0.get("compare") == "=="
         and c0.get("value") == 1 and c0.get("isGlobal") == 0, "property trigger 0 reads back wrong")
    need([a["callTable"]["name"] for a in nu["alwaysTriggers"]] == ([EYES_BLEND] if eyes else []),
         "always triggers read back wrong")
    need(nu["_check_numAsset"][0] == nu["_check_numAsset"][1], "asset count")
    rep = {"k": k, "bumped": bumps["bumped"], "bumped_by_kind": {kd: bumps[kd] for kd in ("curve", "switch", "grid")},
           "bumped_player_adult": bumps["player_adult"], "checked": bumps["checked"], "condition": cond_off,
           "eyes": bool(eyes), "property_guid": pg, "eyes_guid": eyes_guid, "grew": len(out) - len(src)}
    return out, rep


# ------------------------------------------------------------------------------------------------ S4 RSDB
def _parse_exact(d, rel):
    inf = byml.info(d)
    need(inf["endian"] == "<", "%s is not little-endian", rel)
    root = byml.parse(d)
    need(byml.write(root, version=inf["version"], endian="<") == d, "%s does not re-serialize exactly", rel)
    return root, inf["version"]


def add_table_row(d):
    """XLinkPropertyTable with the OotMods row -> (bytes, insert index)"""
    root, ver = _parse_exact(d, PT)
    ids = [r["__RowId"] for r in root]
    enc = [i.encode() for i in ids]
    need(enc == sorted(enc), "property table rows not sorted by __RowId bytes")
    need(TABLE_ROW not in ids and TEMPLATE_ROW in ids, "property table rows unexpected")
    need(all(p["PropertyName"] != PROP for r in root for p in r["Properties"]), "%s already in the table", PROP)
    trow = root[ids.index(TEMPLATE_ROW)]
    cand = [p for p in trow["Properties"] if int(p["PropertyType"]) == S32_HASH and list(p["EnumParam"]["Entries"]) == []
            and not p["EnumParam"]["IsCreateEntriesInRuntime"] and not p["EnumParam"]["IsSpecifyEnumValue"]]
    need(cand, "no plain S32 property in the template row")
    tnode = cand[0]
    node = copy.deepcopy(tnode)
    node["PropertyName"] = PROP
    node["Minimum"] = type(tnode["Minimum"])(PROP_RANGE[0])
    node["Maximum"] = type(tnode["Maximum"])(PROP_RANGE[1])
    row = {"Properties": [node], "__RowId": TABLE_ROW}
    k = sum(1 for e in enc if e < TABLE_ROW.encode())
    new_root = list(root)
    new_root.insert(k, row)
    nd = byml.write(new_root, version=ver, endian="<")
    back = byml.parse(nd)
    need(len(back) == len(root) + 1 and byml.same(back[k], row), "new row reads back wrong")
    need(all(byml.same(a, b) for a, b in zip(back[:k] + back[k + 1:], root)), "other rows changed")
    return nd, k


def add_list_entry(d):
    """XLinkPropertyTableList with OotMods appended to the Player list -> bytes"""
    root, ver = _parse_exact(d, PTL)
    ids = [r["__RowId"] for r in root]
    need(LIST_ROW in ids, "no Player list row")
    li = ids.index(LIST_ROW)
    old_tables = list(root[li]["Tables"])
    need(TABLE_ROW not in old_tables, "the Player list already names the OotMods table")
    new_root = list(root)
    nrow = dict(root[li])
    nrow["Tables"] = old_tables + [TABLE_ROW]        # a new list object: never touch a shared one
    new_root[li] = nrow
    nd = byml.write(new_root, version=ver, endian="<")
    back = byml.parse(nd)
    need(len(back) == len(root) and list(back[li]["Tables"]) == old_tables + [TABLE_ROW], "list reads back wrong")
    need(all(byml.same(a, b) for j, (a, b) in enumerate(zip(back, root)) if j != li), "other list rows changed")
    return nd


def apply(ctx, opts):
    rel = ELINK2
    try:
        out, rep = add_property(ctx.load(ELINK2), ctx.vanilla(ELINK2))
        rel = PT
        pt, k = add_table_row(ctx.load(PT))
        rel = PTL
        ptl = add_list_entry(ctx.load(PTL))
    except (EditError, byml.BymlError, ValueError, KeyError, IndexError, TypeError, struct.error) as e:
        raise LookError("%s: %s: %s" % (NAME, rel, e)) from None
    ctx.put(ELINK2, out, NAME)
    ctx.put(PT, pt, NAME)
    ctx.put(PTL, ptl, NAME)
    rep["table_row_at"] = k
    ctx.report[NAME] = rep
    return [ELINK2, PT, PTL]
