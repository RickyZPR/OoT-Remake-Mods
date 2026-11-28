# XLink2 (ELink2) reader plus asset-param write-back; layouts from dt-12345/xlink2 and nintendo-formats.com. Part of OoT Remake Mods.
"""Read-only parser for xlink2 databases (XLNK version 0x24 / ELink2 TotK, 64-bit layout "EXKing").

Struct layouts follow the public notes of dt-12345/xlink2 (src/include/res/*.hpp, read on GitHub, not downloaded)
and kinnay's nintendo-formats.com XLINK page; all sizes and offsets were re-checked against the TotK/OoT file here.

"""
import struct, sys, os, json, zlib, bisect

CONTAINER_TYPES = {0: "Switch", 1: "Random", 2: "Random2", 3: "Blend", 4: "Sequence", 5: "Grid", 6: "Jump"}
REF_TYPES = {0: "Direct", 1: "String", 2: "Curve", 3: "RandomLinear", 4: "ArrangeParam", 5: "Bitfield"}
PARAM_TYPES = {0: "Int", 1: "Float", 2: "Bool", 3: "Enum", 4: "String", 5: "Custom"}
PROP_TYPES = {0: "Enum", 1: "S32", 2: "F32", 3: "Bool", 4: "S32b", 5: "F32b"}
CMP_TYPES = {0: "==", 1: ">", 2: ">=", 3: "<", 4: "<=", 5: "!="}
ACT_TRIG_TYPES = {0: "OneShot", 2: "Always", 3: "OnLeave", 4: "Previous"}


class XLink2:
    def __init__(self, data):
        self.d = data
        u32 = self.u32
        if data[:4] != b"XLNK":
            raise ValueError("not XLNK")
        self.h = h = {}
        h["dataSize"] = u32(4)
        h["version"] = u32(8)
        h["numResParam"] = u32(0xC)
        h["numResAssetParam"] = u32(0x10)
        h["numResTriggerOverwriteParam"] = u32(0x14)
        h["triggerOverwriteParamTablePos"] = self.u64(0x18)
        h["localPropertyNameRefTablePos"] = self.u64(0x20)
        (h["numLocalPropertyNameRefTable"], h["numLocalPropertyEnumNameRefTable"], h["numDirectValueTable"],
         h["numRandomTable"], h["numCurveTable"], h["numCurvePointTable"]) = struct.unpack_from("<6I", data, 0x28)
        h["exRegionPos"] = self.u64(0x40)
        h["numUser"] = u32(0x48)
        h["conditionTablePos"] = self.u64(0x50)
        h["nameTablePos"] = self.u64(0x58)
        if h["version"] != 0x24:
            raise ValueError("version %#x not handled" % h["version"])
        n = h["numUser"]
        self.user_hashes = list(struct.unpack_from("<%dI" % n, data, 0x60))
        p = (0x60 + 4 * n + 7) & ~7
        self.user_offsets = list(struct.unpack_from("<%dQ" % n, data, p))
        p += 8 * n
        self.pdt_pos = p
        self._read_pdt(p)
        # global tables after the local property name refs
        lp = h["localPropertyNameRefTablePos"]
        self.local_prop_names = [self.name(x) for x in struct.unpack_from("<%dQ" % h["numLocalPropertyNameRefTable"], data, lp)]
        lp += 8 * h["numLocalPropertyNameRefTable"]
        self.local_enum_names = [self.name(x) for x in struct.unpack_from("<%dQ" % h["numLocalPropertyEnumNameRefTable"], data, lp)]
        lp += 8 * h["numLocalPropertyEnumNameRefTable"]
        self.direct_pos = lp
        self.random_pos = lp + 4 * h["numDirectValueTable"]
        self.curve_pos = self.random_pos + 8 * h["numRandomTable"]
        self.curvept_pos = self.curve_pos + 0x18 * h["numCurveTable"]
        self.after_curvepts = self.curvept_pos + 8 * h["numCurvePointTable"]
        self.used_names = set()
        self.used_tow = set()
        self.used_asset_params = set()

    # ---- primitives
    def u8(self, o): return self.d[o]
    def u16(self, o): return struct.unpack_from("<H", self.d, o)[0]
    def s16(self, o): return struct.unpack_from("<h", self.d, o)[0]
    def u32(self, o): return struct.unpack_from("<I", self.d, o)[0]
    def s32(self, o): return struct.unpack_from("<i", self.d, o)[0]
    def f32(self, o): return struct.unpack_from("<f", self.d, o)[0]
    def u64(self, o): return struct.unpack_from("<Q", self.d, o)[0]

    def cstr(self, o):
        e = self.d.index(b"\0", o)
        return self.d[o:e].decode("utf-8", "replace")

    def name(self, off):
        """Global name table string; checks the offset lands at a string start."""
        base = self.h["nameTablePos"]
        o = base + off
        if not (base <= o < self.h["dataSize"]):
            raise ValueError("name offset %#x outside name table" % off)
        if o > base and self.d[o - 1] != 0:
            raise ValueError("name offset %#x not at a string start" % off)
        if hasattr(self, "used_names"):
            self.used_names.add(off)
        return self.cstr(o)

    # ---- param define table
    def _read_pdt(self, p):
        d = self.d
        total, nuser, nasset, ncustom, ntrig = struct.unpack_from("<5i", d, p)
        self.pdt = {"pos": p, "totalSize": total, "userParamCount": nuser, "assetParamCount": nasset,
                    "customAssetParamCount": ncustom, "triggerParamCount": ntrig}
        ent = p + 0x18
        nent = nuser + nasset + ntrig
        strbase = ent + 0x18 * nent
        defs = []
        for i in range(nent):
            o = ent + 0x18 * i
            noff, typ, val = self.u64(o), self.u32(o + 8), self.u64(o + 0x10)
            nm = self.cstr(strbase + noff)
            if typ == 4:
                dv = self.cstr(strbase + val)
            elif typ == 1:
                dv = struct.unpack("<f", struct.pack("<I", val & 0xFFFFFFFF))[0]
            else:
                dv = val
            defs.append({"name": nm, "type": PARAM_TYPES.get(typ, typ), "default": dv})
        self.user_param_defs = defs[:nuser]
        self.asset_param_defs = defs[nuser:nuser + nasset]
        self.trigger_param_defs = defs[nuser + nasset:]
        self.asset_param_pos = (p + total + 7) & ~7

    # ---- params
    def resolve(self, packed, pdef):
        ref = packed >> 24
        val = packed & 0xFFFFFF
        typ = pdef["type"]
        if ref == 0:  # direct
            o = self.direct_pos + 4 * val
            if val >= self.h["numDirectValueTable"]:
                raise ValueError("direct index out of range")
            if typ == "Float":
                return self.f32(o)
            if typ == "Bool":
                return bool(self.u32(o))
            return self.s32(o)
        if ref == 1:
            return self.name(val)
        if ref == 2:
            if val >= self.h["numCurveTable"]:
                raise ValueError("curve index out of range")
            o = self.curve_pos + 0x18 * val
            start, npt, ctype, isg = struct.unpack_from("<4H", self.d, o)
            pn = self.u64(o + 8)
            pts = [struct.unpack_from("<2f", self.d, self.curvept_pos + 8 * (start + k)) for k in range(npt)]
            return {"curve": {"prop": self.name(pn) if isg else None, "propNameOff": pn, "isGlobal": isg,
                              "propIndex": self.s16(o + 0x14), "type": ctype, "points": pts}}
        if ref == 3 or 6 <= ref <= 0x11:
            if val >= self.h["numRandomTable"]:
                raise ValueError("random index out of range")
            mn, mx = struct.unpack_from("<2f", self.d, self.random_pos + 8 * val)
            return {"random": REF_TYPES.get(ref, ref), "min": mn, "max": mx}
        if ref == 4:
            pass
        if ref == 5:
            return {"bitfield": self.u32(self.direct_pos + 4 * val)}
        return {"ref": ref, "value": val}

    def resolve_ref(self, packed, pdef):
        ref = packed >> 24
        if ref == 4:  # ArrangeParam -> exRegion offset
            o = self.h["exRegionPos"] + (packed & 0xFFFFFF)
            n = self.u32(o)
            groups = []
            q = o + 8
            for k in range(n):
                groups.append({"name": self.name(self.u64(q)), "limitType": self.u8(q + 8),
                               "threshold": struct.unpack_from("<b", self.d, q + 9)[0], "includeFading": self.u8(q + 10)})
                q += 0x10
            return {"arrange": groups, "rawCount": n}
        return self.resolve(packed, pdef)

    def read_masked(self, o, defs, mask_bytes):
        mask = self.u64(o) if mask_bytes == 8 else self.u32(o)
        q = o + mask_bytes
        out = {}
        for i in range(64 if mask_bytes == 8 else 32):
            if mask >> i & 1:
                if i >= len(defs):
                    raise ValueError("mask bit %d beyond %d defs" % (i, len(defs)))
                packed = self.u32(q)
                out[defs[i]["name"]] = self.resolve_ref(packed, defs[i])
                q += 4
        return out, q

    def tow(self, off):
        if off in (0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
            return None
        self.used_tow.add(off)
        r, _ = self.read_masked(self.h["triggerOverwriteParamTablePos"] + off, self.trigger_param_defs, 4)
        return r

    def condition(self, off):
        if off in (0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
            return None
        o = self.h["conditionTablePos"] + off
        if o == self.h["nameTablePos"]:
            # seen 3 times (Enemy_Dekubaba, Obj_InsideTheDekuTree_Stopper_A_01, Animal_Horse_For_Zelda):
            # offset == table size, i.e. points one past the last condition. Treated as "no condition".
            return {"pastEnd": True}
        if not (self.h["conditionTablePos"] <= o < self.h["nameTablePos"]):
            raise ValueError("condition offset outside table")
        pct = self.u32(o)
        c = {"parent": CONTAINER_TYPES.get(pct, pct)}
        if pct in (1, 2):
            c["weight"] = self.f32(o + 4)
        elif pct == 3:
            c.update(min=self.f32(o + 4), max=self.f32(o + 8), minOp=self.u8(o + 12), maxOp=self.u8(o + 13))
        elif pct == 4:
            c["forceContinue"] = self.u32(o + 4)
        else:
            pt, ct, solved, glob = self.d[o + 4:o + 8]
            a = self.u32(o + 8)
            v = self.u32(o + 12)
            c.update(propType=PROP_TYPES.get(pt, pt), compare=CMP_TYPES.get(ct, ct), isSolved=solved, isGlobal=glob)
            if pt == 2 or pt == 5:
                c["value"] = struct.unpack("<f", struct.pack("<I", v))[0]
            elif pt == 0:
                c["value"] = v
                c["enumIndexOrHash"] = a
                if not glob and a < len(self.local_enum_names):
                    c["enumName"] = self.local_enum_names[a]
            else:
                c["value"] = struct.unpack("<i", struct.pack("<I", v))[0]
                c["actionHashOrIdx"] = a
        return c

    # ---- users
    def user_index(self, name_or_hash):
        h = name_or_hash if isinstance(name_or_hash, int) else zlib.crc32(name_or_hash.encode())
        i = bisect.bisect_left(self.user_hashes, h)
        if i < len(self.user_hashes) and self.user_hashes[i] == h:
            return i
        return None

    def user_end(self, i):
        start = self.user_offsets[i]
        later = sorted(o for o in self.user_offsets if o > start)
        return later[0] if later else self.h["conditionTablePos"]

    def read_user(self, i):
        d = self.d
        base = self.user_offsets[i]
        u = {"hash": "%08x" % self.user_hashes[i], "offset": base}
        isSetup, nlp, unk = struct.unpack_from("<IhH", d, base)
        (nct, nasset, nrand, nslot, nact, nactt, nprop, npropt, nalw) = struct.unpack_from("<9I", d, base + 8)
        ttp = self.u64(base + 0x30)
        u["header"] = dict(isSetup=isSetup, numLocalProperty=nlp, unknown=unk, numCallTable=nct, numAsset=nasset,
                           numRandomContainer=nrand, numActionSlot=nslot, numAction=nact, numActionTrigger=nactt,
                           numProperty=nprop, numPropertyTrigger=npropt, numAlwaysTrigger=nalw, triggerTablePos=ttp)
        p = base + 0x38
        u["localProperties"] = [self.name(self.u64(p + 8 * k)) for k in range(nlp)]
        p += 8 * nlp
        nup = len(self.user_param_defs)
        up = {}
        for k in range(nup):
            up[self.user_param_defs[k]["name"]] = self.resolve_ref(self.u32(p), self.user_param_defs[k])
            p += 4
        u["userParams"] = up
        u["sortedCallTableIdx"] = list(struct.unpack_from("<%dH" % nct, d, p))
        p += 2 * nct
        p = (p + 3) & ~3          # only 4-aligned: 0x30-byte call tables may start at 4 mod 8
        act_pos = p
        cont_pos = act_pos + 0x30 * nct
        slot_pos = base + ttp
        action_pos = slot_pos + 0x10 * nslot
        actt_pos = action_pos + 0x10 * nact
        prop_pos = actt_pos + 0x28 * nactt
        propt_pos = prop_pos + 0x18 * nprop
        alw_pos = propt_pos + 0x20 * npropt
        end_pos = alw_pos + 0x18 * nalw
        u["_layout"] = dict(callTables=act_pos, containers=cont_pos, actionSlots=slot_pos, actions=action_pos,
                            actionTriggers=actt_pos, properties=prop_pos, propertyTriggers=propt_pos,
                            alwaysTriggers=alw_pos, end=end_pos, nextUser=self.user_end(i))
        cts = []
        n_assets = 0
        n_cont_rand = 0
        cont_bytes_max = 0
        for k in range(nct):
            o = act_pos + 0x30 * k
            noff = self.u64(o)
            ct = {"index": k, "name": self.name(noff), "assetIndex": self.s16(o + 8), "flags": self.u16(o + 0xA),
                  "emitCount": self.s32(o + 0xC), "parentIndex": self.s32(o + 0x10), "guid": self.u32(o + 0x14),
                  "keyHash": "%08x" % self.u32(o + 0x18)}
            poff = self.u64(o + 0x20)
            ct["condition"] = self.condition(self.u64(o + 0x28))
            if ct["flags"] & 1:
                co = cont_pos + poff
                typ = d[co]
                c = {"type": CONTAINER_TYPES.get(typ, typ), "isBlendByProperty": d[co + 1], "maxDepth": d[co + 2],
                     "childStart": self.s32(co + 4), "childEnd": self.s32(co + 8)}
                size = 0x10
                if typ == 0 or (typ == 3 and d[co + 1]):
                    c["switchVar"] = self.name(self.u64(co + 0x10)) if self.u64(co + 0x10) != 0xFFFFFFFFFFFFFFFF else None
                    c["unknown"] = self.u32(co + 0x18)
                    c["propertyIndex"] = self.s16(co + 0x1C)
                    c["isGlobal"] = d[co + 0x1E]
                    c["isAction"] = d[co + 0x1F]
                    size = 0x20
                elif typ == 5:
                    c["prop1"] = self.name(self.u64(co + 0x10))
                    c["prop2"] = self.name(self.u64(co + 0x18))
                    size = 0x28
                elif typ == 6:
                    size = 0x10
                if typ in (1, 2):
                    n_cont_rand += 1
                cont_bytes_max = max(cont_bytes_max, poff + size)
                ct["container"] = c
                ct["_paramOff"] = poff
            else:
                n_assets += 1
                self.used_asset_params.add(poff)
                params, _ = self.read_masked(self.asset_param_pos + poff, self.asset_param_defs, 8)
                ct["params"] = params
                ct["_paramOff"] = poff
            cts.append(ct)
        # Conditions only count under Switch / Random / BlendBy / Sequence parents; plain Blend, Grid and Jump
        # children carry a stale offset that the runtime ignores (dt-12345 ResolveAssetCallTable).
        for ct in cts:
            c = ct.get("container")
            if not c:
                continue
            if c["type"] == "Jump":
                # jump target = childStart (another call table, not a child); -1 = no target / depth exceeded
                if c["childStart"] >= nct:
                    raise ValueError("jump target out of range")
                c["jumpTarget"] = cts[c["childStart"]]["name"] if c["childStart"] >= 0 else None
                continue
            plain = c["type"] in ("Blend", "Grid", "Jump") and not (c["type"] == "Blend" and c["isBlendByProperty"])
            for ch in range(c["childStart"], c["childEnd"] + 1):
                if not (0 <= ch < nct):
                    raise ValueError("container child index out of range: ct %d %s type %s %d..%d nct %d" % (ct["index"], ct["name"], c["type"], c["childStart"], c["childEnd"], nct))
                if cts[ch]["parentIndex"] != ct["index"]:
                    raise ValueError("child %d parentIndex %d != %d" % (ch, cts[ch]["parentIndex"], ct["index"]))
                if plain and cts[ch].get("condition") is not None:
                    cts[ch]["conditionIgnored"] = cts[ch]["condition"]
                    cts[ch]["condition"] = None
        u["callTables"] = cts
        u["_check_numAsset"] = (n_assets, nasset)
        u["_check_numRandom"] = (n_cont_rand, nrand)
        u["_layout"]["containersEnd"] = cont_pos + cont_bytes_max

        def ct_ref(off):
            if off in (0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
                return None
            if off % 0x30:
                raise ValueError("call table offset %#x not a multiple of 0x30" % off)
            k = off // 0x30
            if k >= nct:
                raise ValueError("call table offset beyond table")
            return {"index": k, "name": cts[k]["name"]}

        slots = []
        for s in range(nslot):
            o = slot_pos + 0x10 * s
            sl = {"name": self.name(self.u64(o)), "actionStart": self.s16(o + 8), "actionEnd": self.s16(o + 10), "actions": []}
            for a in range(sl["actionStart"], sl["actionEnd"] + 1 if sl["actionEnd"] >= sl["actionStart"] else sl["actionStart"]):
                pass
            slots.append(sl)
        actions = []
        for a in range(nact):
            o = action_pos + 0x10 * a
            actions.append({"name": self.name(self.u64(o)), "triggerStart": self.s16(o + 8), "isPrefix": d[o + 10],
                            "triggerEnd": self.s32(o + 12)})
        atrigs = []
        for t in range(nactt):
            o = actt_pos + 0x28 * t
            flags = self.u16(o + 0x1C)
            ttype = flags & 0xF
            raw = self.u64(o + 0x10)
            tr = {"guid": self.u32(o), "unknown1": self.s32(o + 4), "callTable": ct_ref(self.u64(o + 8)),
                  "endFrame": self.s32(o + 0x18), "flags": flags, "unknown2": self.u16(o + 0x1E),
                  "overwrite": self.tow(self.u64(o + 0x20))}
            if flags & (1 << 4):  # Previous
                tr["previousAction"] = self.name(raw) if raw != 0xFFFFFFFFFFFFFFFF else None
            else:
                tr["startFrame"] = struct.unpack("<i", struct.pack("<I", raw & 0xFFFFFFFF))[0]
            tr["_typeBits"] = [ACT_TRIG_TYPES.get(b, b) for b in range(16) if flags >> b & 1]
            atrigs.append(tr)
        # nest
        for sl in slots:
            for a in range(sl["actionStart"], sl["actionEnd"]):
                pass
        u["actionSlots"] = slots
        u["actions"] = actions
        u["actionTriggers"] = atrigs
        props = []
        for k in range(nprop):
            o = prop_pos + 0x18 * k
            props.append({"name": self.name(self.u64(o)), "isGlobal": self.u32(o + 8), "triggerStart": self.s32(o + 12),
                          "triggerEnd": self.s32(o + 16)})
        ptrigs = []
        for k in range(npropt):
            o = propt_pos + 0x20 * k
            ptrigs.append({"guid": self.u32(o), "flags": self.u16(o + 4), "unknown": self.u16(o + 6),
                           "callTable": ct_ref(self.u64(o + 8)), "condition": self.condition(self.u64(o + 0x10)),
                           "overwrite": self.tow(self.u64(o + 0x18))})
        u["properties"] = props
        u["propertyTriggers"] = ptrigs
        alw = []
        for k in range(nalw):
            o = alw_pos + 0x18 * k
            alw.append({"guid": self.u32(o), "flags": self.u16(o + 4), "unknown": self.u16(o + 6),
                        "callTable": ct_ref(self.u64(o + 8)), "overwrite": self.tow(self.u64(o + 0x10))})
        u["alwaysTriggers"] = alw
        return u


def nest(u):
    """Readable tree: slots -> actions -> triggers; call table children."""
    out = {"hash": u["hash"], "header": u["header"], "localProperties": u["localProperties"], "userParams": u["userParams"]}
    slots = []
    for sl in u["actionSlots"]:
        acts = []
        for a in range(sl["actionStart"], sl["actionEnd"] + 1):   # ranges are inclusive
            act = dict(u["actions"][a])
            act["triggers"] = u["actionTriggers"][act["triggerStart"]:act["triggerEnd"] + 1] if act["triggerEnd"] >= act["triggerStart"] else []
            acts.append(act)
        slots.append({"name": sl["name"], "actionRange": [sl["actionStart"], sl["actionEnd"]], "actions": acts})
    out["actionSlots"] = slots
    props = []
    for p in u["properties"]:
        pp = dict(p)
        pp["triggers"] = u["propertyTriggers"][p["triggerStart"]:p["triggerEnd"] + 1] if p["triggerEnd"] >= p["triggerStart"] else []
        props.append(pp)
    out["properties"] = props
    out["alwaysTriggers"] = u["alwaysTriggers"]
    out["callTables"] = u["callTables"]
    out["sortedCallTableIdx"] = u["sortedCallTableIdx"]
    out["_layout"] = u["_layout"]
    return out




# ------------------------------------------------------------------ write-back (OoT Remake Mods)
# Method (proven in game by the Dark Link aura and red Navi): new asset-param records are appended at the end of the
# asset-param region (P = triggerOverwriteParamTablePos); old records never change, so every other user keeps its
# values. Everything after P moves by S (the appended length, a multiple of 8): the header positions TOW table,
# local property names, exRegion, condition table and name table, and every user offset. Chosen call tables are
# then repointed (their paramOff, call table +0x20, relative to the asset-param region start).
REF_DIRECT = 0
CT_SIZE, CT_PARAM_OFF = 0x30, 0x20


class XLinkWriteError(Exception):
    pass


def f32_bits(v):
    return struct.unpack("<I", struct.pack("<f", v))[0]


def asset_bit(x, name):
    """bit (index in the asset param define table) of the asset param `name`"""
    for i, d in enumerate(x.asset_param_defs):
        if d["name"] == name:
            return i
    raise XLinkWriteError("the ELink file has no asset param %r" % name)


def direct_index(x, value, kind="Float"):
    """first index of `value` in the direct value table (packed value for ref type 0 = that index)"""
    bits = f32_bits(value) if kind == "Float" else value & 0xFFFFFFFF
    for j in range(x.h["numDirectValueTable"]):
        if x.u32(x.direct_pos + 4 * j) == bits:
            return j
    raise XLinkWriteError("the value %r is not in this ELink file's direct value table (%d entries); a preset can only "
                          "use values the game file already has" % (value, x.h["numDirectValueTable"]))


def record_at(x, param_off):
    """(mask, [packed u32 values]) of the asset-param record at param_off (relative to the region start)"""
    o = x.asset_param_pos + param_off
    m = x.u64(o)
    return m, [x.u32(o + 8 + 4 * k) for k in range(bin(m).count("1"))]


def build_record(mask, vals, setbits):
    """record bytes: the template (mask, vals) with {bit: packed} set (inserted or replaced), values in bit order"""
    cur = {}
    k = 0
    for i in range(64):
        if mask >> i & 1:
            cur[i] = vals[k]
            k += 1
    cur.update(setbits)
    m = 0
    for b in cur:
        m |= 1 << b
    return struct.pack("<Q", m) + b"".join(struct.pack("<I", cur[b]) for b in sorted(cur))


def append_records(src, records, repoint):
    """src: decompressed XLNK bytes. records: [record bytes]. repoint: {(user index, call table index): record number}.
    -> new XLNK bytes with the records appended at P and the call tables pointing at them."""
    x = XLink2(src)
    h = x.h
    P = h["triggerOverwriteParamTablePos"]
    region_len = P - x.asset_param_pos
    if P % 4 or region_len % 4:
        raise XLinkWriteError("asset-param region end %#x is not 4-aligned" % P)
    if not min(x.user_offsets) > P:
        raise XLinkWriteError("a user starts before the asset-param region end")
    for key in ("triggerOverwriteParamTablePos", "localPropertyNameRefTablePos", "exRegionPos", "conditionTablePos",
                "nameTablePos"):
        if h[key] < P:
            raise XLinkWriteError("%s %#x lies before the asset-param region end" % (key, h[key]))
    blob = bytearray()
    offs = []
    nvals = 0
    for rec in records:
        if len(rec) < 8 or (len(rec) - 8) % 4 or bin(struct.unpack_from("<Q", rec)[0]).count("1") != (len(rec) - 8) // 4:
            raise XLinkWriteError("bad record (%d bytes)" % len(rec))
        offs.append(region_len + len(blob))
        blob += rec
        nvals += (len(rec) - 8) // 4
    S = len(blob)
    if S % 8:
        raise XLinkWriteError("the new records are %d bytes, not a multiple of 8 (alignment after P would change)" % S)
    out = bytearray(src[:P]) + blob + src[P:]
    struct.pack_into("<I", out, 4, len(out))
    struct.pack_into("<I", out, 0xC, h["numResParam"] + nvals)
    struct.pack_into("<I", out, 0x10, h["numResAssetParam"] + len(records))
    for pos, key in ((0x18, "triggerOverwriteParamTablePos"), (0x20, "localPropertyNameRefTablePos"),
                     (0x40, "exRegionPos"), (0x50, "conditionTablePos"), (0x58, "nameTablePos")):
        struct.pack_into("<Q", out, pos, h[key] + S)
    uo = (0x60 + 4 * h["numUser"] + 7) & ~7
    for i, o in enumerate(x.user_offsets):
        struct.pack_into("<Q", out, uo + 8 * i, o + S)
    layouts = {}
    for (ui, k), r in sorted(repoint.items()):
        if ui not in layouts:
            layouts[ui] = x.read_user(ui)
        u = layouts[ui]
        if not 0 <= k < u["header"]["numCallTable"] or "params" not in u["callTables"][k]:
            raise XLinkWriteError("user %d call table %d has no asset params" % (ui, k))
        fp = u["_layout"]["callTables"] + CT_SIZE * k + CT_PARAM_OFF
        if struct.unpack_from("<Q", src, fp)[0] != u["callTables"][k]["_paramOff"]:
            raise XLinkWriteError("user %d call table %d: paramOff field not where expected" % (ui, k))
        struct.pack_into("<Q", out, fp + S, offs[r])
    return bytes(out)
